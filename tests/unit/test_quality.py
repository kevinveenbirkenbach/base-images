import unittest

from tests.utils.workflows import jobs, run_of, shown

MAIN = "refs/heads/main"
NAME = "💎 Quality"


def of_ci(event, ref, author=None, red=""):
    """
    Args:
        event: its name.
        ref: the full ref it happens on.
        author: login of who opened the pull request, None without one.
        red: the key of a job that fails.

    Returns:
        The jobs of ci.yml that run, by name.
    """
    return {job.name: job for job in jobs("ci.yml", run_of(event, ref, author), red=red) if job.runs}


def writes_findings(job):
    return job.rights.get("security-events") == "write"


class TestQuality(unittest.TestCase):
    def test_it_judges_main_and_the_pull_request_of_a_person(self):
        for event, ref, author in (
            ("push", MAIN, None),
            ("schedule", MAIN, None),
            ("workflow_dispatch", MAIN, None),
            ("pull_request", "refs/pull/1/merge", "someone"),
        ):
            with self.subTest(event=event):
                self.assertIn(NAME, of_ci(event, ref, author))

    def test_an_update_waits_for_the_run_on_main(self):
        for event, ref, author in (
            ("pull_request", "refs/pull/1/merge", "dependabot[bot]"),
            ("workflow_dispatch", "refs/heads/bump/debian-14-slim", None),
        ):
            with self.subTest(event=event):
                self.assertNotIn(NAME, of_ci(event, ref, author))

    def test_it_is_the_only_job_that_may_write_findings(self):
        running = of_ci("push", MAIN)
        self.assertTrue(writes_findings(running.pop(NAME)))
        self.assertFalse(any(writes_findings(job) for job in running.values()))

    def test_nothing_is_published_after_a_red_one(self):
        published = [name for name in of_ci("push", MAIN) if name.startswith("🚀")]
        self.assertTrue(published)
        after_red = [name for name in of_ci("push", MAIN, red="quality") if name.startswith("🚀")]
        self.assertEqual(after_red, [])

    def test_a_scheduled_run_names_the_commit_to_compare_with(self):
        base = of_ci("schedule", MAIN)[NAME].inputs["base-ref"]
        for event, expected in (("schedule", "one"), ("push", ""), ("pull_request", "")):
            with self.subTest(event=event):
                self.assertEqual(shown(base, {"github": {"event_name": event, "sha": "one"}}), expected)


if __name__ == "__main__":
    unittest.main()
