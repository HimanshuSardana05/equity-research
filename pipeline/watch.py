"""Market-hours watcher: sends a WhatsApp message soon after a stock becomes a surprise.

  python pipeline/watch.py --until 12:25   # scan every few minutes until 12:25 IST, sending alerts
  python pipeline/watch.py --once          # one scan that prints the alerts and sends nothing
  python pipeline/watch.py --test          # send one sample message

A stock qualifies by the rules of the Surprises tab (surprises.py), applied to the unfinished day:
  1. Yahoo quotes for all stocks give today's move. Volume so far is scaled up to a full day with DAY_CURVE.
  2. NSE announcements are read for all stocks, headlines only for stocks that already move enough or have a serious
     filing (asking Google News about 500 stocks every few minutes would get the watcher blocked).
  3. surprises.reaction() and surprises.fresh() decide, exactly as they do after the close.
Each stock is sent at most once a day per state ("moving", or "news out, not traded yet"). What was sent is kept in
data/cache/watch_sent.json. Prices are never written to disk, because the bar is unfinished.
"""
from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests

import whatsapp
from common import ROOT, SITE_DATA, UA, read_json, write_json, yf_symbol
from events import fetch_feeds, load_events
from news import fetch_one, short_name
from prices import IST
from surprises import (LABEL, MIN_VOLX, MIN_Z_STRONG, WEIGHT, clean_news, filing_type, fresh, reaction,
                       session_frame, unadjusted)
from universe import refresh_universe

CFG = read_json(ROOT / "config" / "surprise_alerts.json", {}) or {}
SENT = ROOT / "data" / "cache" / "watch_sent.json"
SITE_URL = os.environ.get("SITE_URL", "https://himanshusardana05.github.io/equity-research")
NEWS_EVERY = timedelta(minutes=10)  # per stock

# Share of a day's volume traded by each time: average of the Nifty 500 over a month of 5-minute bars (Nov-Dec 2026)
DAY_CURVE = [("09:15", 0.0), ("09:30", 0.084), ("09:45", 0.14), ("10:00", 0.187), ("10:30", 0.263), ("11:00", 0.329),
             ("11:30", 0.391), ("12:00", 0.45), ("12:30", 0.507), ("13:00", 0.562), ("13:30", 0.616), ("14:00", 0.673),
             ("14:30", 0.738), ("15:00", 0.836), ("15:15", 0.926), ("15:30", 1.0)]


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def day_share(now: datetime) -> float:
    return float(np.interp(now.hour * 60 + now.minute, [_minutes(t) for t, _ in DAY_CURVE], [v for _, v in DAY_CURVE]))


def quotes(symbols: list[str], today: pd.Timestamp) -> dict[str, tuple[float, float]]:
    """{symbol: (last price, volume so far)} for stocks that have traded today."""
    import yfinance as yf
    d = yf.download([yf_symbol(s) for s in symbols], period="1d", interval="1d", auto_adjust=False,
                    group_by="ticker", progress=False, threads=True)
    out = {}
    for s in symbols:
        try:
            x = d[yf_symbol(s)].dropna(subset=["Close"])
        except KeyError:
            continue
        if len(x) and pd.Timestamp(x.index[-1]).tz_localize(None).normalize() == today:
            out[s] = (float(x["Close"].iloc[-1]), float(x["Volume"].iloc[-1]))
    return out


def market_caps() -> dict[str, float]:
    """Market value in crore, from the last build: local if there is one, else the published site."""
    rows = read_json(SITE_DATA / "summary.json", [])
    if not rows:
        try:
            r = requests.get(f"{SITE_URL}/data/summary.json", headers=UA, timeout=30)
            r.raise_for_status()
            rows = r.json()
        except (requests.RequestException, ValueError) as e:
            print("market values unavailable, small orders and penalties are not filtered:", type(e).__name__, flush=True)
            rows = []
    return {x["symbol"]: x.get("mcap") for x in rows}


class Watcher:
    def __init__(self, now: datetime):
        self.today = pd.Timestamp(now.date())
        self.universe = refresh_universe()
        frames = {u["symbol"]: session_frame(u["symbol"]) for u in self.universe}
        self.frames = {s: p[p.index < self.today] for s, p in frames.items() if len(p) > 71}
        self.frames = {s: p for s, p in self.frames.items() if not unadjusted(p)}
        ends = pd.Series([p.index[-1] for p in self.frames.values()])
        self.prev_day = ends.mode().iloc[0]
        self.mcaps = market_caps()
        self.session = requests.Session()
        self.news_at: dict[str, datetime] = {}

    def with_today(self, sym: str, price: float, volume: float, share: float) -> pd.DataFrame:
        """The stock's history plus today's unfinished bar, with volume scaled to a full day."""
        p = self.frames[sym]
        row = pd.DataFrame({"close": [price], "volume": [volume / share]}, index=[self.today])
        q = pd.concat([p[["close", "volume"]], row])
        q["r"] = q["close"].pct_change()
        q["sd"] = q["r"].shift().rolling(60, min_periods=40).std().clip(lower=0.008)
        q["volx"] = q["volume"] / q["volume"].replace(0, np.nan).shift().rolling(20, min_periods=10).median()
        return q

    def refresh_news(self, stocks: list[dict], now: datetime) -> None:
        due = [u for u in stocks if u["symbol"] not in self.news_at or now - self.news_at[u["symbol"]] >= NEWS_EVERY]
        with ThreadPoolExecutor(4) as ex:
            got = list(ex.map(lambda u: fetch_one(u, self.session), due))
        for u in due:
            self.news_at[u["symbol"]] = now
        failed = [u["symbol"] for u, n in zip(due, got) if n < 0]
        if failed:
            print("news fetch failed:", ", ".join(failed), flush=True)

    def scan(self, now: datetime, quoted: dict | None = None, live: bool = True) -> list[dict]:
        """Every stock that is a surprise right now, best first."""
        quoted = quotes(list(self.frames), self.today) if quoted is None else quoted
        if len(quoted) < 0.5 * len(self.frames):
            print(f"only {len(quoted)} quotes for today, scan skipped", flush=True)
            return []
        if live:
            fetch_feeds(self.universe)
        since = (self.prev_day + timedelta(hours=15, minutes=30)).strftime("%Y-%m-%dT%H:%M")
        filings: dict[str, list] = {}
        for e in load_events("announcements"):
            if since <= e["date"] <= now.strftime("%Y-%m-%dT%H:%M"):
                filings.setdefault(e["symbol"], []).append(e)

        share = day_share(now)
        bars = {s: self.with_today(s, *q, share) for s, q in quoted.items()}
        market = {self.today: float(np.nanmedian([p["r"].iloc[-1] for p in bars.values()]))}
        stocks, moves, check = [], set(), []
        for u in self.universe:
            s = u["symbol"]
            if s not in bars or unadjusted(bars[s]):
                continue
            stocks.append(u)
            last = bars[s].iloc[-1]
            if abs(last["r"] - market[self.today]) / last["sd"] >= MIN_Z_STRONG and last["volx"] >= MIN_VOLX:
                moves.add(s)
            if s in moves or any(WEIGHT.get(filing_type(e), 0) >= 0.65 for e in filings.get(s, [])):
                check.append(u)
        if live:
            self.refresh_news(check, now)
        picks = []
        for u in stocks:
            s, moving = u["symbol"], u["symbol"] in moves
            news, first = clean_news(s, u["name"], self.mcaps.get(s))
            news = [h for h in news if h["at"] <= now.replace(tzinfo=None)]
            x = reaction(u, bars[s], news, first, filings.get(s, []), self.today, self.prev_day, market) if moving else None
            if x and x.get("unexplained"):
                x = None
            if not x and not moving:
                x = fresh(u, self.frames[s], news, filings.get(s, []), self.prev_day)
                if x:
                    x["ret"] = float(bars[s]["r"].iloc[-1])
            if x and x["score"] >= CFG.get("min_score", 50):
                picks.append(x)
        print(f"{now:%H:%M} IST: {len(quoted)} quotes, {len(check)} stocks checked for news, {len(picks)} surprises", flush=True)
        return sorted(picks, key=lambda x: -x["score"])


def message(x: dict) -> list[str]:
    """The four values of the WhatsApp template."""
    move = f"{x['ret'] * 100:+.1f}% today"
    if x["state"] == "traded":
        move += f", volume on pace for {x['volx']:.1f}x normal" + (f", {x['record']}" if x["record"] else "")
    else:
        move += ", no unusual move yet"
    lead = x["links"][0] if x["links"] else None
    why = LABEL[x["type"]] + (f". {lead['t'][:200]} ({lead['src']})" if lead else "")
    return [f"{short_name(x['name'])} ({x['symbol']}), score {x['score']}", move, why, f"{SITE_URL}/#company-{quote(x['symbol'], safe='')}"]


def deliver(picks: list[dict], today: str, send: bool) -> None:
    sent = {k: v for k, v in (read_json(SENT, {}) or {}).items() if v == today}
    for x in picks:
        key = f"{x['symbol']}|{x['state']}|{today}"
        if key in sent:
            continue
        if len(sent) >= CFG.get("max_per_day", 20):
            print(f"daily limit reached, not sent: {x['symbol']}", flush=True)
            continue
        m = message(x)
        print("  " + " | ".join(m), flush=True)
        if not send:
            continue
        try:
            whatsapp.send(m, CFG["template"], CFG["template_language"])
        except RuntimeError as e:  # tried again on the next scan
            print("  ", e, flush=True)
            continue
        sent[key] = today
        write_json(SENT, sent)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", default=CFG.get("last_scan", "15:30"), help="stop after this IST time")
    ap.add_argument("--once", action="store_true", help="one scan, print only")
    ap.add_argument("--test", action="store_true", help="send one sample message")
    a = ap.parse_args()
    now = datetime.now(IST)

    if a.once:
        deliver(Watcher(now).scan(now), now.date().isoformat(), send=False)
        return
    gone = whatsapp.missing()
    if gone:
        print("WhatsApp is not set up yet, missing secrets:", ", ".join(gone))
        return
    if a.test:
        whatsapp.send(["Sample alert, setup works", "+0.0% today", "This is a test message", f"{SITE_URL}/#surprises"],
                      CFG["template"], CFG["template_language"])
        print("sample accepted by WhatsApp")
        return
    if not CFG.get("enabled"):
        print("surprise alerts are switched off in config/surprise_alerts.json")
        return
    at = lambda t: now.replace(hour=_minutes(t) // 60, minute=_minutes(t) % 60, second=0, microsecond=0)
    start, end = at(CFG.get("first_scan", "09:30")), min(at(a.until), at(CFG.get("last_scan", "15:30")))
    if now.weekday() >= 5 or now >= end:
        print("outside market hours")
        return
    if now < start:
        time.sleep((start - now).total_seconds())
    w, misses = Watcher(now), 0
    while (now := datetime.now(IST)) <= end:
        try:
            q = quotes(list(w.frames), w.today)
            misses = 0 if q else misses + 1
            if misses == 4:  # an exchange holiday
                print("no stock has traded today, stopping")
                return
            deliver(w.scan(now, q), now.date().isoformat(), send=True)
        except Exception as e:  # one bad scan must not end the day
            print("scan failed:", type(e).__name__, e, flush=True)
        time.sleep(max(20, CFG.get("every_minutes", 5) * 60 - (datetime.now(IST) - now).total_seconds()))


if __name__ == "__main__":
    main()
