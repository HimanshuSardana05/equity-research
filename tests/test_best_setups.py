"""The Best setups log and its shared files. Run: python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import best_setups as B  # noqa: E402

DAYS = [f"2026-12-{d:02d}" for d in range(1, 31)]
RULES = {"version": 3, "made_live": "2026-12-20", "first_day": "2026-12-05", "order_days": 10}


def pick(sym, date, close=100.0):
    return {"sym": sym, "date": date, "combo": "flip", "at": -1, "rank": .95, "close": close}


def run(log, found, until, **rules):
    asked = []

    def search(since):
        asked.append(since)
        return [dict(x) for x in found if x["date"] >= since]
    days = DAYS[:DAYS.index(until) + 1]
    return B.update_log(log, {**RULES, **rules}, days, search), asked[0]


class Log(unittest.TestCase):
    def start(self):
        return run({}, [pick("A", "2026-12-10"), pick("B", "2026-12-22")], "2026-12-22")

    def test_first_run_and_live_flag(self):
        log, since = self.start()
        self.assertEqual(since, "2026-12-05")
        self.assertEqual([(x["sym"], x["live"]) for x in log["picks"]], [("B", True), ("A", False)])

    def test_same_day_correction(self):
        log, _ = self.start()
        log, _ = run(log, [pick("B", "2026-12-22", 101.0)], "2026-12-22")
        self.assertEqual([x["close"] for x in log["picks"]], [101.0, 100.0])
        log, _ = run(log, [], "2026-12-22")
        self.assertEqual([x["sym"] for x in log["picks"]], ["A"])

    def test_later_runs_only_add(self):
        log, _ = self.start()
        log, since = run(log, [pick("C", "2026-12-23")], "2026-12-23")
        self.assertEqual(since, "2026-12-22")
        self.assertEqual([x["sym"] for x in log["picks"]], ["C", "B", "A"])
        self.assertTrue(log["picks"][0]["live"])

    def test_new_version_rechecks_and_retires(self):
        log, _ = self.start()
        log, since = run(log, [pick("D", "2026-12-18")], "2026-12-24", version=4, made_live="2026-12-24")
        self.assertEqual(since, "2026-12-15")
        got = {x["sym"]: x for x in log["picks"]}
        self.assertEqual((got["B"]["retired"], got["B"]["version"]), (4, 3))
        self.assertNotIn("retired", got["A"])
        self.assertEqual((got["D"]["version"], got["D"]["live"]), (4, False))


class SharedFiles(unittest.TestCase):
    def test_both_pages_use_the_same_trade_engine_and_rules(self):
        page = ROOT / "research_combos" / "page"
        self.assertEqual((ROOT / "app/assets/plan.js").read_text(), (page / "plan.js").read_text())
        self.assertEqual((ROOT / "config/best_setups.json").read_text(), (page / "rules.json").read_text())


if __name__ == "__main__":
    unittest.main()
