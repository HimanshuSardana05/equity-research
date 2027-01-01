"""Pipeline entry point.

  python pipeline/run.py daily      # after market close: day's prices (NSE bhavcopy, or Yahoo until it is out), feeds, rotating fundamentals
  python pipeline/run.py weekly     # full price re-sync from Yahoo (re-adjusts splits) + more fundamentals
  python pipeline/run.py full       # first-time backfill of everything
  python pipeline/run.py analyze    # rebuild site data only
  python pipeline/run.py research   # re-sync prices, extend 10-year level history, refit the research tree
  (weekly also runs the research step)
Options: --limit N (first N symbols, for testing)
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone

from common import FUND, read_json
from analyze import build_all
from events import fetch_feeds, load_events
from fundamentals import refresh_fundamentals
from intraday import update_intraday
from prices import append_bhavcopies, append_yahoo_today, backfill_yf, corporate_action_suspects, price_path
from screener_import import import_all
from universe import refresh_universe

T0 = time.time()
MIN_STOCKS = 400  # fewer than this means a source failed: stop, so the site stays as it was
RUN_MINUTES = 105  # the workflow allows 120


def stale_fundamentals(symbols, max_age_days, cap):
    now = datetime.now(timezone.utc)
    recent_results = set()
    cutoff = (now - timedelta(days=4)).strftime("%Y-%m-%d")
    for e in load_events("announcements") + load_events("results"):
        txt = (e.get("subject", "") + " " + e.get("text", "")).lower()
        if e["date"] >= cutoff and ("financial result" in txt or e.get("kind") == "results"):
            recent_results.add(e["symbol"])
    todo = []
    for s in symbols:
        d = read_json(FUND / f"{s}.json")
        if not d:
            todo.append((0, s))
            continue
        age = (now - datetime.fromisoformat(d["fetched"])).days
        if s in recent_results:
            todo.append((1, s))
        elif age >= max_age_days:
            todo.append((2 + 1 / (age + 1), s))
    todo.sort()
    return [s for _, s in todo[:cap]]


def research_step(syms, reserve_min):
    """Extend the 10-year level history (time-boxed; unfinished stocks continue next week) and refit the tree."""
    from levels import precompute_long
    from research import run as research_run
    budget = max(300, (RUN_MINUTES - reserve_min) * 60 - (time.time() - T0) - 300)
    print(f"research: level history budget {budget / 60:.0f} min", flush=True)
    precompute_long(syms, budget_s=budget)
    try:
        research_run()
    except Exception as e:
        print("research failed:", repr(e), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["daily", "weekly", "full", "analyze", "research"])
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    uni = refresh_universe()
    if len(uni) < MIN_STOCKS:
        sys.exit(f"only {len(uni)} symbols in the Nifty 500 list: nothing published")
    if a.limit:
        uni = uni[:a.limit]
    syms = [u["symbol"] for u in uni]
    print(f"{a.mode}: {len(syms)} symbols", flush=True)

    if a.mode in ("full", "weekly", "research"):
        print("prices (yahoo, max history)...", flush=True)
        backfill_yf(syms, period="max")
    if a.mode == "daily":
        missing = [s for s in syms if not price_path(s).exists()]
        if missing:
            backfill_yf(missing, period="max")
        got = append_bhavcopies(syms)
        print("bhavcopy days appended:", got, flush=True)
        early = append_yahoo_today(syms)  # nothing to do once today's bhavcopy is in
        print("provisional Yahoo closes for today:", len(early), flush=True)
        if not got and not early:  # NSE unreachable -> fall back to Yahoo's recent bars
            backfill_yf(syms, period="1mo")
        sus = corporate_action_suspects(syms)
        if sus:  # a split/bonus since the last weekly re-sync: re-download those stocks fully adjusted
            print("re-adjusting after corporate action:", sus, flush=True)
            backfill_yf(sus, period="max")
    if a.mode != "research":  # a rebuild only fetches stocks that have no recent 5-minute candles yet
        print("5-minute candles:", update_intraday(syms, only_missing=a.mode == "analyze"), flush=True)
    if a.mode in ("weekly", "research"):
        research_step(syms, reserve_min=25 if a.mode == "weekly" else 12)
    if a.mode not in ("analyze", "research"):
        print("feeds:", fetch_feeds(uni), flush=True)
        try:
            from news import fetch_news
            print("news:", fetch_news(uni), flush=True)
        except Exception as e:
            print("news failed:", repr(e), flush=True)
        cap = {"full": len(syms), "weekly": 200, "daily": 90}[a.mode]
        todo = stale_fundamentals(syms, max_age_days=7, cap=cap)
        print("fundamentals to refresh:", len(todo), flush=True)
        refresh_fundamentals(todo)
    print("screener imports:", import_all(), flush=True)
    n = build_all(uni)
    print("built", n, "companies", flush=True)
    if n < min(MIN_STOCKS, len(uni)):
        sys.exit("too few companies built: nothing published")
    try:  # 5-minute, 15-minute and 1-hour candles for the Company chart
        from timeframes import build as build_timeframes
        print("short time frames:", build_timeframes(syms), flush=True)
    except Exception as e:
        print("short time frames failed:", repr(e), flush=True)
    try:  # zone-to-zone (deflecting vs directional) page
        from zones import build as build_zones
        build_zones(uni)
    except Exception as e:
        print("zones failed:", repr(e), flush=True)
    try:  # unexpected news with an unusual market reaction (needs summary.json from build_all)
        from surprises import build as build_surprises
        print("surprises:", build_surprises(uni), flush=True)
    except Exception as e:
        print("surprises failed:", repr(e), flush=True)
    try:  # movers of the day, week and month for the Today page (needs summary.json from build_all)
        from movers import build as build_movers
        print("movers:", build_movers(uni), flush=True)
    except Exception as e:
        print("movers failed:", repr(e), flush=True)
    try:  # stocks that meet the current trade logic (config/best_setups.json), with order prices
        from best_setups import build as build_best
        print("best setups:", build_best(uni), flush=True)
    except Exception as e:
        print("best setups failed:", repr(e), flush=True)
    try:  # every level of the trade logic (config/trade_levels.json) on the whole history
        from levels_backtest import build as build_levels
        print("levels:", build_levels(uni), flush=True)
    except Exception as e:
        print("levels failed:", repr(e), flush=True)
    try:  # what unusual candles did at a level, and the possible reasons (needs the company files from build_all)
        from reasons import build as build_reasons
        minutes = {"daily": 8, "full": 10, "weekly": 5}.get(a.mode, 0)  # for searching headlines of older candles
        print("reasons:", build_reasons(uni, look_back_s=minutes * 60), flush=True)
    except Exception as e:
        print("reasons failed:", repr(e), flush=True)
    if a.mode in ("daily", "weekly"):
        from verdict_log import record
        print("verdicts saved:", record(), flush=True)


if __name__ == "__main__":
    sys.exit(main())
