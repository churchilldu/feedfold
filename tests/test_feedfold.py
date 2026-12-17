import tempfile
import unittest
import xml.etree.ElementTree as ET
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from feedfold.atom import finished_days, group_by_day, render_atom
from feedfold.config import load as load_config
from feedfold.source import parse
from feedfold.state import merge, prune, read

ATOM = "{http://www.w3.org/2005/Atom}"
FIXTURES = Path(__file__).parent / "fixtures"
SHANGHAI = ZoneInfo("Asia/Shanghai")


def load(name: str):
    return parse((FIXTURES / name).read_bytes())


class ParseTest(unittest.TestCase):
    def test_atom_entries(self):
        feed = load("atom.xml")
        self.assertEqual(feed.title, "V2EX")
        self.assertEqual(feed.link, "https://www.v2ex.com/")
        self.assertEqual(len(feed.entries), 3)
        first = feed.entries[0]
        self.assertEqual(first.id, "tag:www.v2ex.com,2026-12-17:/t/1")
        self.assertEqual(first.link, "https://www.v2ex.com/t/1#reply3")
        self.assertEqual(first.author, "alice")
        self.assertEqual(first.published, datetime(2026, 12, 16, 16, 30, tzinfo=UTC))
        self.assertIn("first post", first.content)

    def test_rss_entries(self):
        feed = load("rss.xml")
        self.assertEqual(feed.title, "Example")
        self.assertEqual(len(feed.entries), 2)
        first = feed.entries[0]
        self.assertEqual(first.published, datetime(2026, 12, 16, 16, 30, tzinfo=UTC))
        self.assertIn("one body", first.content)
        self.assertIn("two body", feed.entries[1].content)


class GroupTest(unittest.TestCase):
    def test_days_use_local_boundaries(self):
        digests = group_by_day(list(load("atom.xml").entries), tz=SHANGHAI)
        self.assertEqual([digest.day for digest in digests], ["2026-12-17", "2026-12-16"])
        self.assertEqual(len(digests[0].entries), 2)
        self.assertEqual(len(digests[1].entries), 1)

    def test_newest_entry_first(self):
        digests = group_by_day(list(load("atom.xml").entries), tz=SHANGHAI)
        titles = [entry.title for entry in digests[0].entries]
        self.assertEqual(titles, ["[分享发现] gamma", "[分享创造] alpha"])

    def test_bucket_updated(self):
        entries = [entry for entry in load("atom.xml").entries if entry.id.endswith("/t/1")]
        published = group_by_day(entries, tz=SHANGHAI, bucket="published")
        updated = group_by_day(entries, tz=SHANGHAI, bucket="updated")
        self.assertEqual(published[0].day, "2026-12-17")
        self.assertEqual(updated[0].day, "2026-12-17")
        self.assertEqual(
            group_by_day(entries, tz=ZoneInfo("UTC"), bucket="updated")[0].day,
            "2026-12-17",
        )
        self.assertEqual(
            group_by_day(entries, tz=ZoneInfo("UTC"), bucket="published")[0].day,
            "2026-12-16",
        )


class RenderTest(unittest.TestCase):
    def render(self):
        digests = group_by_day(list(load("atom.xml").entries), tz=SHANGHAI)
        payload = render_atom(
            digests,
            name="v2ex.com",
            label="V2EX",
            title="V2EX daily",
            link="https://www.v2ex.com/",
            tz=SHANGHAI,
            now=datetime(2026, 12, 17, 2, 0, tzinfo=UTC),
        )
        return ET.fromstring(payload)

    def test_one_entry_per_day(self):
        feed = self.render()
        entries = feed.findall(f"{ATOM}entry")
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].findtext(f"{ATOM}title"), "2026-12-17 · V2EX")
        self.assertEqual(entries[1].findtext(f"{ATOM}title"), "2026-12-16 · V2EX")

    def test_ids_are_stable_per_day(self):
        feed = self.render()
        ids = [entry.findtext(f"{ATOM}id") for entry in feed.findall(f"{ATOM}entry")]
        self.assertEqual(
            ids, ["urn:feedfold:v2ex.com:2026-12-17", "urn:feedfold:v2ex.com:2026-12-16"]
        )

    def test_day_bounds_are_utc_of_local_midnight(self):
        feed = self.render()
        first = feed.findall(f"{ATOM}entry")[0]
        self.assertEqual(first.findtext(f"{ATOM}published"), "2026-12-16T16:00:00Z")
        self.assertEqual(first.findtext(f"{ATOM}updated"), "2026-12-17T01:30:00Z")

    def test_content_lists_the_day_entries(self):
        content = self.render().findall(f"{ATOM}entry")[0].find(f"{ATOM}content")
        self.assertEqual(content.get("type"), "html")
        self.assertIn('href="https://www.v2ex.com/t/3#reply1"', content.text)
        self.assertIn("gamma", content.text)
        self.assertNotIn("beta", content.text)

    def test_title_node_becomes_a_category(self):
        feed = self.render()
        first, second = feed.findall(f"{ATOM}entry")
        self.assertEqual(
            [node.get("term") for node in first.findall(f"{ATOM}category")],
            ["分享发现", "分享创造"],
        )
        self.assertEqual(
            [node.get("term") for node in second.findall(f"{ATOM}category")],
            ["问与答"],
        )

    def test_content_is_grouped_by_category(self):
        content = self.render().findall(f"{ATOM}entry")[0].find(f"{ATOM}content").text
        self.assertEqual(content.count("<h4>"), 2)
        self.assertEqual(content.count("<ol>"), 2)
        self.assertLess(content.index("分享发现"), content.index("gamma"))
        self.assertLess(content.index("分享创造"), content.index("alpha"))
        self.assertNotIn("[分享发现]", content)

    def test_groups_keep_the_order_the_day_was_written_in(self):
        content = self.render().findall(f"{ATOM}entry")[0].find(f"{ATOM}content").text
        self.assertLess(content.index("分享发现"), content.index("分享创造"))

    def test_promotion_group_is_pinned_last(self):
        entries = list(load("atom.xml").entries)
        entries[2] = replace(entries[2], title="[推广] gamma")
        digests = group_by_day(entries, tz=SHANGHAI)
        feed = ET.fromstring(
            render_atom(
                digests,
                name="v2ex.com",
                label="V2EX",
                title="V2EX daily",
                link="x",
                tz=SHANGHAI,
            )
        )
        first = feed.findall(f"{ATOM}entry")[0]
        self.assertEqual(
            [node.get("term") for node in first.findall(f"{ATOM}category")],
            ["分享创造", "推广"],
        )
        content = first.find(f"{ATOM}content").text
        self.assertLess(content.index("alpha"), content.index("gamma"))

    def test_untagged_entries_share_a_headingless_group(self):
        entries = list(load("atom.xml").entries)
        entries[0] = replace(entries[0], title="no node here")
        digests = group_by_day(entries, tz=SHANGHAI)
        feed = ET.fromstring(
            render_atom(
                digests,
                name="v2ex.com",
                label="V2EX",
                title="V2EX daily",
                link="x",
                tz=SHANGHAI,
            )
        )
        first = feed.findall(f"{ATOM}entry")[0]
        self.assertEqual(
            [node.get("term") for node in first.findall(f"{ATOM}category")],
            ["分享发现"],
        )
        content = first.find(f"{ATOM}content").text
        self.assertTrue(content.endswith("</ol>"))
        self.assertGreater(content.index("no node here"), content.index("<h4>"))


class ConfigTest(unittest.TestCase):
    def load(self, tmp: str, text: str):
        path = Path(tmp) / ".feedfold.toml"
        path.write_text(text)
        return load_config(path)

    def test_every_preset_is_a_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = self.load(tmp, "interval = 60\n")
            self.assertEqual(config.interval, 60)
            self.assertEqual(config.port, 8787)
            self.assertEqual([feed.name for feed in config.feeds], ["v2ex"])
            feed = config.feeds[0]
            self.assertEqual(feed.title, "V2EX daily")
            self.assertEqual(feed.sources, ("https://www.v2ex.com/index.xml",))
            self.assertEqual(feed.bucket, "published")
            self.assertEqual(feed.state, Path(tmp).resolve() / "state/v2ex")


class StateTest(unittest.TestCase):
    def days(self):
        return {
            digest.day: list(digest.entries)
            for digest in group_by_day(list(load("atom.xml").entries), tz=SHANGHAI)
        }

    def test_merge_then_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            merge(directory, self.days())
            stored = read(directory)
            self.assertEqual(sorted(stored), ["2026-12-16", "2026-12-17"])
            self.assertEqual(len(stored["2026-12-17"]), 2)
            self.assertEqual(stored["2026-12-17"][0].title, "[分享发现] gamma")
            self.assertEqual(
                stored["2026-12-17"][0].published,
                datetime(2026, 12, 17, 1, 30, tzinfo=UTC),
            )
            self.assertIn("third post", stored["2026-12-17"][0].content)

    def test_merge_keeps_entries_seen_earlier(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            days = self.days()
            merge(directory, {"2026-12-17": days["2026-12-17"][:1]})
            merge(directory, {"2026-12-17": days["2026-12-17"]})
            self.assertEqual(len(read(directory)["2026-12-17"]), 2)

    def test_prune_drops_old_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            merge(directory, self.days())
            prune(directory, "2026-12-17")
            self.assertEqual(sorted(read(directory)), ["2026-12-17"])


class FinishedDaysTest(unittest.TestCase):
    def test_today_is_not_published_yet(self):
        digests = group_by_day(list(load("atom.xml").entries), tz=SHANGHAI)
        self.assertEqual(
            [digest.day for digest in finished_days(digests, today="2026-12-17")],
            ["2026-12-16"],
        )
        self.assertEqual(finished_days(digests, today="2026-12-16"), [])


if __name__ == "__main__":
    unittest.main()
