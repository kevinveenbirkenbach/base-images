"""Decide whether a pull request merges itself: python3 -m updates.verdict < FACTS.json

Outputs:
    Every reason to refuse, one per line.

Exit codes:
    0: it merges itself
    1: it stays open
"""

import json
import sys

from updates.pins import changes
from updates.reports import hits

UPDATERS = {
    "dependabot[bot]": {"id": 49699333, "branch": "dependabot/", "workflows": ("ci.yml", "security.yml")},
    "github-actions[bot]": {"id": 41898282, "branch": "bump/", "workflows": ("ci.yml",)},
}
HELD = ("actions/checkout", "docker/login-action", "docker/setup-buildx-action", "docker/setup-qemu-action")
FACTS = (
    "pull",
    "commits",
    "diff",
    "tags",
    "reports",
    "expected",
    "known",
    "checks",
    "statuses",
    "latest",
    "taken_back",
    "main_changed",
    "main",
)


def author(facts):
    pull = facts["pull"]
    updater = UPDATERS.get(pull["author"])
    if not updater or updater["id"] != pull["author_id"]:
        yield f"{pull['author']} is no update bot"
    elif not pull["head"].startswith(updater["branch"]):
        yield f"{pull['head']} is no branch of {pull['author']}"


def origin(pull):
    """
    Args:
        pull: the pull request.

    Returns:
        The repository its branch comes from; a deleted one has no name any more.
    """
    if pull["head_repository"]:
        return pull["head_repository"]
    return "a deleted repository"


def place(facts):
    pull = facts["pull"]
    if pull["head_repository"] != pull["repository"]:
        yield f"the branch comes from {origin(pull)}"
    if pull["base"] != "main":
        yield f"it goes to {pull['base']}, not to main"
    if pull["state"] != "open" or pull["draft"]:
        yield "it is closed or a draft"


def signatures(facts):
    commits = facts["commits"]
    if not commits or len(commits) != facts["pull"]["commits"]:
        yield "GitHub did not name every commit"
    for commit in commits:
        if commit["author"] != facts["pull"]["author"] or commit["committer"] != "web-flow":
            yield f"commit {commit['sha']} is not by {facts['pull']['author']}"
        if commit["verified"] is not True:
            yield f"commit {commit['sha']} has no verified signature"


def lines(facts):
    pins, foreign = changes(facts["diff"])
    for line in foreign:
        yield f"a changed line is no pin: {line}"
    if not pins:
        yield "it moves no pin"


def held(facts):
    for pin in changes(facts["diff"])[0]:
        if pin.kind == "action" and pin.repository.lower() in HELD:
            yield f"{pin.name} runs in a job that may write, so a person merges it"


def originals(facts):
    for pin in changes(facts["diff"])[0]:
        if pin.kind != "action":
            continue
        tag = f"{pin.repository}@{pin.new}"
        if tag not in facts["tags"]:
            yield f"no answer which commit {tag} names"
        elif facts["tags"][tag] != pin.commit:
            yield f"{tag} does not name the pinned commit {pin.commit} in the original repository"


def reported(facts):
    for pin in changes(facts["diff"])[0]:
        if pin.kind != "action":
            continue
        if pin.commit not in facts["reports"]:
            yield f"no answer from the OSV database about {pin.name} {pin.new}"
            continue
        try:
            found = hits(pin, facts["reports"][pin.commit])
        except (AttributeError, KeyError, TypeError, ValueError):
            yield f"the answer of the OSV database about {pin.name} {pin.new} is not readable"
            continue
        for report in found:
            yield f"the OSV database reports {pin.name} {pin.new}: {report}"


def wanted(check, known):
    """
    Args:
        check: on the tested commit.
        known: the wanted result of every job in checks.json by name.

    Returns:
        The results it may have. A job of this repository that checks.json does
        not name has to be green.
    """
    if check["app"] != "github-actions":
        return {"success", "neutral", "skipped"}
    if check["name"] not in known:
        return {"success"}
    return {known[check["name"]]}


def tests(facts):
    for check in facts["checks"]:
        name = check["name"]
        if check["sha"] != facts["pull"]["sha"]:
            yield f"check {name} ran on another commit"
        result = check["conclusion"] if check["status"] == "completed" else check["status"]
        if result not in wanted(check, facts["known"]):
            yield f"check {name} is {result}"


def absent(facts):
    expected = facts["expected"]
    if not expected:
        yield "no check is expected"
    seen = {check["name"] for check in facts["checks"] if check["app"] == "github-actions"}
    for name in expected:
        if name not in seen:
            yield f"check {name} is missing"


def statuses(facts):
    for status in facts["statuses"]:
        if status["state"] != "success":
            yield f"status {status['context']} is {status['state']}"


def head(facts):
    if facts["latest"] != facts["pull"]["sha"]:
        yield f"the head moved to {facts['latest']} after the test"


def base(facts):
    files = {pin.path for pin in changes(facts["diff"])[0] if pin.kind == "action"}
    for file in sorted(files.intersection(facts["main_changed"])):
        yield f"main changed {file} since, and GitHub lets no workflow write a new mix of it, so it waits for a rebase"


def history(facts):
    if facts["taken_back"]:
        yield "main was red with this update before, so it was taken back"
    if facts["main"] != "green":
        yield f"main is {facts['main']}, not green"


CHECKS = (author, place, signatures, lines, held, originals, reported, tests, absent, statuses, head, base, history)


def reasons(facts):
    """
    Args:
        facts: a dict with every name of FACTS; None stands for a question that got no answer.

    Returns:
        Every reason to refuse the update.
    """
    unanswered = [f"no answer: {name}" for name in FACTS if facts.get(name) is None]
    return unanswered or [reason for check in CHECKS for reason in check(facts)]


def main():
    refused = reasons(json.load(sys.stdin))
    if refused:
        print("\n".join(refused))
        return 1
    print("merges itself")
    return 0


if __name__ == "__main__":
    sys.exit(main())
