"""Stocks whose price is close to an edge of a range or channel, for the Ranges page.

An edge is the top or bottom band. A range that has ended still counts for a year: its edges are carried on at the same
slope, as the chart does when a channel is extended. Close means within one day's usual move (14-day ATR) of the band.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np

from ranges import range_atr

MAX_AGE = 250          # candles since a range ended that its edges are still carried on
NEAR_ATR = 1.0         # price to band
MEET_ATR = 0.5         # band to band, for two edges to count as meeting


def _same_channel(a: dict, b: dict) -> bool:
    """One channel found twice: the same edge of the same kind, over mostly the same candles."""
    shared = min(a["span"][1], b["span"][1]) - max(a["span"][0], b["span"][0])
    return a["kind"] == b["kind"] and a["edge"] == b["edge"] and shared > 0.5 * min(x["span"][1] - x["span"][0] for x in (a, b))


def near_edges(price: dict, ranges: list[dict]) -> dict | None:
    """The edges close to the last price, nearest first, and the two that meet there, if any. None when there are none.

    away is the distance from the close to the band as a share of the close: above 0 when the band is higher, 0 inside."""
    rows = [x for x in zip(price["t"], price.get("h") or [], price.get("l") or [], price["c"]) if None not in x]
    if len(rows) < 30 or rows[-1][0] != price["t"][-1]:
        return None
    high, low, close = (np.array([r[k] for r in rows], float) for k in (1, 2, 3))
    atr, c, last = float(range_atr(high, low, close)[-1]), float(close[-1]), len(rows) - 1
    at, edges = {r[0]: i for i, r in enumerate(rows)}, []
    if not atr > 0:
        return None
    for o in ranges:
        found, start, end = at.get(o["found"]), at.get(o["from"]), at.get(o["to"]) if o["to"] else last
        if found is None or start is None or end is None or last - end > MAX_AGE:
            continue
        move, step = o["slope"] * (last - found), o["steps"][-1]
        for edge, lo, hi in (("top", step[1] + move, step[2] + move), ("bottom", step[3] + move, step[4] + move)):
            gap = lo - c if lo > c else hi - c if hi < c else 0.0
            if lo > 0 and abs(gap) <= NEAR_ATR * atr:
                edges.append({"kind": o["kind"], "from": o["from"], "found": o["found"], "to": o["to"], "edge": edge,
                              "lo": round(lo, 2), "hi": round(hi, 2), "away": round(gap / c, 4), "atr": round(abs(gap) / atr, 2),
                              "span": (start, end)})
    if not edges:
        return None
    edges.sort(key=lambda e: e["atr"])
    pairs = [(a, b) for a, b in combinations(edges, 2) if (a["from"], a["found"], a["kind"]) != (b["from"], b["found"], b["kind"])
             and max(a["lo"], b["lo"]) - min(a["hi"], b["hi"]) <= MEET_ATR * atr and not _same_channel(a, b)]
    meet = min(pairs, key=lambda p: p[0]["atr"] + p[1]["atr"]) if pairs else None
    out = {"close": c, "edges": edges, "meet": [edges.index(e) for e in meet] if meet else None}
    for e in edges:
        del e["span"]
    return out
