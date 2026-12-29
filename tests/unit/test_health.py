import unittest

from updates.health import broken, health, missing

from tests.utils.answers import run


class TestHealth(unittest.TestCase):
    def test_main_is_green_when_every_workflow_is(self):
        self.assertEqual(health([run("ci.yml"), run("security.yml", event="workflow_dispatch")]), "green")

    def test_one_red_workflow_makes_main_red(self):
        for conclusion in ("failure", "timed_out", "startup_failure"):
            for other in ({}, {"status": "in_progress", "conclusion": None}):
                with self.subTest(conclusion=conclusion, other=other):
                    self.assertEqual(
                        health([run("ci.yml", conclusion=conclusion), run("security.yml", **other)]), "red"
                    )

    def test_a_run_that_was_cancelled_proves_nothing(self):
        self.assertEqual(health([run("ci.yml", conclusion="cancelled"), run("security.yml")]), "unproven")

    def test_a_commit_broke_main_only_when_a_workflow_never_was_green_there(self):
        red, green, other = run("ci.yml", conclusion="failure", id=2), run("ci.yml"), run("security.yml")
        running = run("ci.yml", conclusion=None, id=3, status="in_progress")
        for runs, expected in (
            ([red, other], True),
            ([red, green, other], False),
            ([red, run("ci.yml", event="pull_request"), other], True),
            ([green, run("security.yml", conclusion="failure")], True),
            ([red, running, other], False),
            ([red], True),
            ([green, other], False),
            ([], False),
        ):
            with self.subTest(runs=runs):
                self.assertEqual(broken(runs), expected)

    def test_the_newest_run_counts(self):
        red, green = run("ci.yml", conclusion="failure", id=1), run("ci.yml", id=2)
        self.assertEqual(health([green, red, run("security.yml")]), "green")
        self.assertEqual(health([{**red, "id": 3}, green, run("security.yml")]), "red")

    def test_a_running_test_is_waited_for(self):
        running = run("ci.yml", status="queued", conclusion=None, id=2)
        self.assertEqual(health([run("ci.yml"), running, run("security.yml")]), "running")

    def test_runs_of_pull_requests_other_branches_and_workflows_do_not_count(self):
        for other in ({"event": "pull_request"}, {"head_branch": "bump/x"}, {"path": "dynamic/x"}):
            with self.subTest(other=other):
                runs = [run("ci.yml", **other), run("security.yml")]
                self.assertEqual((health(runs), missing(runs)), ("missing", ["ci.yml"]))


if __name__ == "__main__":
    unittest.main()
