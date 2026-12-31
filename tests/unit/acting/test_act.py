import contextlib
import io
import unittest

from updates.act import main

from tests.utils.stubs import Stubs

R = "repos/someone/base-images"
MAIN = "d4" * 20


class Case(unittest.TestCase):
    def act(self, action, answers, **env):
        self.log = io.StringIO()
        dispatches = {f"POST {R}/actions/workflows/{name}/dispatches": "" for name in ("ci.yml", "security.yml")}
        with Stubs({**dispatches, **answers}, **env) as stubs, contextlib.redirect_stdout(self.log):
            self.code = main(action)
        return stubs.sent()


class TestAct(Case):
    def test_only_the_missing_tests_of_main_start(self):
        started = ("POST", "actions/workflows/security.yml/dispatches", {"ref": "main"})
        self.assertEqual(self.act("start", {}, WORKFLOWS="security.yml"), [started])


class TestTakeBack(Case):
    BRANCH = "take-back/bump/debian-14-slim"

    def answers(self):
        return {
            f"GET {R}/pulls/15": {
                "title": "chore(debian): pin debian:14-slim",
                "merge_commit_sha": MAIN,
                "head": {"ref": "bump/debian-14-slim"},
            },
            f"GET {R}/git/commits/{MAIN}": {"parents": [{"sha": "before"}, {"sha": "update"}]},
            f"GET {R}/git/commits/before": {"tree": {"sha": "tree-before"}},
            f"GET {R}/git/matching-refs/heads/{self.BRANCH}?per_page=100&page=1": [
                {"ref": f"refs/heads/{self.BRANCH}-2", "object": {"sha": "other"}}
            ],
            f"POST {R}/git/refs": {},
            f"POST {R}/git/commits": {"sha": "taken-back"},
            f"PATCH {R}/git/refs/heads/{self.BRANCH}": {},
            f"GET {R}/actions/workflows/ci.yml/runs?event=workflow_dispatch&branch={self.BRANCH}": {"total_count": 0},
            f"POST {R}/pulls": {"number": 18},
        }

    def test_the_pull_request_restores_the_files_of_the_commit_before(self):
        sent = self.act("take-back", self.answers(), PULLS="15")
        branch, commit, moved, tested, opened = sent
        self.assertEqual(branch[2], {"ref": f"refs/heads/{self.BRANCH}", "sha": "before"})
        self.assertEqual((commit[2]["tree"], commit[2]["parents"]), ("tree-before", ["before", MAIN]))
        self.assertEqual(moved[1:], (f"git/refs/heads/{self.BRANCH}", {"sha": "taken-back", "force": False}))
        self.assertEqual((opened[2]["head"], opened[2]["base"]), (self.BRANCH, "main"))
        self.assertEqual(tested, ("POST", "actions/workflows/ci.yml/dispatches", {"ref": self.BRANCH}))

    def test_an_earlier_try_goes_on_where_it_ended(self):
        moved = f"git/refs/heads/{self.BRANCH}"
        rest = ["actions/workflows/ci.yml/dispatches", "pulls"]
        for commit, expected in (("before", ["git/commits", moved, *rest]), ("taken-back", rest)):
            with self.subTest(commit=commit):
                refs = [{"ref": f"refs/heads/{self.BRANCH}", "object": {"sha": commit}}]
                path = f"GET {R}/git/matching-refs/heads/{self.BRANCH}?per_page=100&page=1"
                sent = self.act("take-back", {**self.answers(), path: refs}, PULLS="15")
                self.assertEqual([path for _, path, _ in sent], expected)

    def test_its_tests_start_once_although_github_refuses_the_pull_request(self):
        tested = f"GET {R}/actions/workflows/ci.yml/runs?event=workflow_dispatch&branch={self.BRANCH}"
        sent = self.act("take-back", {**self.answers(), tested: {"total_count": 1}}, PULLS="15")
        self.assertNotIn("actions/workflows/ci.yml/dispatches", [path for _, path, _ in sent])
        self.assertEqual(sent[-1][1], "pulls")


if __name__ == "__main__":
    unittest.main()
