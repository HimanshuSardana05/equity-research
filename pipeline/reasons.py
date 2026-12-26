"""What each unusual candle did at a level, and the possible reasons for it.

For every stock, the last year's unusual candles (a large move for that stock, on high volume or very large, or a
results day) and its latest candles get:
  * the chart event: broke, held or was turned back at a zone, swing level, range or channel. Levels are the ones in
    force the day before, so nothing uses the candle's own future.
  * possible reasons: results with the EPS surprise, headlines and NSE filings that came out after the previous close,
    and the market or sector when the typical stock moved the same way.
Headlines are matched by rules, so they are possible reasons and the page says so. A candle with nothing found says so
too. Matched headlines are kept in data/raw/events/reasons.json, because the news files hold only the latest stories.
For candles older than those files, each daily run searches Google News by date until its time is up, newest first.

Writes data/reasons/{SYM}.json for the Company chart and data/charts.json for the Charts page.
"""
from __future__ import annotations

import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import numpy as np
import pandas as pd
import requests

from common import EVENTS, SITE_DATA, now_iso, read_json, write_json
from events import is_routine, load_events
from movers import contradicts
from news import fetch_between, short_name
from prices import SPLIT_FALL, SPLIT_RISE, unadjusted_split
from surprises import CLOSE, WEIGHT, _filing, _link, clean_news, distinct, explains, filing_type, pick_story, session_frame

STORE = EVENTS / "reasons.json"
BARS = 250            # candles looked at for each stock
MAX_MARKS = 24        # most unusual candles kept for each stock
MIN_Z, MIN_VOLX = 2.0, 1.5
BIG_Z = 3.0           # large enough to be unusual on any volume
RESULT_Z = 1.0        # a results-day candle is worth a mark from a smaller move
SHARED = 0.4          # the market or sector explains a move when the typical stock made this much of it
SHARED_MIN = 0.006
FEED_SESSIONS = 5     # sessions on the Charts page
LINKS = 3             # headlines and filings shown for one candle
CALM_Z = 0.8          # below this a move is an ordinary day, and a headline would explain nothing
RECENT_SPLIT = 22     # candles checked for a split the price history is not adjusted for yet

# stories and filings that describe the move, or a date to come, instead of a cause
EMPTY = re.compile(r"\bno (fresh|clear|specific|major|new)\b.*\b(news|trigger|reason)|scheduled (for|on)\b|review scheduled|"
                   r"(increase|spurt|movement) in (the )?(volume|price)|\b(\d+[- ]?(d|dma|ema|sma)|ema|dma)\b", re.I)
GOOD_NEWS = {"order", "approval"}  # does not explain a fall unless the headline says so


def _key(t) -> str:
    return pd.Timestamp(t).strftime("%Y-%m-%d")


def levels_on(levels: dict, day: str) -> tuple[list, list]:
    """Daily zones and swing levels in force at the close of ``day``."""
    h = (levels.get("daily") or {}).get("history") or {}
    on = lambda x: x["from"] <= day <= x["to"]
    return [z for z in h.get("zones", []) if on(z)], [w for w in h.get("swings", []) if on(w) and not w.get("b")]


def range_event(o: dict, i: int, idx: dict, bar: dict) -> dict | None:
    """What candle ``i`` did at the edges of one range or channel."""
    found = idx.get(o["found"])
    if found is None or i <= found:
        return None
    steps = [s for s in o["steps"] if idx.get(s[0], i + 1) <= i]
    if not steps:
        return None
    move = o["slope"] * (i - found)
    t0, t1, b0, b1 = (round(x + move, 2) for x in steps[-1][1:])
    end = idx.get(o["to"]) if o["to"] else None
    if end == i and o["why"] == "break":
        up = bar["c"] > t1
        return {"k": "up" if up else "down", "lv": o["kind"], "lo": t0 if up else b0, "hi": t1 if up else b1}
    if end is not None and i >= end:
        return None
    if bar["h"] >= t0 and bar["c"] < t0:
        return {"k": "rejected", "lv": o["kind"], "lo": t0, "hi": t1}
    if bar["l"] <= b1 and bar["c"] > b1:
        return {"k": "held", "lv": o["kind"], "lo": b0, "hi": b1}
    return None


def level_event(levels: dict, i: int, idx: dict, days: list[str], bar: dict, prev_close: float) -> dict | None:
    """The most important thing candle ``i`` did at a level: a break first, then a level that held."""
    zones, swings = levels_on(levels, days[i - 1])
    bands = [("zone", z["lo"], z["hi"]) for z in zones] + [("swing", w["p"], w["p"]) for w in swings]
    out = [e for e in (range_event(o, i, idx, bar) for o in levels.get("ranges") or []) if e]
    for lv, lo, hi in bands:
        if prev_close <= hi < bar["c"]:
            k = "up"
        elif prev_close >= lo > bar["c"]:
            k = "down"
        elif prev_close < lo <= bar["h"] and bar["c"] < lo:
            k = "rejected"
        elif prev_close > hi >= bar["l"] and bar["c"] > hi:
            k = "held"
        else:
            continue
        out.append({"k": k, "lv": lv, "lo": lo, "hi": hi})
    if not out:
        return None
    # a range or channel is the largest structure; then zones; then single swing levels. Of several, the furthest one reached
    rank = {"zone": 1, "swing": 0}
    reach = lambda e: e["hi"] if e["k"] in ("up", "rejected") else -e["lo"]
    return max(out, key=lambda e: (e["k"] in ("up", "down"), rank.get(e["lv"], 2), reach(e)))


def result_days(company: dict, days: list[str]) -> dict[str, dict]:
    """Session that first traded on each results release -> the release. Yahoo gives the date, not the hour, so the
    release counts for its own session; reaction_day moves it to the next one when that is the one that reacted."""
    out = {}
    for s in ((company.get("estimates") or {}).get("surprises") or []):
        j = next((d for d in days if d >= s["date"]), None)
        if j and s.get("reported") is not None:
            out[j] = s
    return out


def reaction_day(day: str, days: list[str], z: dict) -> str:
    """Results often come after the close: use the next session when it moved more."""
    i = days.index(day)
    nxt = days[i + 1] if i + 1 < len(days) else None
    return nxt if nxt and abs(z.get(nxt, 0)) > abs(z.get(day, 0)) else day


def longer_names(universe: list[dict]) -> dict[str, re.Pattern]:
    """Symbol -> companies whose name starts with this one's ("ITC Hotels" for ITC), so their stories are not used."""
    names = {u["symbol"]: short_name(u["name"]) for u in universe}
    out = {}
    for s, n in names.items():
        more = [m for m in names.values() if m.lower().startswith(n.lower() + " ")]
        if more:
            out[s] = re.compile("|".join(re.escape(m) for m in more), re.I)
    return out


def about(h: dict, sym: str, name: str, others: re.Pattern | None) -> bool:
    """Is the story still about this company once longer company names are taken out?"""
    if not others:
        return True
    left = others.sub(" ", h["t"])
    return bool(re.search(r"(?<![a-z0-9])(" + re.escape(short_name(name)) + "|" + re.escape(sym) + r")(?![a-z0-9])", left, re.I))


def headlines(news, filings, prev, day, direction) -> list[dict]:
    """Stories and filings between the previous close and the end of the day that could be behind the move."""
    lo, hi, opens = prev + CLOSE, day + timedelta(days=1), day + timedelta(hours=9)
    inside = [h for h in news if lo <= h["at"] < hi and not (h["recap"] and h["at"] < opens)
              and not contradicts(h["t"], direction) and not EMPTY.search(h["t"])
              and (direction > 0 or h["type"] not in GOOD_NEWS or explains(h))]
    _, ranked = pick_story(inside, direction, day)
    good = [h for h in ranked if h["type"] != "other" or explains(h)]
    out = [{"k": "news", "ty": h["type"], **_link(h)} for h in distinct(good, LINKS)]
    a, b = lo.strftime("%Y-%m-%dT%H:%M"), hi.strftime("%Y-%m-%dT%H:%M")
    fl = [(filing_type(e), e) for e in filings if a <= e["date"] < b and not is_routine(e) and not EMPTY.search(e["subject"] + " " + e["text"])]
    fl = sorted(((k, e) for k, e in fl if k and (direction > 0 or k not in GOOD_NEWS)), key=lambda x: -WEIGHT[x[0]])
    texts = set()
    for k, e in fl:
        f = _filing(e)
        if f["t"] not in texts and len(texts) < (1 if good else 2):
            texts.add(f["t"])
            out.append({"k": "filing", "ty": k, **f})
    return out[:LINKS]


def shared_move(r: float, market: float, sector: float | None, industry: str) -> dict | None:
    """The sector or the whole market made much of the same move."""
    same = lambda x: x is not None and np.isfinite(x) and x * r > 0 and abs(x) >= max(SHARED_MIN, SHARED * abs(r))
    if same(sector) and abs(sector) > abs(market) + 0.004:
        return {"k": "sector", "i": industry, "r": round(float(sector), 4)}
    if same(market):
        return {"k": "market", "r": round(float(market), 4)}
    return None


def stock_marks(u, p, company, news, first, filings, market, sector, stored) -> list[dict]:
    """Unusual candles and the latest ones, oldest first. ``p`` is a surprises.session_frame."""
    levels, days = company.get("levels") or {}, company["price"]["t"]
    idx = {d: i for i, d in enumerate(days)}
    p = p[p.index >= p.index[-min(len(p), BARS)]]
    z = {_key(d): float((r - market.get(d, 0.0)) / s) for d, r, s in zip(p.index, p["r"], p["sd"]) if np.isfinite(r) and np.isfinite(s)}
    pdays = [_key(d) for d in p.index]
    results = {reaction_day(d, pdays, z): s for d, s in result_days(company, pdays).items()}
    latest = set(pdays[-FEED_SESSIONS:])
    covered = pd.Timestamp(first) if first else None
    out = []
    for n in range(1, len(p)):
        day, prev, row = p.index[n], p.index[n - 1], p.iloc[n]
        d = pdays[n]
        if d not in z or d not in idx or idx[d] == 0:
            continue
        if not SPLIT_FALL <= 1 + row["r"] <= SPLIT_RISE:  # a split or demerger, not a move
            continue
        volx = float(row["volx"]) if np.isfinite(row["volx"]) else 1.0
        unusual = abs(z[d]) >= BIG_Z or (abs(z[d]) >= MIN_Z and volx >= MIN_VOLX) or (d in results and abs(z[d]) >= RESULT_Z)
        if not unusual and d not in latest:
            continue
        r, c = float(row["r"]), float(row["close"])
        bar = {"h": max(c, row["high"]) if np.isfinite(row["high"]) else c, "l": min(c, row["low"]) if np.isfinite(row["low"]) else c, "c": c}
        ev = level_event(levels, idx[d], idx, days, bar, float(p["close"].iloc[n - 1]))
        why = []
        if d in results:
            s = results[d]
            why.append({"k": "results", "at": s["date"], "eps": s["reported"], "est": s.get("estimate"), "pct": s.get("surprise_pct")})
        seen = covered is not None and covered + timedelta(hours=5, minutes=30) <= prev + CLOSE
        kept = stored.get(u["symbol"], {}).get(d)
        found = headlines(news, filings, prev, day, 1 if r > 0 else -1) if unusual or abs(z[d]) >= CALM_Z else []
        if found and unusual:
            stored.setdefault(u["symbol"], {})[d] = found
        elif not found and not seen and kept:  # the stories were trimmed since: use what an earlier run matched
            found = kept
        why += found
        s = shared_move(r, float(market.get(day, 0.0)), sector.get(day), u["industry"])
        if s:
            why.append(s)
        out.append({"d": d, "r": round(r, 4), "z": round(z[d], 1), "v": round(volx, 1), "u": unusual, "ev": ev, "why": why,
                    **({} if seen or found or kept is not None else {"old": True})})
    keep = {m["d"] for m in sorted((m for m in out if m["u"]), key=lambda m: -abs(m["z"]))[:MAX_MARKS]}
    return [m for m in out if m["d"] in keep or m["d"] in latest]


def look_back(jobs: list[tuple], budget_s: float, workers=6) -> dict:
    """Search headlines by date for candles older than the stored news. ``jobs`` holds (company, mark, previous session,
    market value, longer names, stored). A search that finds nothing is stored as an empty list and not repeated."""
    t0, session = time.time(), requests.Session()
    done = {"searched": 0, "found": 0, "failed": 0}

    def job(j):
        if time.time() - t0 > budget_s or done["failed"] >= 25:  # stop asking when Google refuses
            return
        u, m, prev, mcap, others, stored = j
        day = pd.Timestamp(m["d"])
        items = fetch_between(u, prev, day + timedelta(days=1), session)
        if items is None:
            done["failed"] += 1
            return
        news = [h for h in clean_news(u["symbol"], u["name"], mcap, items)[0] if about(h, u["symbol"], u["name"], others)]
        found = headlines(news, [], prev, day, 1 if m["r"] > 0 else -1)[:2]
        stored.setdefault(u["symbol"], {})[m["d"]] = found
        m.pop("old", None)
        at = next((i for i, w in enumerate(m["why"]) if w["k"] in ("market", "sector")), len(m["why"]))
        m["why"][at:at] = found
        done["searched"] += 1
        done["found"] += bool(found)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(job, jobs))
    return done


def interest(m: dict) -> float:
    """Order on the Charts page: how unusual the candle is, then what it did at a level, then whether a cause was found.
    This ranks what is worth reading. It does not predict the next move."""
    ev = m["ev"] or {}
    s = min(abs(m["z"]), 6) / 6 * 45 + min(np.log(max(m["v"], 1)) / np.log(6), 1) * 20
    s += {"up": 15, "down": 15, "held": 8, "rejected": 8}.get(ev.get("k"), 0)
    s += {"range": 8, "rising": 8, "falling": 8, "zone": 5}.get(ev.get("lv"), 0)
    return round(float(s + (12 if any(w["k"] in ("results", "news", "filing") for w in m["why"]) else 0)), 1)


def build(universe: list[dict], look_back_s: float = 0) -> dict:
    frames = {u["symbol"]: session_frame(u["symbol"]) for u in universe}
    frames = {s: p for s, p in frames.items() if len(p) > 70}
    if not frames:
        return {"stocks": 0}
    R = pd.DataFrame({s: p["r"].tail(BARS + 10) for s, p in frames.items()})
    R = R[R.notna().sum(axis=1) >= 0.5 * len(frames)]
    market = R.median(axis=1)
    groups = defaultdict(list)
    for u in universe:
        if u["symbol"] in frames:
            groups[u["industry"]].append(u["symbol"])
    sessions = [_key(d) for d in R.index[-FEED_SESSIONS:]][::-1]
    summary = {r["symbol"]: r for r in read_json(SITE_DATA / "summary.json", []) or []}
    order = sorted(frames, key=lambda s: -((summary.get(s) or {}).get("mcap") or 0))
    rank = {s: i + 1 for i, s in enumerate(order)}
    filings = defaultdict(list)
    for e in load_events("announcements"):
        filings[e["symbol"]].append(e)
    stored = read_json(STORE, {}) or {}

    others = longer_names(universe)
    by_stock, skipped, jobs = {}, [], []
    for u in universe:
        s = u["symbol"]
        c = read_json(SITE_DATA / "company" / f"{s.replace('&', '_')}.json")
        if s not in frames or not c:
            continue
        p = frames[s]
        if unadjusted_split(p, RECENT_SPLIT):
            skipped.append(s)
            by_stock[s] = []
            continue
        peers = [x for x in groups[u["industry"]] if x != s]
        sector = R[peers].median(axis=1).to_dict() if len(peers) >= 4 else {}
        mcap = (summary.get(s) or {}).get("mcap")
        news, first = clean_news(s, u["name"], mcap)
        news = [h for h in news if about(h, s, u["name"], others.get(s))]
        by_stock[s] = stock_marks(u, p, c, news, first, filings[s], market, sector, stored)
        for m in by_stock[s]:
            if m["u"] and m.get("old"):
                prev = p.index[p.index.get_loc(pd.Timestamp(m["d"])) - 1]
                jobs.append((u, m, prev, mcap, others.get(s), stored))
    looked = {}
    if look_back_s:
        jobs.sort(key=lambda j: rank[j[0]["symbol"]])
        jobs.sort(key=lambda j: j[1]["d"][:7], reverse=True)  # newest month first, large companies first within it
        looked = look_back(jobs, look_back_s)

    rows = []
    for u in universe:
        s = u["symbol"]
        if s not in by_stock:
            continue
        write_json(SITE_DATA / "reasons" / f"{s.replace('&', '_')}.json", {"marks": by_stock[s]})
        rows += [{"s": s, "n": short_name(u["name"]), "i": u["industry"], "rank": rank[s], "sc": interest(m), **m}
                 for m in by_stock[s] if m["d"] in sessions and (m["ev"] or m["u"])]
    oldest = _key(R.index[0])
    stored = {s: {d: w for d, w in sorted(x.items()) if d >= oldest} for s, x in sorted(stored.items())}
    write_json(STORE, {s: x for s, x in stored.items() if x}, compact=False)
    rows.sort(key=lambda x: -x["sc"])
    write_json(SITE_DATA / "charts.json", {"as_of": sessions[0], "updated": now_iso(), "sessions": sessions,
                                           "market": {_key(d): round(float(market[d]), 4) for d in R.index[-FEED_SESSIONS:]},
                                           "rows": rows, "skipped": skipped})
    return {"stocks": len(by_stock), "rows": len(rows), "skipped": skipped, "to_search": len(jobs), **looked}
