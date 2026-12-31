import http.server
import json
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from updates.world import Unanswered, World

from tests.utils.stubs import Stubs


class Database(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        code, text = self.server.answers.pop(0)
        self.send_response(code)
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, *_):
        return


class TestReports(unittest.TestCase):
    def ask(self, *answers):
        server = http.server.HTTPServer(("127.0.0.1", 0), Database)
        self.addCleanup(server.server_close)
        server.answers, server.asked = list(answers), []
        for _ in answers:
            threading.Thread(target=server.handle_request, daemon=True).start()
        self.asked = server.asked
        return World("someone/base-images", "", f"http://127.0.0.1:{server.server_port}/").reports({"commit": "a"})

    def test_no_report(self):
        self.assertEqual(self.ask((200, "{}")), [])

    def test_every_page_is_read(self):
        pages = [{"vulns": [{"id": "1"}], "next_page_token": "t"}, {"vulns": [{"id": "2"}]}]
        self.assertEqual(self.ask(*((200, json.dumps(page)) for page in pages)), [{"id": "1"}, {"id": "2"}])
        self.assertEqual(self.asked, [{"commit": "a"}, {"commit": "a", "page_token": "t"}])

    def test_no_answer(self):
        for answer in ((503, "{}"), (400, '{"message": "invalid ecosystem"}'), (200, "<html>"), (200, "[]")):
            with self.subTest(answer=answer), self.assertRaises(Unanswered):
                self.ask(answer)

    def test_nobody_listens(self):
        with self.assertRaises(Unanswered):
            World("someone/base-images", "", "http://127.0.0.1:9/").reports({"commit": "a"})


class TestTags(unittest.TestCase):
    def git(self, *words):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *words],
            cwd=self.server / "someone" / "scan-action",
            env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull},
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = Path(folder.name)
        (self.server / "someone" / "scan-action").mkdir(parents=True)
        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "one")
        self.commit = self.git("rev-parse", "HEAD")
        self.world = World("someone/base-images", str(self.server), "")

    def test_a_tag_names_its_commit(self):
        self.git("tag", "v1.0.0")
        self.assertEqual(self.world.tag("someone/scan-action", "v1.0.0"), self.commit)

    def test_a_tag_with_a_message_names_its_commit_too(self):
        self.git("tag", "-a", "-m", "release", "v1.0.0")
        self.assertEqual(self.world.tag("someone/scan-action", "v1.0.0"), self.commit)

    def test_a_longer_name_is_not_the_tag(self):
        self.git("tag", "x/v1.0.0")
        self.assertEqual(self.world.tag("someone/scan-action", "v1.0.0"), "")

    def test_a_repository_that_does_not_answer(self):
        with self.assertRaises(Unanswered):
            self.world.tag("someone/gone", "v1.0.0")


class TestGitHub(unittest.TestCase):
    def test_every_page_is_read(self):
        path = "repos/someone/base-images/commits/a/check-runs?per_page=100&page="
        with Stubs(
            {
                f"GET {path}1": {"total_count": 3, "check_runs": [1, 2]},
                f"GET {path}2": {"total_count": 3, "check_runs": [3]},
            }
        ):
            self.assertEqual(
                World("someone/base-images", "", "").pages("commits/a/check-runs", "check_runs"), [1, 2, 3]
            )

    def test_a_list_that_ends_too_early_is_no_answer(self):
        path = "repos/someone/base-images/commits/a/check-runs?per_page=100&page="
        with (
            Stubs(
                {
                    f"GET {path}1": {"total_count": 3, "check_runs": [1, 2]},
                    f"GET {path}2": {"total_count": 3, "check_runs": []},
                }
            ),
            self.assertRaises(Unanswered),
        ):
            World("someone/base-images", "", "").pages("commits/a/check-runs", "check_runs")

    def test_every_page_of_a_plain_list_is_read(self):
        path = "GET repos/someone/base-images/pulls?state=open&per_page=100&page="
        with Stubs({f"{path}1": [1] * 100, f"{path}2": [2]}):
            self.assertEqual(World("someone/base-images", "", "").rows("pulls?state=open"), [1] * 100 + [2])

    def test_something_else_than_a_list_is_no_answer(self):
        with (
            Stubs({"GET repos/someone/base-images/pulls?per_page=100&page=1": {"message": "moved"}}),
            self.assertRaises(Unanswered),
        ):
            World("someone/base-images", "", "").rows("pulls")

    def test_the_wanted_form_of_an_answer_is_asked_for(self):
        with Stubs({"GET repos/someone/base-images/pulls/1 as application/vnd.github.diff": "diff"}):
            world = World("someone/base-images", "", "")
            self.assertEqual(world.text("pulls/1", "application/vnd.github.diff"), "diff")

    def test_a_refused_call_is_no_answer(self):
        with Stubs({}), self.assertRaises(Unanswered) as refused:
            World("someone/base-images", "", "").get("pulls/1")
        self.assertIn("HTTP 403", str(refused.exception))

    def test_a_body_arrives_as_it_was_sent(self):
        with Stubs({"PUT repos/someone/base-images/x": {"done": True}}) as stubs:
            self.assertEqual(World("someone/base-images", "", "").send("PUT", "x", {"a": [1]}), {"done": True})
        self.assertEqual(stubs.calls(), [("PUT", "x", {"a": [1]})])


if __name__ == "__main__":
    unittest.main()
