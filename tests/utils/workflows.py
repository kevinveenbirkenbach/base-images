"""Work out which jobs a workflow runs for an event, and with which rights."""

import itertools
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from tests.utils.expressions import evaluate

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / ".github" / "workflows"
RIGHTS = {"none": 0, "read": 1, "write": 2}
OF_A_COMMIT = {"check-runs": "checks", "status": "statuses"}
OF_CONTENTS = ("commits", "compare", "git")


@dataclass(frozen=True)
class Job:
    """
    Args:
        name: as the check shows it.
        runs: whether it runs.
        rights: how far each named right goes.
        inputs: of its workflow.
        steps: as written.
    """

    name: str
    runs: bool
    rights: dict
    inputs: dict
    steps: tuple


def load(name):
    """
    Args:
        name: file name of a workflow.

    Returns:
        The workflow as written, its events under the key "on".
    """
    found = yaml.safe_load((FOLDER / name).read_text(encoding="utf-8"))
    found["on"] = found.pop(True)
    return found


def names():
    return sorted(path.name for path in FOLDER.glob("*.yml"))


def starts(workflow, event, ref):
    """
    Args:
        workflow: a loaded one.
        event: its name.
        ref: the full ref it happens on; a pull request goes to main.

    Returns:
        Whether the event starts the workflow there. One that names no branches
        starts on every branch.

    Raises:
        ValueError: the workflow has a filter that is not understood here.
    """
    if event not in workflow["on"]:
        return False
    filters = workflow["on"][event] or {}
    if event not in {"push", "pull_request"}:
        return True
    if set(filters) - {"branches"}:
        raise ValueError(f"not understood: {filters}")
    if "branches" not in filters:
        return True
    branch = "main" if event == "pull_request" else ref.removeprefix("refs/heads/")
    return branch in filters["branches"]


def right_to(name, given):
    """
    Args:
        name: of a right.
        given: how far each named right goes.

    Returns:
        How far this one goes. GitHub grants nothing of a right that permissions
        leave out.
    """
    if name not in given:
        return "none"
    return given[name]


def rights(own, given):
    """
    Args:
        own: permissions as written.
        given: the rights of the caller that no job may exceed.

    Returns:
        The rights that are left.
    """
    if own is None:
        return given
    return {name: right for name, right in own.items() if RIGHTS[right] <= RIGHTS[right_to(name, given)]}


def legs(job):
    """
    Args:
        job: as written.

    Yields:
        One dict per leg of its matrix.
    """
    matrix = job.get("strategy", {}).get("matrix", {})
    for values in itertools.product(*matrix.values()):
        yield dict(zip(matrix, values, strict=True))


def shown(text, context):
    """
    Args:
        text: a name that may hold expressions.
        context: as nested dicts.

    Returns:
        The name as GitHub shows it.
    """
    return re.sub(r"\$\{\{.*?\}\}", lambda found: str(evaluate(found[0], context, {})), text)


def everything():
    """
    Returns:
        The rights a run has at most.
    """
    names = ("actions", "checks", "contents", "id-token", "packages", "pull-requests", "security-events", "statuses")
    return dict.fromkeys(names, "write")


def needed(job):
    """
    Args:
        job: as written.

    Returns:
        The keys of the jobs it waits for.
    """
    needs = job.get("needs", [])
    return [needs] if isinstance(needs, str) else needs


def condition_of(job):
    """
    Args:
        job: as written.

    Returns:
        Its condition. GitHub runs a job without one when every job before it succeeded.
    """
    if "if" not in job:
        return "success()"
    return str(job["if"])


def chosen(condition, context, ready):
    """
    Args:
        condition: of a job.
        context: as nested dicts.
        ready: whether every job it waits for ran.

    Returns:
        Whether the job runs.
    """
    functions = {"success": lambda: ready, "always": lambda: True, "failure": lambda: False, "cancelled": lambda: False}
    waits_for_success = not any(asked in condition for asked in ("always()", "cancelled()"))
    return bool(evaluate(condition, context, functions)) and (ready or not waits_for_success)


def before(caller):
    """
    Args:
        caller: the job that calls a workflow, or None.

    Returns:
        What stands in front of the names there.
    """
    return f"{caller.name} / " if caller else ""


def inputs_of(job, caller):
    """
    Args:
        job: as written.
        caller: the job that calls its workflow, or None.

    Returns:
        The inputs its steps see, or those it hands to the workflow it calls.
    """
    if "uses" in job:
        return job.get("with", {})
    return caller.inputs if caller else {}


def jobs(name, github, caller=None, red=""):
    """
    Args:
        name: file name of a workflow.
        github: the context of that name of the run.
        caller: the job of another workflow that calls it, or None.
        red: the key of a job that fails.

    Yields:
        Every Job of it and of the workflows it calls. A call of another
        repository, whose jobs stand in no file here, is one Job.
    """
    workflow = load(name)
    given = caller.rights if caller else everything()
    outer = rights(workflow.get("permissions"), given)
    ran = {}
    for key, job in workflow["jobs"].items():
        needs = needed(job)
        context = {"github": github, "needs": {need: {"outputs": {"action": ""}} for need in needs}}
        green = all(ran[need] and need != red for need in needs)
        ran[key] = chosen(condition_of(job), context, green)
        allowed = rights(job.get("permissions"), given if "permissions" in job else outer)
        for leg in legs(job):
            title = before(caller) + shown(job["name"], {**context, "matrix": leg})
            found = Job(title, ran[key], allowed, inputs_of(job, caller), tuple(job.get("steps", ())))
            if job.get("uses", "").startswith("./") and ran[key]:
                yield from jobs(Path(job["uses"]).name, github, found)
            else:
                yield found


def run_of(event, ref, author=None):
    """
    Args:
        event: its name.
        ref: the full ref it happens on.
        author: login of who opened the pull request, None without one.

    Returns:
        The context "github" of the run.
    """
    return {
        "event_name": event,
        "ref": ref,
        "repository": "someone/base-images",
        "event": {"pull_request": {"user": {"login": author}}},
    }


def command(step, context):
    """
    Args:
        step: as written.
        context: as nested dicts.

    Returns:
        The finished program of the step and the outputs it named.
    """
    environment = {name: shown(value, context) for name, value in step["env"].items()}
    with tempfile.TemporaryDirectory() as folder:
        outputs = Path(folder) / "outputs"
        outputs.touch()
        done = subprocess.run(
            ["bash", "-e", "-c", step["run"]],
            cwd=ROOT,
            env={**os.environ, **environment, "GITHUB_OUTPUT": str(outputs)},
            capture_output=True,
            text=True,
            check=False,
        )
        named = dict(line.split("=", 1) for line in outputs.read_text(encoding="utf-8").splitlines())
    return done, named


def lacking(job, calls):
    """
    Args:
        job: as written.
        calls: method, path and body of each call it made.

    Returns:
        The rights that it would need and does not have.
    """
    needs = {(right_for(path), "read" if method == "GET" else "write") for method, path, _ in calls}
    return {(name, right) for name, right in needs if RIGHTS[right_to(name, job["permissions"])] < RIGHTS[right]}


def right_for(path):
    """
    Args:
        path: below the repository.

    Returns:
        The name of the right that GitHub asks for.

    Raises:
        ValueError: it is not known here which one that is.
    """
    parts = path.partition("?")[0].split("/")
    first, last = parts[0], parts[-1]
    if first == "actions":
        return "actions"
    if first == "pulls":
        return "contents" if last == "merge" else "pull-requests"
    if last in OF_A_COMMIT:
        return OF_A_COMMIT[last]
    if first in OF_CONTENTS:
        return "contents"
    raise ValueError(f"no right is known for {path}")
