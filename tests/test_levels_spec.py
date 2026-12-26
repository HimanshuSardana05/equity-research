"""The levels spec's worked examples, plus the life of a range. Run: python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import ranges  # noqa: E402
import timeframes  # noqa: E402
from level_indicator import LevelIndicator  # noqa: E402
from pivot_lines import Replay  # noqa: E402

PIVOTS = [(1, 200), (-1, 150), (1, 190), (-1, 170), (1, 205), (-1, 162), (1, 215)]


def box(cycles=6, lo=100.0, hi=110.0, leg=8):
    """Closes that swing between lo and hi in straight legs."""
    up = np.linspace(lo, hi, leg, endpoint=False)
    return np.concatenate([np.r_[up, (lo + hi) - up] for _ in range(cycles)])


def find(close, wick=0.2, tick=0.05):
    return ranges.find_ranges(close + wick, close - wick, close, tick)


class PivotLines(unittest.TestCase):
    def replay(self, **kw):
        r = Replay(10, **kw)
        for i, (kind, price) in enumerate(PIVOTS):
            r.add(kind, i, price)
        return r.prices

    def test_worked_example(self):
        self.assertEqual(self.replay(), [150, 170, 200, 215])

    def test_moved_out_first_refuses_170(self):
        self.assertNotIn(170, self.replay(moved_out_first=True))


class Ranges(unittest.TestCase):
    def test_worked_example_bands(self):
        self.assertEqual(ranges._pad(110, 111, 1), [110, 111])
        self.assertEqual(ranges._pad(100, 100.5, 1), [99.75, 100.75])

    def test_box_is_a_range_and_a_close_outside_breaks_it(self):
        found = find(np.r_[box(), 100, 97, 95])
        self.assertEqual(found[0]["kind"], "range")
        self.assertEqual((found[0]["end"], found[0]["reason"]), (97, "break"))
        self.assertAlmostEqual(found[0]["upper"][1], 110.225)  # flat turns at 110.2, widened to one tick
        self.assertAlmostEqual(found[0]["lower"][0], 99.775)
        self.assertTrue({e for _, e in found[0]["touches"]} == {"upper", "lower"})

    def test_range_expires_when_price_stays_in_the_middle(self):
        found = find(np.r_[box(), np.linspace(100, 105, 5), np.full(140, 105.0)])
        self.assertEqual(found[0]["reason"], "expiry")

    def test_drifting_box_is_a_channel(self):
        close = box(8, leg=14)
        found = find(close + 0.08 * np.arange(len(close)))
        self.assertIn("rising", [o["kind"] for o in found])
        found = find(close - 0.08 * np.arange(len(close)))
        self.assertIn("falling", [o["kind"] for o in found])

    def test_later_candles_never_change_an_earlier_result(self):
        rng = np.random.default_rng(3)
        close = 500 + np.cumsum(rng.normal(0, 4, 900))
        high, low = close + rng.uniform(0, 5, 900), close - rng.uniform(0, 5, 900)
        full = ranges.find_ranges(high, low, close, 0.05)
        cut = ranges.find_ranges(high[:600], low[:600], close[:600], 0.05)
        self.assertTrue(cut)
        self.assertEqual([(o["kind"], o["start"], o["id"]) for o in cut],
                         [(o["kind"], o["start"], o["id"]) for o in full if o["id"] < 600])


class TimeFrames(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(5)
        days = pd.bdate_range("2026-01-01", periods=14)
        idx = pd.DatetimeIndex([d + pd.Timedelta(minutes=555 + 5 * i) for d in days for i in range(75)])
        close = np.round(300 + np.cumsum(rng.normal(0, 0.4, len(idx))), 1)
        self.d = pd.DataFrame({"open": close, "high": close + 0.3, "low": close - 0.3, "close": close}, index=idx)

    def test_candles_are_counted_from_the_open(self):
        for minutes, per_day, last in ((15, 25, "15:15"), (60, 7, "15:15")):
            r = timeframes.resample(self.d, minutes)
            self.assertEqual(len(r), 14 * per_day)
            self.assertEqual((r.index[0].strftime("%H:%M"), r.index[per_day - 1].strftime("%H:%M")), ("09:15", last))
            self.assertEqual(r["high"].iloc[0], self.d["high"].iloc[:minutes // 5].max())
            self.assertEqual(r["close"].iloc[per_day - 1], self.d["close"].iloc[74])

    def test_swings_match_the_indicator_at_every_candle(self):
        for d in (self.d, timeframes.resample(self.d, 15), timeframes.resample(self.d, 60)):
            day = d.index.strftime("%Y-%m-%d")
            c = pd.DataFrame({"time": range(len(d)), "session": day, **{k: d[k].to_numpy() for k in ("high", "low", "close")}})
            fast = timeframes.swings_by_candle(*(d[k].to_numpy() for k in ("high", "low", "close")), day.to_numpy())
            for t in range(2, len(d), 7):
                want = LevelIndicator().swingLevels(c.iloc[:t + 1])
                want = [[r.price, 1 if r.side == "high" else -1, r.confirmed, r.broken, r.pivotTime, r.holdBars] for r in want.itertuples()]
                self.assertEqual(sorted(want), sorted(fast[t]))


if __name__ == "__main__":
    unittest.main()
