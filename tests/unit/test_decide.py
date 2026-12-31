import contextlib
import copy
import io
import os
import unittest
import unittest.mock

from updates import decide as program
from updates.facts import facts_of
from updates.verdict import reasons
from updates.world import Unanswered

from tests.utils import cases
from tests.utils.answers import (
    CLOSED,
    MAIN,
    MERGED,
    OPEN,
    green,
    pull,
    run,
    runs,
    take_backs,
)


class Fake:
    """
    Args:
        answers: what GitHub says by path; an exception as an answer is raised.
    """

    repository = "someone/base-images"

    def __init__(self, answers):
        self.answers = answers
        self.tags = {("someone/scan-action", "v2.6.0"): cases.PINNED}
        self.found = []
        self.queries = []

    def get(self, path):
        if path not in self.answers:
            raise Unanswered(path)
        answer = self.answers[path]
        if isinstance(answer, list) and answer and isinstance(answer[0], tuple):
            answer = answer.pop(0)[0]
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)

    def rows(self, path):
        found = self.get(path)
        if not isinstance(found, list):
            raise Unanswered(path)
        return found

    def text(self, path, accept):
        return self.get(f"{path} as {accept}")

    def pages(self, path, key):
        return self.get(path)[key]

    def tag(self, repository, tag):
        if isinstance(self.tags, Exception):
            raise self.tags
        return self.tags.get((repository, tag), "")

    def reports(self, query):
        self.queries.append(query)
        if isinstance(self.found, Exception):
            raise self.found
        return self.found


class Case(unittest.TestCase):
    def decide(self, answers, world=None):
        self.log = io.StringIO()
        with contextlib.redirect_stderr(self.log):
            return program.decide(world or Fake(answers))


class TestDecide(Case):
    def test_a_green_update_merges_at_the_tested_commit(self):
        self.assertEqual(
            self.decide(green(cases.action())), {"action": "merge", "main": MAIN, "pulls": f"15:{cases.HEAD}"}
        )

    def test_an_update_that_is_refused_waits_and_the_log_says_why(self):
        answers = green(cases.action())
        answers["pulls/15"]["draft"] = True
        self.assertEqual(self.decide(answers)["action"], "wait")
        self.assertIn("closed or a draft", self.log.getvalue())

    def test_a_pull_request_of_a_person_is_not_even_asked_about(self):
        answers = green(cases.action())
        answers[OPEN][0]["user"]["login"] = "someone"
        del answers["pulls/15"]
        self.assertEqual(self.decide(answers)["action"], "wait")
        self.assertNotIn("#15", self.log.getvalue())

    def test_nothing_merges_while_main_is_not_green(self):
        for main in (
            run("ci.yml", conclusion="failure"),
            run("ci.yml", conclusion=None, status="in_progress"),
            run("ci.yml", conclusion="cancelled"),
        ):
            with self.subTest(main=main):
                answers = green(cases.action())
                answers |= runs(MAIN, main, run("security.yml"))
                del answers[OPEN]
                self.assertEqual(self.decide(answers)["action"], "wait")

    def test_main_without_a_run_gets_its_tests_started(self):
        answers = green(cases.action())
        answers |= runs(MAIN, run("ci.yml"))
        self.assertEqual(self.decide(answers), {"action": "start", "main": MAIN, "workflows": "security.yml"})


class TestTakeBack(Case):
    def answers(self, at_merge, **update):
        answers = green(cases.action())
        answers |= runs(MAIN, run("ci.yml", conclusion="failure"), run("security.yml"))
        answers |= runs(MERGED, run("ci.yml", conclusion=at_merge), run("security.yml"))
        merged = {"state": "closed", "merged_at": "2026-01-02T00:00:00Z", "merge_commit_sha": MERGED, **update}
        answers[CLOSED] = [pull(cases.action(), **merged)]
        return answers

    def test_a_red_main_takes_the_newest_update_back(self):
        answers = self.answers("failure")
        answers[CLOSED] += [
            pull(cases.action(), number=14, merged_at="2026-01-01T00:00:00Z", merge_commit_sha="unknown"),
            pull(cases.action(), number=16, merged_at=None),
            pull(cases.action(), number=17, merged_at="2026-01-03T00:00:00Z", user={"login": "someone", "id": 1}),
        ]
        self.assertEqual(self.decide(answers), {"action": "take-back", "main": MAIN, "pulls": 15})

    def test_an_update_that_was_green_on_main_is_not_the_cause(self):
        self.assertEqual(self.decide(self.answers("success"))["action"], "wait")

    def test_a_red_night_on_the_commit_of_a_green_update_is_not_its_fault(self):
        answers = self.answers("failure")
        answers |= runs(MERGED, run("ci.yml", conclusion="failure"), run("ci.yml", id=0), run("security.yml"))
        self.assertEqual(self.decide(answers)["action"], "wait")

    def test_no_update_was_merged(self):
        self.assertEqual(self.decide(self.answers("failure", merged_at=None))["action"], "wait")

    def test_it_is_taken_back_only_once(self):
        taken = take_backs(cases.action())
        for state, merged_at, action in (
            ("open", None, "wait"),
            ("closed", "2026-01-02T00:00:00Z", "wait"),
            ("closed", None, "wait"),
        ):
            with self.subTest(state=state, merged_at=merged_at):
                answers = self.answers("failure")
                answers[taken] = [{"state": state, "merged_at": merged_at}]
                self.assertEqual(self.decide(answers)["action"], action)

    def test_the_pull_request_that_takes_an_update_back_never_merges_itself(self):
        taken = cases.distribution()
        taken["pull"]["head"] = "take-back/bump/debian-14-slim"
        self.assertEqual(self.decide(green(taken))["action"], "wait")
        self.assertIn("is no branch of github-actions[bot]", self.log.getvalue())


class TestAnswers(Case):
    """What GitHub says arrives at the verdict; each case changes one thing about a green update."""

    CHECKS = f"commits/{cases.HEAD}/check-runs"
    STATUSES = f"commits/{cases.HEAD}/status"

    def refused(self, path, *place, because):
        """
        Args:
            path: of an answer.
            place: the keys down to one value and its new value.
            because: words of the reason.
        """
        *keys, last, value = place
        answers = green(cases.action())
        inner = answers[path]
        for key in keys:
            inner = inner[key]
        inner[last] = value
        with self.subTest(path=path, place=place):
            self.assertEqual(self.decide(answers)["action"], "wait")
            self.assertIn(because, self.log.getvalue())

    def test_who_opened_the_pull_request_and_where_it_goes(self):
        self.refused("pulls/15", "user", "login", "someone", because="someone is no update bot")
        self.refused("pulls/15", "user", "id", 7, because="is no update bot")
        self.refused("pulls/15", "head", "repo", "full_name", "else/fork", because="comes from else/fork")
        self.refused("pulls/15", "base", "ref", "stable", because="it goes to stable")
        self.refused("pulls/15", "state", "closed", because="closed or a draft")
        self.refused("pulls/15", "draft", True, because="closed or a draft")

    def test_who_made_its_commits(self):
        self.refused("pulls/15", "commits", 2, because="did not name every commit")
        path = "pulls/15/commits"
        self.refused(path, 0, "author", "login", "someone", because="is not by dependabot[bot]")
        self.refused(path, 0, "committer", "login", "someone", because="is not by dependabot[bot]")
        self.refused(path, 0, "commit", "verification", "verified", False, because="has no verified signature")

    def test_what_the_checks_and_statuses_say(self):
        red = "🧪 / 🧪 arch linux/amd64"
        at = [check["name"] for check in cases.action()["checks"]].index(red)
        checks = (self.CHECKS, "check_runs", at)
        self.refused(*checks, "conclusion", "failure", because=f"check {red} is failure")
        self.refused(*checks, "status", "in_progress", because=f"check {red} is in_progress")
        self.refused(*checks, "head_sha", cases.FOREIGN, because=f"check {red} ran on another commit")
        self.refused(*checks, "name", "something else", because=f"check {red} is missing")
        self.refused(*checks, "app", "slug", "another-app", because=f"check {red} is missing")
        self.refused(self.STATUSES, "statuses", 0, "state", "pending", because="status app is pending")

    def test_an_update_that_somebody_took_back_or_wants_to(self):
        for state, merged_at, action in (
            ("open", None, "wait"),
            ("closed", "2026-01-02T00:00:00Z", "wait"),
            ("closed", None, "merge"),
        ):
            with self.subTest(state=state, merged_at=merged_at):
                answers = green(cases.action())
                answers[take_backs(cases.action())] = [{"state": state, "merged_at": merged_at}]
                self.assertEqual(self.decide(answers)["action"], action)

    def test_what_main_changed_since(self):
        workflow = {"filename": ".github/workflows/security.yml"}
        renamed = {"filename": "x", "previous_filename": ".github/workflows/security.yml"}
        for files in ([workflow], [renamed]):
            self.refused(f"compare/{cases.HEAD}...main", "files", files, because="waits for a rebase")
        many = [{"filename": f"{number}"} for number in range(300)]
        self.refused(f"compare/{cases.HEAD}...main", "files", many, because="no answer: main_changed")


class TestUnanswered(Case):
    def test_every_answer_that_github_does_not_give_keeps_the_update_open(self):
        for path in green(cases.action()):
            if path in ("commits/main", OPEN, CLOSED, *runs(MAIN)):
                continue
            for trouble in (Unanswered("502"), {}, None):
                with self.subTest(path=path, trouble=trouble):
                    self.assertEqual(self.decide({**green(cases.action()), path: trouble})["action"], "wait")

    def test_no_answer_from_the_osv_database(self):
        world = Fake(green(cases.action()))
        world.found = Unanswered("503")
        self.assertEqual(self.decide(None, world)["action"], "wait")
        self.assertIn("no answer from the OSV database", self.log.getvalue())

    def test_no_answer_about_the_tag(self):
        world = Fake(green(cases.action()))
        world.tags = Unanswered("timeout")
        self.assertEqual(self.decide(None, world)["action"], "wait")
        self.assertIn("no answer which commit", self.log.getvalue())

    def test_no_answer_about_main_ends_red_and_names_no_action(self):
        for path in ("commits/main", *runs(MAIN)):
            out, log = io.StringIO(), io.StringIO()
            with (
                self.subTest(path=path),
                unittest.mock.patch.dict(os.environ, GITHUB_REPOSITORY="someone/base-images"),
                unittest.mock.patch.object(
                    program, "outside", return_value=Fake({**green(cases.action()), path: Unanswered("502")})
                ),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(log),
            ):
                self.assertEqual(program.main(), 1)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("nothing merges itself", log.getvalue())

    def test_without_a_repository_it_ends_with_an_error(self):
        with unittest.mock.patch.dict(os.environ):
            os.environ.pop("GITHUB_REPOSITORY", None)
            with self.assertRaisesRegex(KeyError, "GITHUB_REPOSITORY"):
                program.main()


class TestFacts(unittest.TestCase):
    def test_the_head_is_asked_for_again_at_the_end(self):
        answers = green(cases.action())
        moved = pull(cases.action())
        moved["head"]["sha"] = cases.FOREIGN
        answers["pulls/15"] = [(pull(cases.action()),), (moved,)]
        self.assertEqual(
            reasons(facts_of(Fake(answers), 15, "green")),
            [f"the head moved to {cases.FOREIGN} after the test"],
        )

    def test_a_deleted_fork_and_an_unknown_author_are_no_reason_to_crash(self):
        answers = green(cases.action())
        answers["pulls/15"]["head"]["repo"] = None
        answers["pulls/15/commits"][0].update(author=None, committer=None)
        self.assertEqual(len(reasons(facts_of(Fake(answers), 15, "green"))), 2)

    def test_the_database_is_asked_for_every_name_and_for_the_commit(self):
        world = Fake(green(cases.action()))
        facts_of(world, 15, "green")
        names = {query["package"]["name"] for query in world.queries if "package" in query}
        self.assertEqual(names, {"someone/scan-action", "someone/scan-action/upload"})
        self.assertFalse([query for query in world.queries if "version" in query])
        self.assertIn({"commit": cases.PINNED}, world.queries)


if __name__ == "__main__":
    unittest.main()
