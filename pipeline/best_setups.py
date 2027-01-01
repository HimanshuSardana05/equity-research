"""Best setups: stocks that meet the current trade logic, with order prices. Runs with every site build.

The logic comes from Himanshu's calls on the Long or short charts page and lives in config/best_setups.json. That page
(research_combos/page/rules.json) has a copy, so both change together. When the version number there goes up, the last ten
sessions are looked at again with the new rules, and a pick still waiting under old rules that no longer qualifies is retired.

Every pick is kept in data/raw/best_picks.json with the prices it was shown at, so the list builds an honest record. `live` is
false for picks worked out after the event. What happened since is worked out in the browser by assets/plan.js.
"""
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import combos as E
from common import RAW, ROOT, SITE_DATA, read_json, write_json
from prices import load_prices

RULES = ROOT / "config" / "best_setups.json"
LOG = RAW / "best_picks.json"
tick = lambda v: round(np.floor(float(v) * 20 + .5) / 20, 2)  # noqa: E731, to 5 paise


def arrays(sym):
    d = load_prices(sym).dropna(subset=["open", "high", "low", "close"])
    d = d[d.volume > 0]
    o, h, l, c, v = (d[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
    return d.index, o, np.maximum.reduce([o, h, c]), np.minimum.reduce([o, l, c]), c, v


def rank_table(syms, last=420):
    """Each stock's return from 12 months to 1 month ago, ranked against the others (0 to 1), by day. last=None: all history."""
    get = lambda s: (lambda d: d["close"][d.volume > 0].tail(last or len(d)) if len(d) else None)(load_prices(s))  # noqa: E731
    p = pd.DataFrame({s: d for s in syms if (d := get(s)) is not None}).sort_index()
    p = p[p.notna().sum(axis=1) > min(100, len(syms) / 2)]
    return (p.shift(21) / p.shift(252) - 1).rank(axis=1, pct=True)


def stock(a):
    """Every setup of one stock on or after `since` that passes the rules which need only its own candles."""
    sym, since, r = a
    ix, o, h, l, c, v = arrays(sym)
    n = len(c)
    if n < 400:
        return []
    move = c[-249:] / c[-250:-1]
    if ((move < .6) | (move > 1.7)).any():  # a split that is not adjusted yet
        return []
    first, out = int(np.searchsorted(ix, pd.Timestamp(since))), []
    if first >= n:
        return []
    for e in E.events(o, h, l, c, v, min(n - 40, first - 20)):
        t = e["t"]
        if t < first or e["combo"] in r["skip_combos"]:
            continue
        k, tr = e["atr"], np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1])  # tr[i] belongs to candle i + 1
        grown, crore = k / tr[t - 74:t - 14].mean(), float(np.median(c[t - 19:t + 1] * v[t - 19:t + 1]) / 1e7)
        if grown > r["range_max"] or crore < r["turnover_min_cr"]:
            continue
        s, k2 = r["side"], round(float(k), 2)
        e1, e2 = tick(c[t]), tick(c[t] - s * r["second_entry"] * k2)
        out.append({"date": f"{ix[t]:%Y-%m-%d}", "sym": sym, "combo": e["combo"], "second": e["second"], "at": int(e["side"]), "close": round(c[t], 2),
                    "e": [e1, e2], "sl": tick(c[t] - s * (r["second_entry"] / 2 + r["stop"]) * k2), "atr": k2, "lv": [round(e["lo"], 2), round(e["hi"], 2)],
                    "range": round(float(grown), 3), "crore": round(crore, 1)})
    return out


def find(syms, since, rules=None, rank=None):
    """All picks since a day, newest first."""
    r = rules or read_json(RULES)
    rank = rank_table(syms) if rank is None else rank
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        found = [x for q in ex.map(stock, [(s, since, r) for s in syms], chunksize=8) for x in q]
    out = []
    for x in found:
        v = rank[x["sym"]].get(x["date"]) if x["sym"] in rank else None
        if v is not None and v > r["rank_min"]:
            out.append({**x, "rank": round(float(v), 3)})
    return sorted(out, key=lambda x: (x["date"], x["rank"]), reverse=True)


def update_log(log, r, days, search):
    """Add new picks to the saved log. days: sessions, oldest first. search(since) returns the picks of the current rules."""
    today, picks, key = days[-1], log.get("picks", []), lambda x: (x["sym"], x["date"], x["combo"], x["at"])
    changed = log.get("version") != r["version"]
    if not picks:
        since = r["first_day"]
    elif changed:
        since = days[-r["order_days"]]
    else:  # sessions after the last run, and the last one again in case its closes were provisional
        since = log["as_of"]
    new, have = search(since), {key(x) for x in picks}
    if not changed:
        ok = {key(x) for x in new}
        picks = [x for x in picks if x["date"] != today or x["found"] != today or key(x) in ok]
        fresh = {key(x): x for x in new if x["date"] == today}
        picks = [{**x, **fresh[key(x)]} if x["date"] == today and x["found"] == today and key(x) in fresh else x for x in picks]
    else:
        ok = {key(x) for x in new}
        for x in picks:
            if x["date"] >= since and x["version"] != r["version"] and key(x) not in ok:
                x["retired"] = r["version"]
    for x in new:
        if key(x) not in have:
            late = days.index(today) - days.index(x["date"]) if x["date"] in days else 99
            picks.append({**x, "version": r["version"], "found": today, "live": late <= 1 and x["date"] > r["made_live"]})
    return {"version": r["version"], "as_of": today, "picks": sorted(picks, key=lambda x: (x["date"], x["rank"]), reverse=True)}


def results_due(after):
    out = {}
    path = RAW / "events" / "board_meetings.jsonl"
    for line in open(path) if path.exists() else []:
        m = json.loads(line)
        g = re.search(r"Meeting Date: (\d+-\w+-\d+)", m.get("text", ""))
        if g and "esult" in m["text"] and pd.Timestamp(g[1]) > pd.Timestamp(after):
            out[m["symbol"]] = f"{pd.Timestamp(g[1]):%Y-%m-%d}"
    return out


def build(uni):
    r, syms = read_json(RULES), [u["symbol"] for u in uni]
    rank = rank_table(syms)
    days = [f"{d:%Y-%m-%d}" for d in rank.index]
    log = update_log(read_json(LOG) or {}, r, days, lambda since: find(syms, since, r, rank))
    write_json(LOG, log, compact=False)
    names, due, rows = {u["symbol"]: u for u in uni}, results_due(days[-1]), []
    for x in log["picks"]:
        ix, o, h, l, c, v = arrays(x["sym"])
        if not len(ix) or pd.Timestamp(x["date"]) not in ix:
            continue
        t = ix.get_loc(pd.Timestamp(x["date"]))
        f = c[t] / x["close"]
        f = f if abs(f - 1) > .2 else 1  # a split or bonus since the pick: move its prices with the chart
        s, two = slice(t - 1, t + r["hold_days"] + 1), lambda a: [round(float(q), 2) for q in a]
        rows.append({**x, "e": two(np.array(x["e"]) * f), "sl": round(x["sl"] * f, 2), "lv": two(np.array(x["lv"]) * f), "name": names.get(x["sym"], {}).get("name", x["sym"]), "due": due.get(x["sym"]),
                     "last": round(float(c[-1]), 2), "d": [f"{q:%Y-%m-%d}" for q in ix[s]], "o": two(o[s]), "h": two(h[s]), "l": two(l[s]), "c": two(c[s])})
    write_json(SITE_DATA / "best.json", {"as_of": days[-1], "rules": r, "picks": rows})
    return len(rows)


if __name__ == "__main__":
    print("best setups:", build(read_json(RAW / "universe.json")), file=sys.stderr)
