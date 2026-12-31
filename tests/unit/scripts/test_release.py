import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.utils.workflows import ROOT

RELEASES = (
    ("debian", "debian_version", "13.8\n", "13.8"),
    ("ubuntu", "os-release", 'VERSION_ID="26.04"\nVERSION="26.04.1 LTS (Resolute Raccoon)"\n', "26.04.1"),
    ("fedora", "os-release", 'VERSION="44 (Container Image)"\nVERSION_ID=44\n', "44"),
    ("centos", "os-release", 'VERSION="10 (Coughlan)"\nVERSION_ID="10"\n', "10"),
)
NO_RELEASES = (
    ("debian", "debian_version", "forky/sid\n", "forky/sid"),
    ("ubuntu", "os-release", 'VERSION_ID="28.04"\nVERSION="28.04-beta1 LTS"\n', "28.04-beta1"),
    ("fedora", "os-release", "VERSION_ID=45-beta2\n", "45-beta2"),
    ("centos", "os-release", 'VERSION_ID="11-rc1"\n', "11-rc1"),
)


def printed(program):
    return subprocess.run(["bash", "-c", program], capture_output=True, text=True, check=True).stdout.strip()


def release_of(distro, name, text):
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / name).write_text(text, encoding="utf-8")
        command = printed(f"source '{ROOT}/scripts/build/distros.sh'; full_version_cmd {distro}")
        return printed(command.replace("/etc/", f"{folder}/"))


class TestRelease(unittest.TestCase):
    def test_the_most_complete_release_is_read_out_of_the_image(self):
        for distro, name, text, release in RELEASES:
            with self.subTest(distro=distro):
                self.assertEqual(release_of(distro, name, text), release)

    def test_what_is_no_number_is_not_turned_into_one(self):
        for distro, name, text, shown in NO_RELEASES:
            with self.subTest(distro=distro):
                self.assertEqual(release_of(distro, name, text), shown)


if __name__ == "__main__":
    unittest.main()
