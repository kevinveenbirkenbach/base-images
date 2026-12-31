import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.utils.stubs import FOLDER
from tests.utils.workflows import ROOT

OF_THE_HOST = ("bash", "dirname", "grep", "ln", "mkdir", "mktemp", "true", "uname")
TOOLCHAIN = ("git", "curl", "gpg", "rsync", "cc")
STAND_INS = {"docker": "container", "python3": "python3", "pacman-conf": "pacman-conf"}


class TestContract(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bin = Path(folder.name)
        for name in OF_THE_HOST:
            (self.bin / name).symlink_to(shutil.which(name))
        for name, stub in STAND_INS.items():
            shutil.copy(FOLDER / f"{stub}.sh", self.bin / name)
        self.install("true", *TOOLCHAIN)
        self.kept_out = "usr/share/doc/* usr/bin/captree"

    def install(self, answer, *programs):
        """
        Args:
            answer: true or false, the program that answers in their place.
            programs: names of what the image has from now on.
        """
        for program in programs:
            (self.bin / program).symlink_to(shutil.which(answer))

    def judged(self):
        """
        Returns:
            Whether the image passes, and what the contract says.
        """
        done = subprocess.run(
            ["bash", ROOT / "scripts" / "test" / "contract.sh", "base:probe"],
            env={"PATH": str(self.bin), "TMPDIR": str(self.bin), "KEPT_OUT": self.kept_out},
            capture_output=True,
            text=True,
            check=False,
        )
        return done.returncode == 0, done.stdout + done.stderr

    def assert_refused(self, reason):
        passes, said = self.judged()
        self.assertFalse(passes, said)
        self.assertIn(reason, said)

    def test_an_image_with_the_whole_toolchain_passes(self):
        passes, said = self.judged()
        self.assertTrue(passes, said)

    def test_an_image_without_one_tool_is_refused(self):
        (self.bin / "rsync").unlink()
        self.assert_refused("missing: rsync")

    def test_an_arch_image_needs_a_yay_that_runs(self):
        self.install("true", "pacman")
        self.assert_refused("missing: yay")
        self.install("false", "yay")
        self.assert_refused("not runnable: yay")
        (self.bin / "yay").unlink()
        self.install("true", "yay")
        passes, said = self.judged()
        self.assertTrue(passes, said)

    def test_a_program_that_is_left_out_does_not_come_back(self):
        for program in ("captree", "pebble"):
            with self.subTest(program=program):
                self.install("true", program)
                self.assert_refused(f"left out on purpose, but there: {program}")
                (self.bin / program).unlink()

    def test_an_arch_image_keeps_captree_out_of_the_next_update(self):
        self.install("true", "pacman", "yay")
        self.kept_out = "usr/share/doc/*"
        self.assert_refused("the next update of its package brings captree back")


if __name__ == "__main__":
    unittest.main()
