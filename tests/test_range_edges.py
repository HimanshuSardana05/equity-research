"""Which range and channel edges count as close to the price. Run: python -m unittest discover tests"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from range_edges import near_edges  # noqa: E402

DAYS = [(date(2024, 1, 1) + timedelta(days=i)).isoformat() for i in range(400)]
PRICE = {"t": DAYS, "h": [101.0] * 400, "l": [99.0] * 400, "c": [100.0] * 400}   # ATR 2


def box(kind, start, found, end, slope, top, bottom):
    return {"kind": kind, "from": DAYS[start], "found": DAYS[found], "to": None if end is None else DAYS[end], "slope": slope,
            "steps": [[DAYS[found], *top, *bottom]], "touches": [], "why": None if end is None else "break"}


class NearEdges(unittest.TestCase):
    def test_live_edge_and_its_distance(self):
        r = near_edges(PRICE, [box("range", 300, 330, None, 0, (101, 102), (90, 91))])
        self.assertEqual([(e["edge"], e["away"], e["atr"]) for e in r["edges"]], [("top", 0.01, 0.5)])
        self.assertIsNone(r["meet"])

    def test_ended_channel_is_carried_on_at_its_slope(self):
        o = box("rising", 200, 249, 260, 0.1, (110, 111), (84, 84.5))    # the bottom has risen 15 by the last candle
        e = near_edges(PRICE, [o])["edges"]
        self.assertEqual([(x["edge"], x["lo"], x["hi"], x["away"]) for x in e], [("bottom", 99.0, 99.5, -0.005)])

    def test_too_old_or_too_far_is_left_out(self):
        self.assertIsNone(near_edges(PRICE, [box("range", 50, 80, 140, 0, (101, 102), (90, 91))]))
        self.assertIsNone(near_edges(PRICE, [box("range", 300, 330, None, 0, (103, 104), (90, 91))]))

    def test_two_edges_meet(self):
        old = box("rising", 200, 249, 260, 0.1, (110, 111), (86, 86.5))   # bottom at 101 to 101.5
        new = box("falling", 300, 330, None, 0, (100.5, 101.2), (90, 91))
        r = near_edges(PRICE, [old, new])
        self.assertEqual({(r["edges"][i]["kind"], r["edges"][i]["edge"]) for i in r["meet"]}, {("rising", "bottom"), ("falling", "top")})

    def test_one_channel_found_twice_is_not_a_meeting(self):
        a, b = box("falling", 300, 330, None, 0, (100.5, 101.2), (90, 91)), box("falling", 305, 332, None, 0, (100.6, 101.3), (90, 91))
        self.assertIsNone(near_edges(PRICE, [a, b])["meet"])


if __name__ == "__main__":
    unittest.main()
