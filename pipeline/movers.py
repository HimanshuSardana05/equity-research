"""Main movers of the day, week and month, with the headline that best explains each move.

Windows are trading sessions: day = 1, week = 5, month = 21. Returns use split-adjusted closes. A stock whose latest
candle is missing, or whose history still holds an unadjusted split, is left out and named in ``skipped``.
Headlines come from the stored news files (pipeline/news.py) and are ranked as on the Surprises tab.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

import numpy as np
import pandas as pd

from common import SITE_DATA, now_iso, read_json, write_json
from news import short_name
from prices import load_prices, unadjusted_split
from surprises import CLOSE, DOWN, UP, clean_news, distinct, pick_story

WINDOWS = {"d": 1, "w": 5, "m": 21}
SIZES = (100, 250, 500)   # the size filters on the page; each needs headlines for its own top movers
TOP = 15                  # movers per list that get a headline
SPARK = 22                # closes in the small line on each row
YEAR = 252


def ret(c: np.ndarray, n: int) -> float | None:
    return float(c[-1] / c[-1 - n] - 1) if len(c) > n and c[-1 - n] > 0 else None


def stock_row(p: pd.DataFrame) -> dict:
    """Returns, volume, 52-week position and trend of one stock at its last candle."""
    c, v = p["close"].to_numpy(float), p["volume"].to_numpy(float)
    out = {k: ret(c, n) for k, n in WINDOWS.items()}
    for k, n in WINDOWS.items():  # volume in the window against the 60 sessions before it
        base = v[-n - 60:-n]
        base = np.median(base[base > 0]) if (base > 0).sum() >= 20 else None
        out["v" + k] = round(float(v[-n:].mean() / base), 2) if base else None
    year = p.tail(YEAR)
    full = len(year) >= YEAR - 10
    out["hi"] = bool(full and c[-1] >= year["close"].max())
    out["lo"] = bool(full and c[-1] <= year["close"].min())
    out["a200"] = bool(c[-1] > c[-200:].mean()) if len(c) >= 200 else None
    # 12-month strength that skips the latest month, which tends to reverse
    out["mom"] = float(c[-22] / c[-YEAR] - 1) if len(c) >= YEAR and c[-YEAR] > 0 else None
    out["c"] = float(c[-1])
    out["sp"] = [round(float(x / c[-SPARK:][0] * 100), 1) for x in c[-SPARK:]]
    return out


def breadth(rows: list[dict], k: str) -> dict:
    r = [x[k] for x in rows if x[k] is not None]
    return {"up": sum(x > 0 for x in r), "down": sum(x < 0 for x in r), "median": float(np.median(r)) if r else None}


def movers_needing_news(rows: list[dict], k: str) -> dict[str, int]:
    """Symbols on any of the page's lists for this window, with the direction of the move."""
    out = {}
    for size in SIZES:
        pool = [x for x in rows if x[k] is not None and x["rank"] <= size]
        up = sorted((x for x in pool if x[k] > 0), key=lambda x: -x[k])[:TOP]
        down = sorted((x for x in pool if x[k] < 0), key=lambda x: x[k])[:TOP]
        busy = sorted((x for x in pool if x["v" + k]), key=lambda x: -x["v" + k])[:TOP]
        for x in up + down + busy:
            out[x["s"]] = 1 if x[k] > 0 else -1
    return out


def contradicts(headline: str, direction: int) -> bool:
    """A headline about a fall does not explain a rise, and the other way round."""
    up, down = bool(UP.search(headline)), bool(DOWN.search(headline))
    return up != down and up != (direction > 0)


def build(universe: list[dict]) -> dict:
    summary = {r["symbol"]: r for r in read_json(SITE_DATA / "summary.json", []) or []}
    frames = {u["symbol"]: load_prices(u["symbol"]).dropna(subset=["close"]) for u in universe}
    last = Counter(p.index[-1] for p in frames.values() if len(p))
    if not last:
        return {"rows": 0}
    day = max(d for d, n in last.items() if n >= 0.5 * sum(last.values()) or n == max(last.values()))
    rank = {s: i + 1 for i, s in enumerate(sorted(frames, key=lambda s: -((summary.get(s) or {}).get("mcap") or 0)))}

    rows, skipped, names = [], [], {}
    for u in universe:
        s = u["symbol"]
        p = frames[s]
        if len(p) < 2:  # no price file, or listed today
            skipped.append(s)
            continue
        p = p[p.index <= day]
        if p.index[-1] != day or unadjusted_split(p, bars=max(WINDOWS.values()) + 1):
            skipped.append(s)
            continue
        names[s] = u["name"]
        rows.append({"s": s, "n": short_name(u["name"]), "i": u["industry"], "rank": rank[s], **stock_row(p)})

    calendar = sorted(Counter(d for p in frames.values() for d in p.index[-30:]).items())
    sessions = [d for d, n in calendar if n >= 0.5 * len(frames) and d <= day]
    news = {}
    starts = {}
    for k, n in WINDOWS.items():
        if len(sessions) <= n:
            continue
        prev = sessions[-1 - n]
        starts[k] = sessions[-n].strftime("%Y-%m-%d")
        for s, direction in movers_needing_news(rows, k).items():
            items, _ = clean_news(s, names[s], (summary.get(s) or {}).get("mcap"))
            inside = [h for h in items if h["at"] >= prev + CLOSE and h["at"] < day + timedelta(days=1)
                      and not contradicts(h["t"], direction)]
            typ, ranked = pick_story(inside, direction)
            top = distinct(ranked, 1)
            if top:
                h = top[0]
                news.setdefault(s, {})[k] = {"t": h["t"], "src": h["src"], "url": h["url"], "at": h["at"].strftime("%Y-%m-%d"), "k": typ}

    by_sector = defaultdict(list)
    for x in rows:
        by_sector[x["i"]].append(x)
    sectors = [{"i": i, "n": len(xs), **{k: breadth(xs, k)["median"] for k in WINDOWS}} for i, xs in by_sector.items() if len(xs) >= 3]
    write_json(SITE_DATA / "movers.json", {
        "as_of": day.strftime("%Y-%m-%d"), "updated": now_iso(), "from": starts,
        "breadth": {k: breadth(rows, k) for k in WINDOWS},
        "above200": [sum(x["a200"] is True for x in rows), sum(x["a200"] is not None for x in rows)],
        "highs": sum(x["hi"] for x in rows), "lows": sum(x["lo"] for x in rows),
        "sectors": sectors, "rows": rows, "news": news, "skipped": skipped})
    return {"rows": len(rows), "with_news": len(news), "skipped": skipped}
