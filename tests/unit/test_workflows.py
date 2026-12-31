import unittest
from collections import defaultdict
from typing import ClassVar

from updates.facts import EXPECTED
from updates.health import EVENTS as ON_MAIN
from updates.health import WORKFLOWS
from updates.verdict import HELD, UPDATERS

from tests.utils import cases
from tests.utils.answers import (
    CLOSED,
    MERGED,
    green,
    pull,
    run,
    runs,
    served,
    take_backs,
)
from tests.utils.answers import MAIN as COMMIT
from tests.utils.expressions import evaluate
from tests.utils.stubs import Stubs
from tests.utils.workflows import (
    chosen,
    command,
    condition_of,
    jobs,
    lacking,
    legs,
    load,
    names,
    right_for,
    rights,
    run_of,
    shown,
    starts,
)

MAIN = "refs/heads/main"
OTHERS = (
    "refs/heads/feature/x",
    "refs/heads/bump/debian-14-slim",
    "refs/heads/main-2",
    "refs/tags/main",
    "refs/pull/1/merge",
)
EVENTS = ("push", "pull_request", "schedule", "workflow_dispatch", "pull_request_target", "workflow_run", "release")
WRITES = "write"
CACHED_BY_DEFAULT = {"docker/setup-qemu-action": "cache-image", "docker/setup-buildx-action": "cache-binary"}
R ="repos/someone/base-images"
DISPATCHES = {name: f"actions/workflows/{name}/dispatches" for name in ("ci.yml", "security.yml")}


def started(event, ref, author=None):
    """
    Args:
        event: its name.
        ref: the full ref it happens on.
        author: login of who opened the pull request, None without one.

    Yields:
        File name and job of every workflow it starts, also a job that is skipped.
    """
    for name in names():
        if starts(load(name), event, ref):
            yield from ((name, job) for job in jobs(name, run_of(event, ref, author)))


def running(event, ref, author=None):
    """
    Args:
        event: its name.
        ref: the full ref it happens on.
        author: login of who opened the pull request, None without one.

    Yields:
        File name and job for all that run.
    """
    yield from ((name, job) for name, job in started(event, ref, author) if job.runs)


def actions_of(job):
    """
    Args:
        job: a Job.

    Returns:
        The repositories of the actions it uses.
    """
    used = [step["uses"].split("@")[0].lower() for step in job.steps if "uses" in step]
    return {"/".join(name.split("/")[:2]) for name in used}


def does_more_than_report(job):
    """
    Args:
        job: a Job.

    Returns:
        Whether it may write something else than findings.
    """
    return WRITES in {right for of, right in job.rights.items() if of != "security-events"}


class TestPublish(unittest.TestCase):
    def publishing(self, event, ref):
        return [job.name for _, job in running(event, ref) if job.rights.get("packages") == WRITES]

    def test_no_event_publishes_from_another_ref_than_main(self):
        for event in EVENTS:
            for ref in OTHERS:
                with self.subTest(event=event, ref=ref):
                    self.assertEqual(self.publishing(event, ref), [])

    def test_a_pull_request_publishes_nothing_even_when_its_branch_is_called_main(self):
        self.assertEqual(self.publishing("pull_request", "refs/pull/1/merge"), [])

    def test_main_publishes_every_distribution_that_was_tested(self):
        for event in ("push", "schedule", "workflow_dispatch"):
            with self.subTest(event=event):
                tested = {job.name.split()[-2] for _, job in running(event, MAIN) if "linux/" in job.name}
                published = [name.split()[-1] for name in self.publishing(event, MAIN)]
                self.assertTrue(published)
                self.assertEqual(sorted(published), sorted(tested))

    def test_nothing_is_published_after_a_red_lint_or_test(self):
        for red in ("lint", "test"):
            with self.subTest(red=red):
                found = jobs("ci.yml", run_of("push", MAIN), red=red)
                self.assertEqual([job.name for job in found if job.runs and job.rights.get("packages") == WRITES], [])


class TestUpdatesAreTestedWithoutRights(unittest.TestCase):
    def test_the_tests_of_a_new_major_only_read(self):
        for job in jobs("ci.yml", run_of("workflow_dispatch", "refs/heads/bump/debian-14-slim")):
            if job.runs:
                with self.subTest(job=job.name):
                    self.assertNotIn(WRITES, job.rights.values())

    def test_every_test_of_a_pull_request_of_a_bot_only_reads(self):
        for bot in UPDATERS:
            for name, job in running("pull_request", "refs/pull/1/merge", bot):
                with self.subTest(bot=bot, workflow=name, job=job.name):
                    self.assertNotIn(WRITES, job.rights.values())

    def split(self, event, ref, author):
        """Returns: the names of the security jobs that only read, and the jobs that may write."""
        found = [job for name, job in running(event, ref, author) if name == "security.yml"]
        writing = [job for job in found if WRITES in job.rights.values()]
        return sorted(job.name for job in found if job not in writing), writing

    def test_the_jobs_that_write_the_findings_do_nothing_else(self):
        scans = sorted(name for name, result in EXPECTED["security.yml"].items() if result == "success")
        for event, ref, author in (("push", MAIN, None), ("schedule", MAIN, None), ("pull_request", "refs/pull/1/merge", "someone")):
            with self.subTest(event=event):
                reading, writing = self.split(event, ref, author)
                self.assertEqual((reading, len(writing)), (scans, len(scans)))
                self.assertEqual([job.name for job in writing if does_more_than_report(job)], [])
                self.assertEqual([job.name for job in writing if "upload-sarif@" not in job.steps[-1]["uses"]], [])

    def test_a_bot_starts_the_scans_without_the_jobs_that_write(self):
        scans = sorted(name for name, result in EXPECTED["security.yml"].items() if result == "success")
        self.assertEqual(self.split("pull_request", "refs/pull/1/merge", "dependabot[bot]"), (scans, []))

    def test_every_finding_a_scan_keeps_is_written(self):
        kept = {
            shown(step["with"]["name"], {"matrix": leg})
            for job in load("call-security.yml")["jobs"].values()
            for leg in legs(job)
            for step in job["steps"]
            if "upload-artifact@" in step.get("uses", "")
        }
        self.assertEqual({leg["findings"] for leg in legs(load("security.yml")["jobs"]["upload"])}, kept)

    def test_no_test_of_a_pull_request_gets_a_secret(self):
        for name, job in running("pull_request", "refs/pull/1/merge", "dependabot[bot]"):
            with self.subTest(workflow=name, job=job.name):
                self.assertNotIn("secrets.", str(job.steps))


class TestHeldActions(unittest.TestCase):
    def test_they_are_the_actions_that_run_with_more_rights_than_to_report_findings(self):
        found = set()
        for event in EVENTS:
            for _, job in started(event, MAIN):
                if does_more_than_report(job):
                    found |= actions_of(job)
        self.assertEqual(found, set(HELD))

    def test_a_job_with_more_rights_than_to_report_starts_nothing_from_the_cache(self):
        for event in EVENTS:
            for name, job in started(event, MAIN):
                for step in job.steps if does_more_than_report(job) else ():
                    action = step.get("uses", "").split("@")[0]
                    if action in CACHED_BY_DEFAULT:
                        with self.subTest(event=event, workflow=name, job=job.name, action=action):
                            self.assertIs(step.get("with", {}).get(CACHED_BY_DEFAULT[action]), False)


class TestExpectedChecks(unittest.TestCase):
    def test_they_are_the_jobs_a_pull_request_starts(self):
        for name, expected in EXPECTED.items():
            with self.subTest(workflow=name):
                found = {
                    job.name: "success" if job.runs else "skipped"
                    for job in jobs(name, run_of("pull_request", "refs/pull/1/merge", "dependabot[bot]"))
                }
                self.assertEqual(found, expected)

    def test_every_workflow_a_pull_request_starts_is_expected(self):
        started = {name for name in names() if starts(load(name), "pull_request", "refs/pull/1/merge")}
        self.assertEqual(started, set(EXPECTED))
        self.assertEqual(set(UPDATERS["dependabot[bot]"]["workflows"]), started)

    def test_every_step_of_a_test_runs_and_can_make_it_red(self):
        for bot in UPDATERS:
            for name, job in running("pull_request", "refs/pull/1/merge", bot):
                for step in job.steps:
                    with self.subTest(workflow=name, job=job.name, step=step["name"]):
                        runs_too = "if" not in step or evaluate(
                            step["if"], {"inputs": job.inputs}, {"always": lambda: True}
                        )
                        self.assertTrue(runs_too)
        for name in names():
            with self.subTest(workflow=name):
                self.assertNotIn("continue-on-error", str(load(name)))

    def test_main_is_tested_by_every_event_that_counts_there(self):
        for name in WORKFLOWS:
            for event in ON_MAIN:
                with self.subTest(workflow=name, event=event):
                    self.assertTrue(starts(load(name), event, MAIN))

    def test_every_bot_waits_for_all_tests_on_every_distribution(self):
        for bot, updater in UPDATERS.items():
            with self.subTest(bot=bot):
                self.assertIn("ci.yml", updater["workflows"])


class TestMerging(unittest.TestCase):
    NAME = "cron-updates.yml"
    WRITTEN: ClassVar = {
        f"PUT {R}/pulls/15/merge": {"merged": True},
        f"POST {R}/git/refs": {},
        f"POST {R}/git/commits": {"sha": "taken-back"},
        f"PATCH {R}/git/refs/heads/take-back/bump/debian-14-slim": {},
        f"POST {R}/pulls": {"number": 18},
    }

    def act(self, action):
        context = {
            "github": {"ref": MAIN, "event_name": "schedule"},
            "needs": {"decide": {"outputs": {"action": action}}},
        }
        return {key for key, job in self.acting() if evaluate(job["if"], context, {})}

    def acting(self):
        return [(key, job) for key, job in load(self.NAME)["jobs"].items() if "needs" in job]

    def test_no_event_of_a_pull_request_starts_it(self):
        for event in EVENTS:
            for ref in (MAIN, *OTHERS):
                if starts(load(self.NAME), event, ref):
                    self.assertIn(event, ("schedule", "workflow_dispatch"))

    def test_only_the_job_of_the_decided_action_runs(self):
        self.assertFalse(self.act("wait"))
        self.assertTrue(self.acting())
        for action, _ in self.acting():
            with self.subTest(action=action):
                self.assertEqual(self.act(action), {action})

    def test_the_job_that_decides_only_reads(self):
        self.assertNotIn(WRITES, load(self.NAME)["jobs"]["decide"]["permissions"].values())

    def passed_on(self, answers):
        """
        Args:
            answers: of GitHub by path.

        Returns:
            Path and body of what the acting job sent, by the workflow's own steps.
        """
        workflow = load(self.NAME)["jobs"]
        context = {"github": {"token": "read", "ref": MAIN}}
        dispatches = {f"POST {R}/{path}": "" for path in DISPATCHES.values()}
        github = {**served(answers), **self.WRITTEN, **dispatches}
        step = workflow["decide"]["steps"][-1]
        with Stubs(github) as stubs:
            done, named = command(step, context)
        self.assertEqual((done.returncode, len(named) > 1), (0, True), done.stderr)
        self.assertEqual((stubs.sent(), lacking(workflow["decide"], stubs.calls())), ([], set()))
        context["steps"] = {step["id"]: {"outputs": defaultdict(str, named)}}
        outputs = {name: shown(value, context) for name, value in workflow["decide"]["outputs"].items()}
        context["needs"] = {"decide": {"outputs": outputs}}
        [acting] = [job for key, job in workflow.items() if key != "decide" and evaluate(job["if"], context, {})]
        with Stubs(github) as stubs:
            done, _ = command(acting["steps"][-1], context)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(lacking(acting, stubs.calls()), set())
        return [(path, body) for _, path, body in stubs.sent()]

    def test_what_is_decided_arrives_at_the_job_that_does_it(self):
        update = cases.distribution()
        answers = green(update)
        [merged, *started] = self.passed_on(answers)
        self.assertEqual(merged, ("pulls/15/merge", {"sha": cases.HEAD, "merge_method": "merge"}))
        self.assertEqual([path for path, _ in started], [DISPATCHES[name] for name in ("ci.yml", "security.yml")])

        answers |= runs(COMMIT, run("ci.yml"))
        self.assertEqual(self.passed_on(answers), [(DISPATCHES["security.yml"], {"ref": "main"})])

        for commit in (COMMIT, MERGED):
            answers |= runs(commit, run("ci.yml", conclusion="failure"), run("security.yml"))
        closed = pull(update, state="closed", merged_at="2026-01-02T00:00:00Z", merge_commit_sha=MERGED)
        answers |= {CLOSED: [closed], "pulls/15": closed, take_backs(update): []}
        answers[f"git/matching-refs/heads/take-back/{update['pull']['head']}"] = []
        answers[f"git/commits/{MERGED}"] = {"parents": [{"sha": "before"}]}
        answers["git/commits/before"] = {"tree": {"sha": "tree"}}
        started = f"actions/workflows/ci.yml/runs?event=workflow_dispatch&branch=take-back/{update['pull']['head']}"
        answers[started] = {"total_count": 0}
        taken = self.passed_on(answers)
        self.assertEqual((taken[-1][0], taken[-1][1]["head"]), ("pulls", f"take-back/{update['pull']['head']}"))

    def test_nothing_is_decided_on_another_branch(self):
        for ref in OTHERS:
            with self.subTest(ref=ref):
                self.assertEqual(
                    [job.name for job in jobs(self.NAME, run_of("workflow_dispatch", ref)) if job.runs], []
                )

    def test_every_job_checks_out_the_commit_the_workflow_runs_on(self):
        for key, job in load(self.NAME)["jobs"].items():
            for step in job["steps"]:
                if "uses" in step:
                    with self.subTest(job=key):
                        self.assertEqual(step["with"], {"persist-credentials": False})


class TestReader(unittest.TestCase):
    """What a workflow leaves out means the same here as on GitHub."""

    def test_a_right_that_permissions_leave_out_is_not_granted(self):
        self.assertEqual(rights({"contents": "read", "packages": "read"}, {"contents": "write"}), {"contents": "read"})
        job = {"permissions": {"contents": "write"}}
        calls = [("PUT", "pulls/15/merge", {}), ("GET", "commits/a/check-runs?page=1", None), ("POST", "pulls", {})]
        self.assertEqual(lacking(job, calls), {("checks", "read"), ("pull-requests", "write")})

    def test_a_job_without_a_condition_runs_when_the_jobs_before_it_did(self):
        self.assertEqual(condition_of({"if": False}), "False")
        for ready in (True, False):
            with self.subTest(ready=ready):
                self.assertEqual(chosen(condition_of({}), {}, ready), ready)

    def test_a_workflow_that_names_no_branches_starts_on_every_branch(self):
        for event in ("push", "pull_request"):
            for named, expected in ((None, True), ({"branches": ["main"]}, event == "pull_request")):
                with self.subTest(event=event, named=named):
                    self.assertEqual(starts({"on": {event: named}}, event, "refs/heads/feature/x"), expected)

    def test_a_path_without_a_known_right_is_no_answer(self):
        with self.assertRaisesRegex(ValueError, "no right is known for releases/1"):
            right_for("releases/1")


class TestExpressions(unittest.TestCase):
    def test_they_are_worked_out_as_github_does(self):
        context = {"github": {"ref": "refs/heads/Main", "event_name": "push"}}
        functions = {"always": lambda: True, "failure": lambda: False}
        for text, expected in {
            "${{ github.ref == 'refs/heads/main' }}": True,
            "github.event_name != 'push'": False,
            "github.event_name == 'schedule' && 'a' || 'b'": "b",
            "!(failure() || github.event_name == 'x') && always()": True,
            "'it''s' == 'it''s' && true": True,
            "false || null": None,
        }.items():
            with self.subTest(text=text):
                self.assertEqual(evaluate(text, context, functions), expected)

    def test_what_is_not_understood_is_no_answer(self):
        for text in ("github.ref ==", "contains(github.ref, 'x')", "github.ref 'x'", "(true", "1 < 2"):
            with self.subTest(text=text), self.assertRaises((ValueError, KeyError)):
                evaluate(text, {"github": {"ref": "x"}}, {})


if __name__ == "__main__":
    unittest.main()
