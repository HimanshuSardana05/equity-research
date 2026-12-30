"""Stocks that meet the version 3 rules since 2 Dec 2026, for the Best setups view: python3 best.py, then node best_odds.js
Not a record until the picks after 30 Dec 2026: the ones before were worked out that day.
Rules: a combination of two markings, not a breakout; past-year strength in the top 10%; daily range not growing; Rs 5 crore or more traded a day."""
import json, pandas as pd
from concurrent.futures import ProcessPoolExecutor
import live
from prices import load_prices, PRICES
rs0 = pd.read_pickle("/tmp/ev/mkt.pkl")[1]; live.DAYS = int((rs0.index >= "2026-12-02").sum())   # a fixed start, so finished picks stay on the record
if __name__ == "__main__":
    with ProcessPoolExecutor() as ex: R = [x for q in ex.map(live.one, sorted(p.stem for p in PRICES.glob("*.csv")), chunksize=8) for x in q]
    mk, rs, _ = pd.read_pickle("/tmp/ev/mkt.pkl"); raw = json.load(open("/tmp/ev/live_raw.json")); assert raw["last"] == str(rs.index[-1].date())
    uni = {u["symbol"]: u for u in json.load(open("../data/raw/universe.json"))}; days = [str(d.date()) for d in rs.index[-live.DAYS:]]; out = []; due = {}
    import re
    for l in open("../data/raw/events/board_meetings.jsonl"):
        m = json.loads(l); g = re.search(r"Meeting Date: (\d+-\w+-\d+)", m.get("text", ""))
        if g and "esult" in m["text"] and pd.Timestamp(g[1]) > rs.index[-1]: due[m["symbol"]] = str(pd.Timestamp(g[1]).date())
    for x in R:
        v = rs[x["sym"]].get(x["date"]) if x["sym"] in rs else None
        if x["date"] < days[0] or x["combo"] == "break" or v is None or pd.isna(v) or v <= .9: continue
        t = 119; h, l, c = x["h"], x["l"], x["c"]; chg = x["atr"] / (sum(max(h[i], c[i-1]) - min(l[i], c[i-1]) for i in range(t - 73, t - 13)) / 60)
        d = load_prices(x["sym"]); d = d[d.volume > 0][:x["date"]]; tv = float((d.close * d.volume).tail(20).median() / 1e7)
        if chg > 1.15 or tv < 5: continue
        x.update(rs=round(float(v), 3), tv=round(tv, 1), due=due.get(x["sym"]), mk=round(float(mk.mk50[x["date"]]), 4), name=uni.get(x["sym"], {}).get("name", x["sym"]), ind=uni.get(x["sym"], {}).get("industry"), lot=raw["lots"].get(x["sym"])); out.append(x)
    out.sort(key=lambda x: (x["date"], x["rs"]), reverse=True); json.dump({"days": days, "R": out}, open("/tmp/ev/best_raw.json", "w"))
    print(days[0], days[-1], len(out))
    for x in out: print(x["date"], x["sym"], x["combo"], x["side"], x["rs"], x["tv"], x["due"], x["c"][119], x["c"][-1], x["d"][-1])
