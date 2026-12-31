import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.utils.stubs import Stubs
from tests.utils.workflows import ROOT, lacking, load

R = "repos/someone/base-images"
HUB = "https://hub.docker.com/v2/repositories/library"
DEBIAN = f"{HUB}/debian/tags/14-slim"
BRANCH = "bump/debian-14-slim"
PULLS = f"GET {R}/pulls?state=all&head=someone:{BRANCH}"
RUNS = f"GET {R}/actions/workflows/ci.yml/runs?event=workflow_dispatch&branch={BRANCH}"
TESTED = ("POST", "actions/workflows/ci.yml/dispatches", {"ref": BRANCH})


class TestNewMajor(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.origin, self.clone = Path(folder.name) / "origin", Path(folder.name) / "clone"
        self.clone.mkdir()
        shutil.copytree(ROOT / "scripts" / "build", self.clone / "scripts" / "build")
        distros = self.clone / "scripts" / "build" / "distros.sh"
        self.files, pins = re.subn(r":=debian:[^}]*}", ":=debian:13-slim}", distros.read_text(encoding="utf-8"))
        self.assertEqual(pins, 1)
        distros.write_text(self.files, encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "one")
        self.base = self.git("rev-parse", "HEAD")
        subprocess.run(["git", "clone", "-q", "--bare", self.clone, self.origin], check=True)
        self.git("remote", "add", "origin", str(self.origin))

    def git(self, *words):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *words],
            cwd=self.clone,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def answers(self, *pulls):
        return {
            PULLS: [{"state": state} for state in pulls],
            RUNS: {"total_count": 0},
            f"POST {R}/git/trees": {"sha": "tree"},
            f"POST {R}/git/commits": {"sha": "commit"},
            f"POST {R}/git/refs": {},
            f"POST {R}/pulls": {"html_url": "https://example.com/18"},
            f"POST {R}/actions/workflows/ci.yml/dispatches": "",
        }

    def open_it(self, answers):
        return self.run_it(answers, "--open-pr", held="other:1")

    def run_it(self, answers, *words, held):
        """
        Args:
            answers: of GitHub by METHOD and path.
            words: behind the name of the script.
            held: the new majors that wait for a person.

        Returns:
            What the script sent to GitHub while Debian 14 is published.
        """
        with Stubs(answers, "curl", PUBLISHED=DEBIAN, HELD_BACK=held) as stubs:
            self.done = subprocess.run(
                ["bash", "scripts/build/new-major.sh", *words],
                cwd=self.clone,
                env=os.environ,
                capture_output=True,
                text=True,
                check=False,
            )
        self.calls = stubs.calls()
        return stubs.sent()

    def test_the_pull_request_starts_its_tests_by_itself(self):
        tree, commit, branch, opened, tested = self.open_it(self.answers())
        self.assertEqual(self.done.returncode, 0, self.done.stderr)
        [file] = tree[2]["tree"]
        self.assertEqual((tree[2]["base_tree"], file["path"]), (self.base, "scripts/build/distros.sh"))
        self.assertEqual(file["mode"], "100755")
        self.assertEqual(file["content"], self.files.replace(":=debian:13-slim}", ":=debian:14-slim}"))
        self.assertEqual(commit[2]["parents"], [self.base])
        self.assertEqual(branch[2], {"ref": f"refs/heads/{BRANCH}", "sha": "commit"})
        self.assertEqual((opened[2]["base"], opened[2]["head"]), ("main", BRANCH))
        self.assertEqual(tested, TESTED)

    def test_its_workflow_has_every_right_that_the_script_needs(self):
        job = load("cron-new-major.yml")["jobs"]["detect"]
        [_, _, *words] = shlex.split(job["steps"][-1]["run"])
        self.assertEqual(len(self.run_it(self.answers(), *words, held="other:1")), 5)
        self.assertEqual(lacking(job, self.calls), set())

    def test_the_commit_names_nobody_so_that_github_signs_it(self):
        commit = self.open_it(self.answers())[1]
        self.assertEqual(set(commit[2]), {"message", "tree", "parents"})

    def test_a_refused_pull_request_is_red_and_tried_again_on_the_next_day(self):
        answers = self.answers()
        del answers[f"POST {R}/pulls"]
        self.open_it(answers)
        self.assertNotEqual(self.done.returncode, 0)
        self.git("push", "-q", "origin", f"main:{BRANCH}")
        self.open_it(answers)
        self.assertNotEqual(self.done.returncode, 0)
        sent = self.open_it(self.answers())
        self.assertEqual([path for _, path, _ in sent], ["pulls", TESTED[1]])

    def test_tests_that_never_started_are_started_later(self):
        self.assertEqual(self.open_it(self.answers("open")), [TESTED])

    def test_an_open_pull_request_with_its_tests_is_left_alone(self):
        self.assertEqual(self.open_it({**self.answers("open"), RUNS: {"total_count": 1}}), [])

    def test_a_closed_pull_request_is_not_opened_again(self):
        self.assertEqual(self.open_it(self.answers("closed")), [])
        self.assertEqual(self.done.returncode, 0)

    def test_a_major_that_the_owner_holds_back_gets_no_pull_request(self):
        self.assertEqual(self.run_it({}, "--open-pr", held="other:1 debian:14-slim"), [])
        self.assertEqual(self.done.returncode, 0, self.done.stderr)
        self.assertIn("debian:14-slim waits for a person", self.done.stdout)

    def test_the_list_of_the_repository_counts_when_nobody_names_another(self):
        distros = self.clone / "scripts" / "build" / "distros.sh"
        text, lists = re.subn(r'HELD_BACK="[^"]*"', 'HELD_BACK="debian:14-slim"', self.files)
        self.assertEqual(lists, 1)
        distros.write_text(text, encoding="utf-8")
        self.assertEqual(self.run_it({}, "--open-pr", held=""), [])
        self.assertEqual(self.done.returncode, 0, self.done.stderr)
        self.assertIn("debian:14-slim waits for a person", self.done.stdout)

    def test_nothing_is_sent_without_the_word_for_it(self):
        self.assertEqual(self.run_it({}, held="other:1"), [])
        self.assertIn("debian:13-slim -> debian:14-slim", self.done.stdout)


if __name__ == "__main__":
    unittest.main()
