"""Every past case of the chart-marking combinations, for the backtest of each level of the trade logic (levels_backtest.py).

  python pipeline/level_cases.py     # rebuild the whole history (about a minute), only needed when pipeline/combos.py changes

A case is one stock reaching a place where two markings meet, with the facts the rules can use and its candles from 3 sessions before
to 20 sessions after, in hundredths of its average daily range. Cases up to CUT are frozen in data/backtest/cases.json.gz. Later ones
are found again in every site build, because recent closes can still be corrected and their 20 sessions are not over yet.
Columns: symbol, date, combination, side of the level, strength rank, daily range against the 60 days before, Rs crore traded a day,
close, average daily range, level low, level high, then open, high, low, close and volume (tenths of its 20-day average).
"""
import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import combos as E
from common import RAW, ROOT, read_json
from best_setups import arrays, rank_table

OLD = ROOT / "data" / "backtest" / "cases.json.gz"
START, CUT = "2016-01-01", "2026-11-30"


def stock(a):
    sym, since, until = a
    ix, o, h, l, c, v = arrays(sym)
    n = len(c)
    first = int(np.searchsorted(ix, pd.Timestamp(since)))
    if n < 400 or first >= n:
        return []
    jump = np.r_[1.0, c[1:] / c[:-1]]
    jump = (jump < .6) | (jump > 1.7)
    tr = np.r_[np.nan, np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1])]
    m20 = pd.Series(v).rolling(20).mean().shift().to_numpy()
    out = []
    for e in E.events(o, h, l, c, v, max(first - 20, 260)):
        t, k = e["t"], e["atr"]
        if t < first or ix[t] > pd.Timestamp(until):
            continue
        if jump[t - 249:t + 21].any():  # a split that is not adjusted, a demerger or a relisting: the prices don't compare
            continue
        q = slice(t - 3, t + 21)
        f = lambda x: np.round((x[q] - c[t]) / k * 100).astype(int).tolist()  # noqa: E731
        g = lambda x: int(round((x - c[t]) / k * 100))  # noqa: E731
        out.append([sym, f"{ix[t]:%Y-%m-%d}", e["combo"], int(e["side"]), None, round(float(k / tr[t - 73:t - 13].mean()), 3), round(float(np.median(c[t - 19:t + 1] * v[t - 19:t + 1]) / 1e7), 1),
                    round(float(c[t]), 2), round(float(k), 4), g(e["lo"]), g(e["hi"]), f(o), f(h), f(l), f(c), np.round(np.nan_to_num(v[q] / m20[q], nan=1) * 10).astype(int).tolist()])
    return out


def find(syms, since, until="2100"):
    rank = rank_table(syms, None if since == START else 420)
    until = min(until, f"{rank.index[-1]:%Y-%m-%d}")
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        rows = [x for q in ex.map(stock, [(s, since, until) for s in syms], chunksize=4) for x in q]
    out = []
    for x in rows:
        r = rank[x[0]].get(x[1]) if x[0] in rank else None
        if r is not None and not pd.isna(r):
            x[4] = round(float(r), 4)
            out.append(x)
    return sorted(out, key=lambda x: (x[1], x[0], x[2])), [f"{d:%Y-%m-%d}" for d in rank.index if f"{d:%Y-%m-%d}" >= since]


if __name__ == "__main__":
    rows, days = find([u["symbol"] for u in read_json(RAW / "universe.json")], START, CUT)
    days = [d for d in days if d <= CUT]
    OLD.parent.mkdir(parents=True, exist_ok=True)
    with open(OLD, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:  # no time stamp: the same cases give the same file
        f.write(json.dumps({"days": days, "rows": rows}, separators=(",", ":")).encode())
    print(len(rows), "cases,", len(days), "sessions,", OLD.stat().st_size // 1024, "KB", file=sys.stderr)
