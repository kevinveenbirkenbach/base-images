import json
import os
import subprocess
import sys
import unittest

from updates.verdict import FACTS, HELD, reasons

from tests.utils import cases


class TestAccepted(unittest.TestCase):
    def test_a_green_update_of_an_action_merges_itself(self):
        self.assertEqual(reasons(cases.action()), [])

    def test_a_green_new_major_merges_itself(self):
        self.assertEqual(reasons(cases.distribution()), [])

    def test_what_else_main_changed_in_the_meantime_is_no_reason(self):
        for facts in (cases.action(), cases.distribution()):
            facts["main_changed"] = ["README.md", "scripts/build/distros.sh"]
            self.assertEqual(reasons(facts), [])

    def test_a_person_let_the_scan_of_a_new_major_run_as_well(self):
        facts = cases.distribution()
        for name, result in facts["known"].items():
            if name not in facts["expected"]:
                more = {**facts["checks"][0], "name": name, "conclusion": result}
                facts["checks"].append(more)
        self.assertEqual(reasons(facts), [])
        facts["checks"][-2]["conclusion"] = "failure"
        self.assertEqual(len(reasons(facts)), 1)

    def test_other_apps_may_skip_or_stay_neutral(self):
        facts = cases.action()
        for result in ("neutral", "skipped", "success"):
            facts["checks"].append(
                {
                    "name": f"review {result}",
                    "app": "reviewer",
                    "sha": cases.HEAD,
                    "status": "completed",
                    "conclusion": result,
                }
            )
        self.assertEqual(reasons(facts), [])


class TestRefused(unittest.TestCase):
    def refused(self, facts, *parts):
        found = reasons(facts)
        self.assertEqual(len(found), len(parts), found)
        for reason, part in zip(found, parts, strict=True):
            self.assertIn(part, reason)

    def changed(self, **pull):
        facts = cases.action()
        facts["pull"].update(pull)
        return facts

    def test_a_person_opened_it(self):
        facts = self.changed(author="someone", author_id=7)
        facts["commits"][0]["author"] = "someone"
        self.refused(facts, "someone is no update bot")

    def test_an_account_only_has_the_name_of_the_bot(self):
        self.refused(self.changed(author_id=7), "is no update bot")

    def test_the_bot_opened_it_from_another_kind_of_branch(self):
        self.refused(self.changed(head="feature/x"), "feature/x is no branch of dependabot[bot]")

    def test_the_branch_comes_from_a_fork(self):
        self.refused(self.changed(head_repository="other/base-images"), "comes from other/base-images")

    def test_the_fork_was_deleted(self):
        self.refused(self.changed(head_repository=""), "comes from a deleted repository")

    def test_it_goes_to_another_branch(self):
        self.refused(self.changed(base="old"), "goes to old")

    def test_it_is_closed(self):
        self.refused(self.changed(state="closed"), "closed or a draft")

    def test_it_is_a_draft(self):
        self.refused(self.changed(draft=True), "closed or a draft")

    def test_somebody_else_added_a_commit(self):
        facts = self.changed(commits=2)
        facts["commits"].append({"sha": "c1", "author": "someone", "committer": "web-flow", "verified": True})
        self.refused(facts, "commit c1 is not by dependabot[bot]")

    def test_a_commit_in_the_name_of_the_bot_was_not_made_on_github(self):
        facts = cases.action()
        facts["commits"][0]["committer"] = "someone"
        self.refused(facts, "is not by dependabot[bot]")

    def test_the_first_of_two_commits_has_no_verified_signature(self):
        facts = self.changed(commits=2)
        facts["commits"].insert(0, {**facts["commits"][0], "sha": "c1", "verified": False})
        self.refused(facts, "commit c1 has no verified signature")

    def test_github_named_only_some_of_the_commits(self):
        self.refused(self.changed(commits=2), "did not name every commit")

    def test_a_changed_line_is_no_pin(self):
        facts = cases.action()
        facts["diff"] = facts["diff"].replace("@@ -72,5 +72,5 @@", "@@ -72,5 +72,6 @@")
        facts["diff"] += "+          token: ${{ secrets.GITHUB_TOKEN }}\n"
        self.refused(facts, "a changed line is no pin: .github/workflows/security.yml:           token:")

    def test_an_action_that_runs_with_the_right_to_write_waits_for_a_person(self):
        for name in (*HELD, "Docker/Login-Action/part"):
            with self.subTest(name=name):
                facts = cases.action()
                facts["diff"] = facts["diff"].replace("someone/scan-action/upload", name)
                facts["tags"] = {f"{'/'.join(name.split('/')[:2])}@v2.6.0": cases.PINNED}
                self.refused(facts, f"{name} runs in a job that may write")

    def test_it_changes_nothing(self):
        facts = cases.action()
        facts["diff"] = ""
        self.refused(facts, "it moves no pin")

    def test_only_a_fork_has_the_pinned_commit(self):
        facts = cases.action()
        facts["tags"]["someone/scan-action@v2.6.0"] = cases.FOREIGN
        self.refused(facts, "does not name the pinned commit")

    def test_the_original_has_no_such_tag(self):
        facts = cases.action()
        facts["tags"]["someone/scan-action@v2.6.0"] = ""
        self.refused(facts, "does not name the pinned commit")

    def test_the_new_version_has_a_report(self):
        facts = cases.action()
        facts["reports"][cases.PINNED]["package"] = [
            cases.report("someone/scan-action", [{"introduced": "0"}, {"fixed": "2.6.1"}])
        ]
        self.refused(facts, "reports someone/scan-action/upload v2.6.0: GHSA-test")

    def test_the_pinned_commit_has_a_report(self):
        facts = cases.action()
        facts["reports"][cases.PINNED]["commit"] = [{"id": "MAL-test", "affected": []}]
        self.refused(facts, "MAL-test")

    def test_a_report_cannot_be_read(self):
        facts = cases.action()
        facts["reports"][cases.PINNED]["package"] = [{"id": "GHSA-test"}]
        self.refused(facts, "is not readable")

    def test_a_check_of_the_repository_is_not_green(self):
        for result in ("failure", "cancelled", "skipped", "timed_out", "neutral", "action_required", "stale"):
            with self.subTest(result=result):
                facts = cases.action()
                facts["checks"][0]["conclusion"] = result
                self.refused(facts, f"check {facts['checks'][0]['name']} is {result}")

    def test_a_check_still_runs(self):
        facts = cases.action()
        facts["checks"][0].update(status="in_progress", conclusion=None)
        self.refused(facts, "is in_progress")

    def test_every_single_missing_check_stops_it(self):
        for at, check in enumerate(cases.action()["checks"]):
            with self.subTest(check=check["name"]):
                facts = cases.action()
                del facts["checks"][at]
                self.refused(facts, f"check {check['name']} is missing")

    def test_no_check_is_expected(self):
        facts = cases.action()
        facts["expected"] = {}
        facts["checks"] = []
        self.refused(facts, "no check is expected")

    def test_another_app_carries_the_name_of_a_missing_check(self):
        facts = cases.action()
        facts["checks"][0]["app"] = "reviewer"
        self.refused(facts, "is missing")

    def test_a_second_run_of_a_check_is_red(self):
        facts = cases.action()
        facts["checks"].append({**facts["checks"][0], "conclusion": "failure"})
        self.refused(facts, "is failure")

    def test_a_check_of_the_repository_that_nobody_listed_was_skipped(self):
        facts = cases.action()
        facts["checks"].append({**facts["checks"][0], "name": "nobody listed it"})
        self.assertEqual(reasons(facts), [])
        facts["checks"][-1]["conclusion"] = "skipped"
        self.refused(facts, "check nobody listed it is skipped")

    def test_the_publish_job_ran_for_the_branch(self):
        facts = cases.action()
        next(check for check in facts["checks"] if check["conclusion"] == "skipped")["conclusion"] = "success"
        self.refused(facts, "check 🚀 is success")

    def test_another_app_found_something(self):
        facts = cases.action()
        facts["checks"].append({**facts["checks"][0], "app": "scanner", "name": "scan", "conclusion": "failure"})
        self.refused(facts, "check scan is failure")

    def test_a_status_is_not_green(self):
        facts = cases.action()
        facts["statuses"] = [{"context": "old/ci", "state": "pending"}]
        self.refused(facts, "status old/ci is pending")

    def test_a_check_ran_on_another_commit(self):
        facts = cases.action()
        facts["checks"][0]["sha"] = cases.FOREIGN
        self.refused(facts, "ran on another commit")

    def test_the_head_moved_after_the_test(self):
        facts = cases.action()
        facts["latest"] = cases.FOREIGN
        self.refused(facts, "the head moved to")

    def test_main_changed_the_same_workflow_in_the_meantime(self):
        facts = cases.action()
        facts["main_changed"] = ["README.md", ".github/workflows/security.yml"]
        self.refused(facts, "main changed .github/workflows/security.yml since")

    def test_it_was_taken_back_before(self):
        facts = cases.action()
        facts["taken_back"] = True
        self.refused(facts, "taken back")

    def test_main_is_not_green(self):
        for state in ("red", "running", "missing", "unproven"):
            with self.subTest(state=state):
                facts = cases.action()
                facts["main"] = state
                self.refused(facts, f"main is {state}")


class TestUnanswered(unittest.TestCase):
    def test_every_question_without_an_answer_keeps_it_open(self):
        for name in FACTS:
            for facts in (cases.action(), cases.distribution()):
                with self.subTest(name=name, author=facts["pull"]["author"]):
                    facts[name] = None
                    self.assertEqual(reasons(facts), [f"no answer: {name}"])

    def test_no_answer_about_the_tag(self):
        facts = cases.action()
        facts["tags"] = {}
        self.assertEqual(reasons(facts), ["no answer which commit someone/scan-action@v2.6.0 names"])

    def test_no_answer_from_the_osv_database(self):
        facts = cases.action()
        facts["reports"] = {}
        self.assertEqual(reasons(facts), ["no answer from the OSV database about someone/scan-action/upload v2.6.0"])


class TestProgram(unittest.TestCase):
    def answer(self, facts):
        return subprocess.run(
            [sys.executable, "-m", "updates.verdict"],
            input=json.dumps(facts),
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )

    def test_it_reads_plain_facts_and_answers_with_its_exit_code(self):
        accepted = self.answer(cases.action())
        self.assertEqual((accepted.returncode, accepted.stdout), (0, "merges itself\n"))
        facts = cases.action()
        facts["pull"]["draft"] = True
        refused = self.answer(facts)
        self.assertEqual((refused.returncode, refused.stdout), (1, "it is closed or a draft\n"))


if __name__ == "__main__":
    unittest.main()
