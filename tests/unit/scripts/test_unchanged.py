import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.utils.stubs import FOLDER
from tests.utils.workflows import ROOT

SCRIPTS = Path("scripts") / "installation"


class TestUnchanged(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.bin = self.folder / "bin"
        self.bin.mkdir()
        shutil.copy(FOLDER / "published.sh", self.bin / "docker")
        for tool in ("dpkg-query", "rpm"):
            (self.bin / tool).symlink_to(shutil.which("echo"))
        for image in ("built", "published"):
            shutil.copytree(ROOT / SCRIPTS, self.folder / image / SCRIPTS)

    def pushes(self, distro):
        """
        Args:
            distro: the distribution to publish.

        Returns:
            How many builds of a publishing run push an image.
        """
        calls = self.folder / "calls"
        calls.write_text("", encoding="utf-8")
        done = subprocess.run(
            ["bash", ROOT / "scripts" / "build" / "image.sh", "--distro", distro, "--publish", "--owner", "someone"],
            env={
                **os.environ,
                "PATH": f"{self.bin}:{os.environ['PATH']}",
                "CALLS": str(calls),
                "IMAGES": str(self.folder),
            },
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return sum(" --push " in line for line in calls.read_text(encoding="utf-8").splitlines())

    def test_nothing_is_pushed_when_neither_packages_nor_scripts_changed(self):
        for distro in ("debian", "fedora"):
            with self.subTest(distro=distro):
                self.assertEqual(self.pushes(distro), 0)

    def test_a_changed_script_is_pushed_although_the_packages_are_the_same(self):
        for distro, name in (
            ("debian", "apt.sh"),
            ("debian", "debian/dependencies.sh"),
            ("fedora", "os_resolver.sh"),
            ("fedora", "fedora/dependencies.sh"),
        ):
            with self.subTest(distro=distro, name=name):
                script = self.folder / "published" / SCRIPTS / name
                newer = script.read_text(encoding="utf-8")
                script.write_text("echo older\n", encoding="utf-8")
                self.assertEqual(self.pushes(distro), 1)
                script.write_text(newer, encoding="utf-8")

    def test_an_image_that_was_never_published_is_pushed(self):
        shutil.rmtree(self.folder / "published")
        self.assertEqual(self.pushes("debian"), 1)


if __name__ == "__main__":
    unittest.main()
