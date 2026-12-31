import unittest

from updates.pins import Pin, changes

from tests.utils import cases

OLD = "uses: someone/scan-action@" + "fa" * 20 + "  # v2.5.0"
NEW = "uses: someone/scan-action@" + "23" * 20 + "  # v2.6.0"


def diff(*lines, header=""):
    return diff_of(".github/workflows/ci.yml", *lines, header=header)


def diff_of(path, *lines, header=""):
    removed = sum(not line.startswith("+") for line in lines)
    added = sum(not line.startswith("-") for line in lines)
    return "\n".join(
        [
            f"diff --git a/{path} b/{path}",
            *([header] if header else []),
            "index ae5c0ba..18f3378 100644",
            f"--- a/{path}",
            f"+++ b/{path}",
            f"@@ -1,{removed} +1,{added} @@",
            *lines,
            "",
        ]
    )


class TestPins(unittest.TestCase):
    def test_an_action_and_its_commit(self):
        pins, foreign = changes(cases.ACTION_DIFF)
        self.assertEqual(foreign, [])
        self.assertEqual(
            pins,
            [
                Pin(
                    "action",
                    ".github/workflows/security.yml",
                    "someone/scan-action/upload",
                    "v2.5.0",
                    "v2.6.0",
                    cases.PINNED,
                )
            ],
        )
        self.assertEqual(pins[0].repository, "someone/scan-action")

    def test_the_same_action_in_two_neighbouring_lines_and_two_files(self):
        one = diff(f"-  {OLD}", f"-  {OLD}", f"+  {NEW}", f"+  {NEW}")
        two = diff_of(".github/workflows/call-test.yml", " on:", f"-      - {OLD}", f"+      - {NEW}", " jobs:")
        pins, foreign = changes(one + two)
        self.assertEqual((len(pins), foreign), (3, []))

    def test_git_names_no_number_when_a_side_has_one_line(self):
        one = diff(f"-{OLD}", f"+{NEW}").replace("@@ -1,1 +1,1 @@", "@@ -5 +5 @@")
        self.assertIn("@@ -5 +5 @@", one)
        pins, foreign = changes(one + diff(f"-{OLD}", f"+{NEW}"))
        self.assertEqual((len(pins), foreign), (2, []))

    def test_every_distribution(self):
        moves = {
            "DEBIAN": ("debian:13-slim", "debian:14-slim"),
            "UBUNTU": ("ubuntu:26.04", "ubuntu:28.04"),
            "FEDORA": ("fedora:44", "fedora:45"),
            "CENTOS": ("quay.io/centos/centos:stream10", "quay.io/centos/centos:stream11"),
        }
        for name, (old, new) in moves.items():
            with self.subTest(name=name):
                pins, foreign = changes(
                    diff_of(
                        "scripts/build/distros.sh",
                        f'-: "${{BASE_IMAGE_{name}:={old}}}"',
                        f'+: "${{BASE_IMAGE_{name}:={new}}}"',
                    )
                )
                self.assertEqual(foreign, [])
                self.assertEqual([(pin.kind, pin.commit) for pin in pins], [("image", "")])


class TestForeignLines(unittest.TestCase):
    def foreign(self, text):
        pins, foreign = changes(text)
        self.assertEqual(pins, [])
        self.assertTrue(foreign)

    def test_an_action_becomes_another_one(self):
        self.foreign(diff(f"-{OLD}", f"+{NEW.replace('someone', 'other')}"))

    def test_an_action_loses_its_commit(self):
        self.foreign(diff(f"-{OLD}", "+uses: someone/scan-action@v2.6.0"))

    def test_the_version_goes_down_or_stays(self):
        self.foreign(diff(f"-{NEW}", f"+{OLD}"))
        self.foreign(diff(f"-{OLD}", f"+{OLD.replace('fa', '23')}"))

    def test_text_stands_behind_the_pin(self):
        self.foreign(diff(f"-{OLD}", f"+{NEW} and more"))

    def test_a_line_is_added_or_removed(self):
        self.foreign(diff(" on:", f"+{NEW}"))
        self.foreign(diff(f"-{OLD}", " on:"))
        self.foreign(diff(f"-{OLD}", f"+{NEW}", f"+{NEW}"))

    def test_the_pin_stands_in_another_file(self):
        self.foreign(diff_of("README.md", f"-{OLD}", f"+{NEW}"))
        self.foreign(diff_of("scripts/build/distros.sh", f"-{OLD}", f"+{NEW}"))

    def test_an_image_becomes_another_one(self):
        for new in ("other:14-slim", "debian:14", "debian:14-fat", "other/debian:14-slim"):
            with self.subTest(new=new):
                self.foreign(
                    diff_of(
                        "scripts/build/distros.sh",
                        '-: "${BASE_IMAGE_DEBIAN:=debian:13-slim}"',
                        f'+: "${{BASE_IMAGE_DEBIAN:={new}}}"',
                    )
                )


class TestForeignChanges(unittest.TestCase):
    def test_more_than_lines_changes(self):
        for header in ("new file mode 100644", "deleted file mode 100644", "old mode 100644", "similarity index 9%"):
            with self.subTest(header=header):
                self.assertEqual(changes(diff(f"-{OLD}", f"+{NEW}", header=header))[1], [header])

    def test_a_file_is_renamed(self):
        moved = diff(f"-{OLD}", f"+{NEW}").replace("a/.github/workflows/ci.yml b/", "a/.github/workflows/old.yml b/")
        self.assertTrue(changes(moved)[1])

    def test_the_last_line_loses_its_end(self):
        self.assertIn(
            "\\ No newline at end of file", changes(diff(f"-{OLD}", f"+{NEW}", "\\ No newline at end of file"))[1]
        )

    def test_a_changed_line_looks_like_the_head_of_a_file(self):
        pins, foreign = changes(diff(f"-{OLD}", f"+{NEW}", " on:", "--- a/x", "+++ b/x"))
        self.assertEqual(len(pins), 1)
        self.assertEqual(len(foreign), 1)

    def test_an_unknown_end_is_no_quiet_line(self):
        self.assertEqual(changes(cases.ACTION_DIFF + "Binary files differ\n")[1], ["Binary files differ"])


if __name__ == "__main__":
    unittest.main()
