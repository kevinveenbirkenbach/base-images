import contextlib
import io
import unittest
import unittest.mock

from updates.merge import main, merge
from updates.world import Unanswered

from tests.utils import cases
from tests.utils.stubs import Stubs

R = "repos/someone/base-images"
MAIN = "d4" * 20
STARTED = [
    ("POST", "actions/workflows/ci.yml/dispatches", {"ref": "main"}),
    ("POST", "actions/workflows/security.yml/dispatches", {"ref": "main"}),
]


class TestMerge(unittest.TestCase):
    def merge(self, answers, pulls):
        self.log = io.StringIO()
        dispatches = {f"POST {R}/{path}": "" for _, path, _ in STARTED}
        with Stubs({**dispatches, **answers}, MAIN=MAIN, PULLS=pulls) as stubs, contextlib.redirect_stdout(self.log):
            self.code = main()
        return stubs.sent()

    def test_it_names_the_tested_commit_and_starts_the_tests_of_main(self):
        answers = {f"GET {R}/commits/main": {"sha": MAIN}, f"PUT {R}/pulls/15/merge": {"merged": True}}
        sent = self.merge(answers, f"15:{cases.HEAD} 16:{cases.PINNED}")
        merged = ("PUT", "pulls/15/merge", {"sha": cases.HEAD, "merge_method": "merge"})
        self.assertEqual((self.code, sent), (0, [merged, *STARTED]))

    def test_the_next_update_gets_its_turn_when_github_refuses_one(self):
        answers = {f"GET {R}/commits/main": {"sha": MAIN}, f"PUT {R}/pulls/16/merge": {"merged": True}}
        sent = self.merge(answers, f"15:{cases.HEAD} 16:{cases.PINNED}")
        self.assertEqual(self.code, 0)
        self.assertEqual([path for _, path, _ in sent][:2], ["pulls/15/merge", "pulls/16/merge"])
        self.assertIn("::error::#15 stays open", self.log.getvalue())

    def test_the_run_is_red_when_github_merges_nothing(self):
        sent = self.merge({f"GET {R}/commits/main": {"sha": MAIN}}, f"15:{cases.HEAD}")
        self.assertEqual((self.code, len(sent)), (1, 1))

    def test_nothing_merges_when_main_moved_since_it_was_judged(self):
        answers = {f"GET {R}/commits/main": {"sha": cases.FOREIGN}, f"PUT {R}/pulls/15/merge": {}}
        sent = self.merge(answers, f"15:{cases.HEAD}")
        self.assertEqual((self.code, sent), (0, []))

    def test_nothing_else_merges_when_the_answer_to_a_merge_was_lost(self):
        commits = [{"sha": MAIN}, {"sha": cases.FOREIGN}]
        world = unittest.mock.Mock(**{"get.side_effect": commits, "send.side_effect": Unanswered("timeout")})
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(merge(world, MAIN, [f"15:{cases.HEAD}", f"16:{cases.PINNED}"]), 0)
        self.assertEqual([call.args[1] for call in world.send.call_args_list], ["pulls/15/merge"])


if __name__ == "__main__":
    unittest.main()
