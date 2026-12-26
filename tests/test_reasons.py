"""Chart events and possible reasons for unusual candles. Run: python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import reasons  # noqa: E402

DAYS = ["2026-12-21", "2026-12-22", "2026-12-23"]
IDX = {d: i for i, d in enumerate(DAYS)}


def levels(**k):
    zone = {"lo": 100, "hi": 104, "side": 1, "n": 5, "from": "2026-12-01", "to": k.pop("to", "2026-12-22")}
    return {"daily": {"history": {"zones": [zone], "swings": []}}, "ranges": k.get("ranges", [])}


def event(bar, prev, lv=None):
    e = reasons.level_event(lv or levels(), 2, IDX, DAYS, dict(zip("hlc", bar)), prev)
    return e and (e["k"], e["lv"])


def story(t, at, typ="deal"):
    return {"t": t, "src": "Mint", "url": "https://x.in", "at": pd.Timestamp(at), "type": typ, "size": None, "pos": 0,
            "recap": False, "roundup": False}


class Events(unittest.TestCase):
    def test_break_hold_and_rejection(self):
        self.assertEqual(event((106, 99, 105), 98), ("up", "zone"))
        self.assertEqual(event((106, 97, 98), 105), ("down", "zone"))
        self.assertEqual(event((102, 97, 98), 99), ("rejected", "zone"))
        self.assertEqual(event((108, 103, 107), 106), ("held", "zone"))
        self.assertIsNone(event((99, 95, 98), 97))

    def test_a_level_gone_the_day_before_is_not_used(self):
        self.assertIsNone(event((106, 99, 105), 98, levels(to="2026-12-21")))

    def test_channel_edge_moves_with_its_slope_and_wins_over_a_zone(self):
        o = {"kind": "rising", "from": "2026-12-01", "found": DAYS[0], "to": DAYS[2], "why": "break", "slope": 1.0,
             "steps": [[DAYS[0], 98, 100, 88, 90]]}
        self.assertEqual(event((106, 99, 105), 98, levels(ranges=[o])), ("up", "rising"))
        e = reasons.range_event(o, 2, IDX, {"h": 106, "l": 99, "c": 105})
        self.assertEqual((e["lo"], e["hi"]), (100, 102))


class Why(unittest.TestCase):
    prev, day = pd.Timestamp(DAYS[1]), pd.Timestamp(DAYS[2])

    def titles(self, news, direction):
        return [x["t"] for x in reasons.headlines(news, [], self.prev, self.day, direction)]

    def test_only_stories_after_the_previous_close(self):
        news = [story("Firm acquires rival", "2026-12-22 12:00"), story("Firm to merge arm", "2026-12-22 18:00")]
        self.assertEqual(self.titles(news, 1), ["Firm to merge arm"])

    def test_an_order_win_does_not_explain_a_fall(self):
        news = [story("Firm bags big order", "2026-12-23 11:00", "order")]
        self.assertEqual(self.titles(news, 1), ["Firm bags big order"])
        self.assertEqual(self.titles(news, -1), [])

    def test_market_needs_the_same_direction_and_size(self):
        self.assertEqual(reasons.shared_move(-0.02, -0.012, None, "Power")["k"], "market")
        self.assertIsNone(reasons.shared_move(0.02, -0.012, None, "Power"))
        self.assertIsNone(reasons.shared_move(-0.10, -0.012, None, "Power"))
        self.assertEqual(reasons.shared_move(-0.04, -0.012, -0.03, "Power")["k"], "sector")

    def test_stories_about_a_longer_name_are_not_used(self):
        uni = [{"symbol": "ITC", "name": "ITC Ltd."}, {"symbol": "ITCHOTELS", "name": "ITC Hotels Ltd."}]
        o = reasons.longer_names(uni)
        self.assertFalse(reasons.about({"t": "ITC Hotels jumps"}, "ITC", "ITC Ltd.", o["ITC"]))
        self.assertTrue(reasons.about({"t": "ITC and ITC Hotels jump"}, "ITC", "ITC Ltd.", o["ITC"]))
        self.assertNotIn("ITCHOTELS", o)

    def test_look_back_stores_empty_searches_and_retries_failures(self):
        u = {"symbol": "ABC", "name": "ABC Power Ltd."}
        item = {"t": "ABC Power to merge arm with parent", "src": "Mint", "url": "https://x.in", "d": "2026-12-23T04:00"}
        for got, want in ([item], 1), ([], 0), (None, None):
            m, stored = {"d": DAYS[2], "r": 0.05, "why": [{"k": "market", "r": 0.03}], "old": True}, {}
            with mock.patch.object(reasons, "fetch_between", return_value=got):
                reasons.look_back([(u, m, self.prev, None, None, stored)], 10)
            if want is None:
                self.assertEqual((stored, m.get("old")), ({}, True))
            else:
                self.assertEqual(len(stored["ABC"][DAYS[2]]), want)
                self.assertNotIn("old", m)
                self.assertEqual(m["why"][-1]["k"], "market")


if __name__ == "__main__":
    unittest.main()
