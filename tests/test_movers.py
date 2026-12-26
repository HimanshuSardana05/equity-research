"""Movers, the split check, the routine-filing filter and the verdict record. Run: python -m unittest discover tests"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import movers  # noqa: E402
import verdict_log  # noqa: E402
from events import is_routine  # noqa: E402
from prices import unadjusted_split  # noqa: E402


def frame(close, volume=None):
    i = pd.bdate_range("2025-01-01", periods=len(close))
    return pd.DataFrame({"close": np.asarray(close, float), "volume": volume if volume is not None else 1000.0}, index=i)


class Movers(unittest.TestCase):
    def test_windows_count_sessions(self):
        c = np.full(300, 100.0)
        c[-1], c[-2], c[-6], c[-22] = 110, 100, 88, 55
        r = movers.stock_row(frame(c))
        self.assertAlmostEqual(r["d"], 0.10)
        self.assertAlmostEqual(r["w"], 0.25)
        self.assertAlmostEqual(r["m"], 1.0)
        self.assertTrue(r["hi"])

    def test_volume_is_against_the_sessions_before_the_window(self):
        v = np.full(300, 1000.0)
        v[-1] = 5000
        self.assertEqual(movers.stock_row(frame(np.linspace(90, 100, 300), v))["vd"], 5.0)

    def test_short_history_has_no_month_or_year_figures(self):
        r = movers.stock_row(frame(np.linspace(90, 100, 10)))
        self.assertIsNone(r["m"])
        self.assertIsNone(r["mom"])
        self.assertFalse(r["hi"])


class Splits(unittest.TestCase):
    def test_found_days_after_the_event_and_forgotten_later(self):
        c = np.r_[np.full(30, 50000.0), np.full(3, 2500.0)]
        self.assertTrue(unadjusted_split(frame(c)))
        self.assertFalse(unadjusted_split(frame(np.r_[c, np.full(10, 2500.0)])))
        self.assertFalse(unadjusted_split(frame([100, 80, 100, 130])))


class Filings(unittest.TestCase):
    def test_routine(self):
        self.assertTrue(is_routine({"subject": "Trading Window-XBRL"}))
        self.assertFalse(is_routine({"subject": "Acquisition"}))
        self.assertFalse(is_routine({"subject": None}))


class Verdicts(unittest.TestCase):
    def test_once_a_week(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v.csv"
            for day, n in (("2026-01-02", 1), ("2026-01-05", 0), ("2026-01-09", 1)):
                with mock.patch.object(verdict_log, "read_json", return_value=[{"symbol": "A", "price_date": day, "verdict": "Looks cheap"}]):
                    self.assertEqual(verdict_log.record(p), n)
            with p.open() as f:
                self.assertEqual([r["date"] for r in csv.DictReader(f)], ["2026-01-02", "2026-01-09"])



class SingleStockDownload(unittest.TestCase):
    def test_one_stock_is_saved_when_yahoo_groups_by_ticker(self):
        """The re-adjustment after a split often downloads a single stock."""
        import prices
        cols = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
        d = pd.DataFrame([[1.0, 2, 1, 2, 2, 100]] * 3, columns=cols, index=pd.bdate_range("2025-01-01", periods=3))
        grouped = pd.concat({prices.yf_symbol("ABC"): d}, axis=1)
        for data in (grouped, d):
            with mock.patch("yfinance.download", return_value=data), mock.patch.object(prices, "save_prices") as save:
                self.assertEqual(prices.backfill_yf(["ABC"]), ["ABC"])
                self.assertEqual(len(save.call_args[0][1]), 3)

if __name__ == "__main__":
    unittest.main()
