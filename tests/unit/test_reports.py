import unittest

from updates.pins import Pin
from updates.reports import hits

from tests.utils import cases


class TestReports(unittest.TestCase):
    def hits(self, version, found):
        return self.hits_of("someone/scan-action", version, found)

    def hits_of(self, name, version, found):
        pin = Pin("action", ".github/workflows/security.yml", name, "v0", version, cases.PINNED)
        return hits(pin, {"package": [found], "commit": []})

    def test_a_range_covers_what_lies_between_its_ends(self):
        found = cases.report("someone/scan-action", [{"introduced": "3.26.11"}, {"fixed": "3.28.3"}])
        expected = {"v3.26.10": 0, "v3.26.11": 1, "3.28.2": 1, "v3.28.3": 0, "v3.28": 1, "v4": 0}
        self.assertEqual({version: len(self.hits(version, found)) for version in expected}, expected)

    def test_the_order_of_the_events_makes_no_difference(self):
        events = [{"introduced": "3"}, {"fixed": "4"}, {"introduced": "1"}, {"fixed": "2"}]
        found = cases.report("someone/scan-action", events)
        self.assertEqual([len(self.hits(one, found)) for one in ("v1.5", "v2.5", "v3.5", "v4.0")], [1, 0, 1, 0])
        only = cases.report("someone/scan-action", [{"last_affected": "3.0.1"}, {"introduced": "3.0.1"}])
        self.assertEqual([len(self.hits(one, only)) for one in ("v3.0.0", "v3.0.1", "v3.0.2")], [0, 1, 0])

    def test_a_short_end_covers_its_whole_line(self):
        ends = cases.report("someone/scan-action", [{"introduced": "0"}, {"last_affected": "2"}])
        limit = cases.report("someone/scan-action", [{"introduced": "0"}], last_known_affected_version_range="<= 2")
        for found in (ends, limit):
            self.assertEqual([len(self.hits(one, found)) for one in ("v2.3.1", "v3.0.0")], [1, 0])

    def test_every_range_and_every_entry_of_a_report_counts(self):
        name, away, here = "someone/scan-action", [{"introduced": "9"}], [{"introduced": "1"}, {"fixed": "2"}]
        entries = cases.report(name, away)
        entries["affected"] += cases.report(name, here)["affected"]
        ranges = cases.report(name, away)
        ranges["affected"][0]["ranges"] += cases.report(name, here)["affected"][0]["ranges"]
        for found in (entries, ranges):
            self.assertEqual([len(self.hits(one, found)) for one in ("v1.5", "v2.5")], [1, 0])

    def test_a_range_ends_with_the_last_affected_version(self):
        found = cases.report("someone/scan-action", [{"introduced": "0"}, {"last_affected": "45.0.7"}])
        self.assertEqual([len(self.hits(one, found)) for one in ("v45.0.7", "v45.0.8")], [1, 0])

    def test_a_second_range_counts_too(self):
        events = [{"introduced": "1"}, {"fixed": "2"}, {"introduced": "3"}, {"fixed": "4"}]
        found = cases.report("someone/scan-action", events)
        self.assertEqual([len(self.hits(one, found)) for one in ("v1.5", "v2.5", "v3.5", "v4")], [1, 0, 1, 0])

    def test_an_open_range_covers_every_later_version(self):
        self.assertTrue(self.hits("v9", cases.report("someone/scan-action", [{"introduced": "2.26.11"}])))

    def test_an_open_range_ends_where_github_knows_its_end(self):
        for text, expected in {"< 3.0.0": [1, 0, 0], "<= 3.0.0": [1, 1, 0], "unknown": [1, 1, 1]}.items():
            with self.subTest(text=text):
                found = cases.report(
                    "someone/scan-action", [{"introduced": "2.26.11"}], last_known_affected_version_range=text
                )
                self.assertEqual([len(self.hits(one, found)) for one in ("v2.28", "v3", "v4.38.1")], expected)

    def test_a_range_with_an_end_keeps_it(self):
        events = [{"introduced": "1"}, {"fixed": "4"}]
        found = cases.report("someone/scan-action", events, last_known_affected_version_range="< 2.0.0")
        self.assertEqual([len(self.hits(one, found)) for one in ("v3.0.0", "v4.0.0")], [1, 0])

    def test_a_listed_version_covers_its_line(self):
        found = cases.report("someone/scan-action", versions=["1"])
        self.assertEqual([len(self.hits(one, found)) for one in ("v1", "v1.3.9", "v2", "v11")], [1, 1, 0, 0])

    def test_a_listed_version_that_is_written_in_full_covers_only_itself(self):
        found = cases.report("someone/scan-action", versions=["4.0.0"])
        self.assertEqual([len(self.hits(one, found)) for one in ("v4.0.0", "v4", "v4.9.9")], [1, 1, 0])

    def test_a_short_version_may_be_any_of_its_line(self):
        for event in ("fixed", "last_affected"):
            found = cases.report("someone/scan-action", [{"introduced": "5.0.2"}, {event: "5.0.3"}])
            self.assertEqual(
                [len(self.hits(one, found)) for one in ("v5", "v5.0", "v5.0.1", "v5.1", "v6")], [1, 1, 0, 0, 0]
            )
        found = cases.report("someone/scan-action", [{"introduced": "0"}, {"fixed": "5.0.0"}])
        self.assertFalse(self.hits("v5", found))

    def test_what_cannot_be_compared_counts_as_a_hit(self):
        self.assertTrue(self.hits("v2", cases.report("someone/scan-action", [{"introduced": "2024-rc"}])))
        self.assertTrue(self.hits("v2", cases.report("someone/scan-action", [{"limit": "1"}])))
        self.assertTrue(self.hits("v2", cases.report("someone/scan-action", versions=["main"])))
        self.assertTrue(self.hits("v2", cases.report("someone/scan-action")))
        empty = cases.report("someone/scan-action", [{"introduced": "9"}])
        empty["affected"][0]["ranges"][0]["events"] = []
        self.assertTrue(self.hits("v2", empty))
        commits = [{"introduced": "0"}, {"fixed": cases.FOREIGN.replace("6", "a")}]
        self.assertTrue(self.hits("v2", cases.report("someone/scan-action", commits)))

    def test_the_name_counts_without_its_capitals_and_its_folder(self):
        found = cases.report("someone/scan-action", [{"introduced": "0"}])
        self.assertTrue(self.hits_of("Someone/Scan-Action/upload", "v2", found))

    def test_another_package_and_a_withdrawn_report_do_not_count(self):
        self.assertFalse(self.hits("v2", cases.report("someone/other", [{"introduced": "0"}])))
        elsewhere = cases.report("someone/scan-action", [{"introduced": "0"}])
        elsewhere["affected"][0]["package"]["ecosystem"] = "npm"
        self.assertFalse(self.hits("v2", elsewhere))
        withdrawn = cases.report("someone/scan-action", [{"introduced": "0"}])
        self.assertFalse(self.hits("v2", {**withdrawn, "withdrawn": "2026-01-01T00:00:00Z"}))


if __name__ == "__main__":
    unittest.main()
