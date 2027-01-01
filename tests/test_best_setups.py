"""The Best setups log and its shared files. Run: python -m unittest discover tests"""
import json
import subprocess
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

    def test_last_level_is_best_setups(self):
        """A new version of the trade logic needs a new level in the backtest."""
        cfg, best = (json.loads((ROOT / "config" / f).read_text()) for f in ("trade_levels.json", "best_setups.json"))
        r = {}
        for lv in cfg["levels"]:
            r.update(lv.get("rules", {}))
            for step in lv.get("steps", []):
                r.update(step[1])
        self.assertEqual((cfg["levels"][-1]["n"], cfg["levels"][-1]["date"], cfg["costs"]), (best["version"], best["made_live"], best["costs"]))
        self.assertEqual({"atr": 1.5, "wide": 2.5}[r["stop"]], best["stop"])
        self.assertEqual((r["long_over"], r["short_under"], r["first_entry"]), (best["rank_min"], None, 0))
        for k in ("skip_combos", "range_max", "turnover_min_cr", "second_entry", "t1", "t2", "order_days", "hold_days"):
            self.assertEqual(r[k], best[k], k)


class LevelTrades(unittest.TestCase):
    def test_hand_worked_trades(self):
        """Price 1000, daily range 20: entries 1000 and 990, stop 945, target 1095. Charges 0.25%, slip 0.15%."""
        js = """
        const {level,trade}=require("./pipeline/levels_backtest.js"),cfg=require("./config/trade_levels.json"),A=require("assert"),r=level(cfg,cfg.levels.length-1);
        const case_=(path,x={})=>({combo:"flip",rank:.95,grown:1,crore:50,close:1000,atr:20,lo:-50,hi:0,b:{o:path.map(p=>p[0]),h:path.map(p=>p[1]),l:path.map(p=>p[2]),c:path.map(p=>p[3]),v:path.map(()=>1)},...x});
        const flat=[0,20,-20,0],go=(p,x)=>trade(case_([flat,flat,flat,flat,...p],x),r,cfg.costs,100000);
        const near=(a,b)=>A.ok(Math.abs(a-b)<1,a+" "+b);
        let t=go([[0,10,-80,-60],[-60,600,-60,550]]);A.equal(t.st,"target");near(t.pnl,(1095*2-1990-.0025*1990)/1990*1e5);
        t=go([[0,10,-80,-60],[-60,-50,-400,-390]]);A.equal(t.st,"stop");near(t.pnl,(945*(1-.0015)*2-1990-.0025*1990)/1990*1e5);
        t=go([[0,10,-80,-60]]);A.equal(t.st,"open");A.equal(go([]).st,"new");
        for(const x of[{rank:.9},{grown:1.2},{crore:4},{combo:"break"}])A.equal(go([flat],x),null);
        """
        r = subprocess.run(["node", "-e", js], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
