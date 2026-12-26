"""Surprises: stocks where unexpected news and an unusual market reaction arrive together.

For each of the last few sessions a stock is picked when it has a real news story or filing AND something abnormal
around it. The 0-100 score adds four parts:
  * price  (40): the move relative to the median Nifty 500 stock, in units of the stock's own daily volatility
  * volume (20): traded volume against its 20-day median
  * buzz   (20): real headlines against the stock's usual daily count
  * event  (20): how unexpected that kind of news is (tax raid, CEO exit, takeover ... down to an analyst call)
News that came out after the last close is listed as "fresh": the market has not traded on it yet.

Everything comes from data the pipeline already stores (prices, data/raw/news, NSE announcements). Picks are kept in
data/raw/events/surprises.json because older headlines are trimmed from the news files.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from common import EVENTS, RAW, SITE_DATA, now_iso, read_json, write_json
from events import load_events
from news import _names, short_name
from prices import load_prices, unadjusted_split

SESSIONS = 5            # sessions looked at on every run
KEEP_DAYS = 45          # how long picks stay in the stored history
HISTORY = EVENTS / "surprises.json"
MIN_SCORE = 50          # to be listed
MIN_Z, MIN_Z_STRONG = 2.0, 1.8   # smallest reaction, and the smallest for a serious event
MIN_VOLX = 1.5          # a move on normal volume is usually the market or the sector, not the news
MATERIAL = 0.001        # a tax demand, order or stake below 0.1% of market value is not a surprise
MATERIAL_FRESH = 0.005  # stricter when there is no market reaction to confirm it
CLOSE = timedelta(hours=15, minutes=30)
IST = timedelta(hours=5, minutes=30)
WEIGHTS = {"price": 40, "volume": 20, "buzz": 20, "event": 20}

# (key, label, how unexpected 0..1, headline pattern). The first match wins, so specific kinds come first.
EVENT_TYPES = [
    ("fraud", "Fraud, default or insolvency", 1.0,
     r"\b(fraud|scam|embezzl\w*|money launder\w*|forensic|whistle-?blower|siphon\w*|defaults? on|insolvency|bankruptcy)\b"),
    ("raid", "Tax, legal or regulatory trouble", 0.9,
     r"\b(raids?|raided|search(es)? and seizure|income.tax|i-t (dept|department|survey|surveys)|tax (demand|penalty|notice|probe|survey)|"
     r"show.cause|sebi (order|probe|notice|bars|action|warning)|warning letter|import alert|penalt(y|ies)|probe|investigation|"
     r"high court|supreme court|bombay hc|delhi hc|legal setback|lawsuit|sues?|sued|cancel(s|led|lation)?|banned|ban on|suspend\w*)\b"),
    ("accident", "Accident or disruption", 0.9,
     r"\b(fire (at|breaks)|blaze|explosion|accident|shutdown|shuts down|halts? (production|operations)|strike at|cyber ?attack|data breach|recall)\b"),
    ("exit", "Leadership change", 0.85,
     r"\b(resign\w*|steps? down|stepping down|quits?|exits? (as|executive|role)|new (ceo|md|cfo|chairman|chairperson)|removed as|successor|succession)\b"),
    ("deal", "Takeover, merger or stake deal", 0.85,
     r"\b(acquir\w*|acquisition|takeover|merger|merge|demerger|open offer|buyout|stake (sale|buy|in|sold)|(buys?|sells?|picks? up|offloads?) [^|]{0,25}stake|spin-?off|joint venture)\b"),
    ("policy", "Policy or sector shock", 0.75,
     r"\b(tariffs?|trade deal|import duty|export (ban|duty)|gst (cut|hike|rate|council)|govt|government|ministry|minister|sitharaman|cabinet|rbi (norm|rule|draft|circular|cap)\w*|"
     r"subsidy|scheme|portal|surya ghar|price (cap|hike|cut)|fee hike|policy)\b"),
    ("capital", "Share sale, fund raise or corporate action", 0.6,
     r"\b(qip|qib|block deal|bulk deal|ofs|offer for sale|promoters? (sell|sells|sold|buy|buys|offload\w*|pledge)|pledged?|rights issue|preferential|buyback|bonus issue|stock split|"
     r"lock-?in|fund ?rais\w*|rais(es|ed) (rs|₹))\b"),
    ("approval", "Approval or product breakthrough", 0.7,
     r"\b(usfda|us fda|fda|health canada|ema|complete response letter|approval|patent|breakthrough|discovery|discoveries|biosimilar)\b"),
    ("order", "Large order or contract", 0.65,
     r"\b((bags?|wins?|secures?|receives?|gets?|lands?) [^|]{0,60}(orders?|contracts?|projects?|deal)|order (win|book|inflow)s?|contract worth|mega deal|work order|(new|electric) buses)\b"),
    ("results", "Results or business update", 0.55,
     r"\b(q[1-4]|quarterly|net profit|profit (rises|falls|jumps|drops|surges|slumps|warning)|earnings|ebitda|margins?|guidance|business update|aum|monthly sales|"
     r"exposure|clarif\w*)\b"),
    ("rating", "Broker or credit-rating call", 0.5,
     r"\b(upgrade[sd]?|downgrade[sd]?|initiat\w* coverage|target price|raises? target|cuts? target|brokerages?|sees \d+%|credit rating|"
     r"(jefferies|clsa|morgan stanley|goldman|citi|ubs|nomura|macquarie|jpmorgan|hsbc|emkay|motilal|nuvama|kotak institutional|bernstein))\b"),
]
EVENT_RX = [(k, re.compile(rx, re.I)) for k, _, _, rx in EVENT_TYPES]
LABEL = {k: l for k, l, _, _ in EVENT_TYPES} | {"other": "News-driven move"}
WEIGHT = {k: w for k, _, w, _ in EVENT_TYPES} | {"other": 0.25}

# Pages that are not news: quote pages, auto-written notes, scheduled notices, previews.
NOISE = re.compile(
    r"market cap\b.*[:–-]|share price today|stock price (today|live|forecast|, )|live nse/bse|price (forecast|target \d{4}|prediction)|price analysis|share price analysis|"
    r"fundamentals & ratios|options chain|seasonal returns|stock splits?: check|dividend: check|dividend history|earnings date|chart image|analyst (insights|predictions)|"
    r"investor analysis|trader analysis|stockiq|technical (momentum|signals?|outlook|upgrades?|weakness)|open interest|\betf\b|ucits|index fund|share price rises \d|bonus shares: check|golden cross|death cross|elliott|fibonacci|moving average|is rated|rated (hold|buy|sell|strong)|"
    r"trading window|record date|board meeting|schedules? (investor|earnings|analyst)|(investor|analyst|earnings) (meet|call|conference)|to (review|consider|announce) q[1-4]|"
    r"esop|commercial paper|newspaper|recruitment|walk-?in|walkin|jobs?\b|admit card|syllabus|vs [a-z .&]+ share|share: q[1-4]|holdings? in (november|december|january)|"
    r"which (stock|is better)|13[gd]\b|multibagger returns|valuation view|valuations? (shift|grade|look)|fully valued|intrinsic value|52.?week low streak|schedule 13|investor plant visit|csr\b", re.I)
JUNK_SRC = re.compile(
    r"tradingview|facebook|linkedin|youtube|instagram|reddit|howl\.?link|stockinvest|stocktitan|simply wall|traders union|webull|tipranks|yahoo|marketwatch|multibagg|kalkine|"
    r"freejobalert|sofascore|gurufocus|value research|marketscreener|ad.?hoc.?news|investywise|filmink|pressreader|udaipur kiran|indiaipo|ipo watch", re.I)
GOOD_SRC = re.compile(
    r"economic times|mint|moneycontrol|business standard|businessline|financial express|cnbc|ndtv profit|business today|reuters|bloomberg|press trust|et now|"
    r"fortune india|times of india|hindu|zee business|free press|hans india|newsbytes|et energyworld|et auto|et manufacturing|indian express|moneylife|dalal street", re.I)
ROUNDUP = re.compile(
    r"stocks? (to|in) (watch|focus|news)|top (gainers|losers|traded)|gainers and losers|closing bell|opening bell|market (wrap|live|today)|^sensex|^nifty|(sensex|nifty)\b.*\b(ends?|settles?|closes?|snaps?)\b|among \d+|\d+ stocks|"
    r"buy, sell|intraday movers|top 10@10|& more|and more", re.I)
WHY = re.compile(r"\b(after|as|amid|on|over|following|due to|despite|because)\b", re.I)
PRICE_RECAP = re.compile(
    r"\b(shares?|stocks?|share price)\b.*\b(surge|jump|rall|soar|zoom|rise|gain|climb|fall|fell|drop|tank|plunge|tumble|crash|slump|slip|sink|crack|rebound|hit)|"
    r"\b(surges?|jumps?|soars?|zooms?|tanks?|plunges?|tumbles?|crash(es)?|slumps?|sinks?) \d|\b(rises?|falls?|gains?|drops?|slips?) after\b|upper circuit|lower circuit|intraday (low|high)|day's (low|high)", re.I)
UP = re.compile(r"\b(surg\w*|jump\w*|rall(y|ies|ied)|soar\w*|zoom\w*|ris(e|es|ing)|rose|gain\w*|climb\w*|rebound\w*|record high|52-week high)\b", re.I)
DOWN = re.compile(r"\b(fall\w*|fell|drop\w*|tank\w*|plung\w*|tumbl\w*|crash\w*|slump\w*|slip\w*|sink\w*|crack\w*|declin\w*|sell-?off|52-week low)\b", re.I)

# NSE filing subjects worth attention; the rest is routine compliance
FILINGS = [
    ("exit", r"resignation|change in management|cessation"),
    ("deal", r"^acquisition|^update-acquisition|sale or disposal|amalgamation|merger|scheme of arrangement|takeover|restructuring|open offer"),
    ("order", r"^bagging|^awarding"),
    ("accident", r"disruption"),
    ("approval", r"key licen|capacity addition|commencement of commercial"),
    ("raid", r"litigation|^action"),
    ("rating", r"credit rating- (revision|others)"),
    ("results", r"news verification|rumour|spurt in volume|outcome of board"),
]
FILING_RX = [(k, re.compile(rx, re.I)) for k, rx in FILINGS]


def _clip(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def amount_crore(t: str) -> float | None:
    """Largest rupee amount named in a headline, in crore."""
    out = []
    for num, unit in re.findall(r"(?:₹|\brs\.?|\binr)\s*([\d,]+(?:\.\d+)?)\s*-?\s*(lakh crore|crore|cr\b|lakhs?|million|mn|billion|bn)?", t, re.I):
        try:
            x = float(num.replace(",", ""))
        except ValueError:
            continue
        u = unit.lower()
        if not u and x < 1e5:
            continue  # a share price
        out.append(x * (1e5 if u == "lakh crore" else 1 if u.startswith("cr") else 0.01 if u.startswith("lakh") else 0.1 if u in ("million", "mn")
                        else 100 if u else 1e-7))
    return max(out) if out else None


def event_type(text: str) -> str:
    for k, rx in EVENT_RX:
        if rx.search(text):
            return k
    return "other"


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", t.lower())


def clean_news(sym: str, name: str, mcap: float | None = None, items: list[dict] | None = None) -> tuple[list[dict], str | None]:
    """Real headlines about the company, with IST times, and the earliest time the stored file covers.
    ``items`` replaces the stored file."""
    if items is None:
        items = (read_json(RAW / "news" / f"{sym.replace('&', '_')}.json", {}) or {}).get("items", [])
    names = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(n) for n in _names({"name": name})) + r")(?![a-z0-9])", re.I)
    out, seen = [], set()
    for it in items:
        t, src = it["t"], it.get("src") or ""
        if JUNK_SRC.search(src) or NOISE.search(t) or sum(ord(c) > 0x2FF and c not in "₹–—‘’“”…" for c in t) > 3:
            continue
        hit = names.search(t)
        if not hit and len(sym) <= 4 and not re.search(r"\b(shares?|stock)\b|₹|\brs\b", t, re.I):
            continue  # a short ticker alone also matches unrelated words (SCI, CUB)
        k = _norm(t)[:60]
        if k in seen:
            continue
        seen.add(k)
        amt, typ = amount_crore(t), event_type(t)
        size = amt / mcap if amt and mcap else None
        if size is not None and size < MATERIAL and typ in ("raid", "order", "deal", "fraud", "capital"):
            typ = "other"
        when = datetime.strptime(it["d"], "%Y-%m-%dT%H:%M") + IST
        out.append({"t": re.sub(r"\s+", " ", t).strip(), "src": src, "url": it["url"], "at": when, "type": typ, "size": size,
                    "pos": hit.start() if hit else t.find(sym), "recap": bool(PRICE_RECAP.search(t)), "roundup": bool(ROUNDUP.search(t))})
    first = min((i["d"] for i in items), default=None)
    return out, first


def headline_score(h: dict, direction: int) -> float:
    """How well a headline explains the move."""
    t = h["t"]
    s = 2.0 * WEIGHT[h["type"]] + (0.6 if WHY.search(t) else 0) + (0.7 if GOOD_SRC.search(h["src"]) else 0)
    s += 1.0 if explains(h) else 0  # says what moved the share
    s -= (1.5 if h["roundup"] else 0) + (0.6 if h["pos"] > 45 else 0) + (0.4 if t.endswith("?") or "what" in t.lower() else 0)
    if direction:
        up, down = bool(UP.search(t)), bool(DOWN.search(t))
        if up != down:
            s += 0.8 if up == (direction > 0) else -1.5
    return s


def pick_story(news: list[dict], direction: int, day: datetime | None = None) -> tuple[str, list[dict]]:
    """The kind of event behind the move, and the headlines that explain it, best first."""
    real = [h for h in news if not h["roundup"]]
    if not real:
        return "other", []
    score = lambda h: headline_score(h, direction) + (0.6 if day is not None and h["at"] >= day else 0)
    votes = Counter()
    for h in real:
        if h["type"] != "other":
            votes[h["type"]] += max(0.1, score(h))
    typ = max(votes, key=votes.get) if votes else "other"
    ranked = sorted(real, key=lambda h: score(h) + (0.5 if h["type"] == typ else 0), reverse=True)
    lead = ranked[0]
    if lead["type"] != typ and explains(lead):  # the best explanation wins over the most talked-about topic
        same = next((h for h in ranked if h["type"] == typ and explains(h)), None)
        if lead["type"] == "other" and same:  # "surges 8%, here's why" names no cause, this one does
            ranked.remove(same)
            ranked.insert(0, same)
        else:
            typ = lead["type"]
    return typ, ranked


def explains(h: dict) -> bool:
    """A headline that ties the share move to a cause."""
    return h["recap"] and bool(WHY.search(h["t"]))


def distinct(ranked: list[dict], n: int) -> list[dict]:
    """The first n headlines that do not just repeat an earlier one."""
    out, words = [], []
    for h in ranked:
        w = set(re.findall(r"[a-z0-9]+", h["t"].lower()))
        if any(len(w & o) / max(1, min(len(w), len(o))) > 0.6 for o in words):
            continue
        out.append(h)
        words.append(w)
        if len(out) == n:
            break
    return out


def filing_type(e: dict) -> str | None:
    for k, rx in FILING_RX:
        if rx.search(e.get("subject", "")):
            return k
    return None


def session_frame(sym: str) -> pd.DataFrame:
    p = load_prices(sym).dropna(subset=["close"])
    p["r"] = p["close"].pct_change()
    p["sd"] = p["r"].shift().rolling(60, min_periods=40).std().clip(lower=0.008)
    p["volx"] = p["volume"] / p["volume"].replace(0, np.nan).shift().rolling(20, min_periods=10).median()
    return p


def unadjusted(p: pd.DataFrame, bars=70) -> bool:
    """A split or bonus the price history has not been adjusted for yet (same limits as the daily check in prices)."""
    return unadjusted_split(p, bars)


def since_when(p: pd.DataFrame, i: int) -> str:
    """'biggest one-day fall since 4 Jun 2024' for the move on row i, when that is at least three months."""
    r = p["r"].to_numpy()
    x = r[i]
    prev = np.where(r[:i] <= x if x < 0 else r[:i] >= x)[0]
    word = "fall" if x < 0 else "gain"
    if len(prev) == 0:
        return f"biggest one-day {word} in its price history" if i > 250 else ""
    d = p.index[prev[-1]]
    if (p.index[i] - d).days < 90:
        return ""
    return f"biggest one-day {word} since {d.day} {d:%b %Y}"


def _link(h):
    return {"t": h["t"], "src": h["src"], "url": h["url"], "at": h["at"].strftime("%Y-%m-%dT%H:%M")}


def _filing(e):
    text = re.sub(r"^.*?informed the exchange\s*(about|that|regarding)?\s*", "", e.get("text", ""), flags=re.I).strip(" .'\"")
    if not text or _norm(text) == _norm(e["subject"]) or len(text) < 12:
        text = re.sub(r"\s*\(?-?\(?Sub-para.*$|-XBRL$", "", e["subject"])
    return {"t": text[:200], "src": "NSE filing", "url": e.get("link", ""), "at": e["date"]}


def usual_buzz(news: list[dict], first: str | None, before: datetime) -> float:
    """Headlines on a normal day before `before` (at least 0.5, as the stored history is short)."""
    if not first:
        return 0.5
    start = max(datetime.strptime(first, "%Y-%m-%dT%H:%M") + IST, before - timedelta(days=30))
    days = max(1.0, (before - start).total_seconds() / 86400)
    return max(0.5, sum(1 for h in news if start <= h["at"] < before) / days)


def reaction(u, p, news, first, filings, day, prev_day, market) -> dict | None:
    """The stock's surprise on one traded session, if there is one."""
    if day not in p.index:
        return None
    i = p.index.get_loc(day)
    r, sd, volx = (float(p[c].iloc[i]) for c in ("r", "sd", "volx"))
    if not (math.isfinite(r) and math.isfinite(sd)):
        return None
    volx = volx if math.isfinite(volx) else 1.0
    z = (r - market[day]) / sd
    if abs(z) < MIN_Z_STRONG or volx < MIN_VOLX:
        return None
    lo, hi = prev_day + CLOSE, day + timedelta(days=1)  # after the previous close up to the end of the day
    opens = day + timedelta(hours=9)  # an overnight story about a share move describes the session before
    todays = [h for h in news if lo <= h["at"] < hi and not (h["recap"] and h["at"] < opens)]
    direction = 1 if r > 0 else -1
    typ, ranked = pick_story(todays, direction, day)
    fl = [(filing_type(e), e) for e in filings if lo.strftime("%Y-%m-%dT%H:%M") <= e["date"] < hi.strftime("%Y-%m-%dT%H:%M")]
    fl = [(k, e) for k, e in fl if k]
    if typ == "other" and fl:  # only a filing says what happened
        typ = max((k for k, _ in fl), key=lambda k: WEIGHT[k])
    strong = WEIGHT[typ] >= 0.7
    if abs(z) < (MIN_Z_STRONG if strong else MIN_Z):
        return None
    usual = usual_buzz(news, first, lo)
    buzz = len(todays) / usual
    parts = {"price": _clip((abs(z) - 1) / 4), "volume": _clip(math.log(max(volx, 1)) / math.log(8)),
             "buzz": _clip(math.log(max(buzz, 1)) / math.log(8)) * _clip(len(todays) / 4), "event": WEIGHT[typ]}
    story = bool(fl) or (typ != "other" and bool(ranked)) or (len(ranked) >= 3 and any(h["recap"] for h in ranked[:3]) and buzz >= 1.5)
    base = {"symbol": u["symbol"], "name": u["name"], "industry": u["industry"], "date": day.strftime("%Y-%m-%d"),
            "ret": r, "market": market[day], "z": z, "volx": volx, "close": float(p["close"].iloc[i])}
    if not story:
        covered = first and datetime.strptime(first, "%Y-%m-%dT%H:%M") + IST <= lo  # else the headlines were trimmed, not missing
        return {**base, "unexplained": True} if covered and abs(z) >= 3 and volx >= 2 else None
    score = round(sum(WEIGHTS[k] * v for k, v in parts.items()))
    if score < MIN_SCORE:
        return None
    links = [_link(h) for h in distinct(ranked, 4)]
    links += [_filing(e) for k, e in fl if k == typ or not links][: 2 if links else 3]
    return {**base, "state": "traded", "type": typ, "score": score,
            "parts": {k: round(WEIGHTS[k] * v) for k, v in parts.items()},
            "news_n": len(todays), "news_usual": round(usual, 1), "record": since_when(p, i), "links": links}


def fresh(u, p, news, filings, last_day) -> dict | None:
    """Serious news after the last close, which the market has not traded on yet."""
    lo = last_day + CLOSE
    new = [h for h in news if h["at"] >= lo and not h["recap"] and not h["roundup"] and WEIGHT[h["type"]] >= 0.65
           and (h["size"] is None or h["size"] >= MATERIAL_FRESH)]
    # a story that already ran during the session is not new
    old = {h["type"] for h in news if last_day - timedelta(days=4) <= h["at"] < lo and not h["roundup"]}
    new = [h for h in new if h["type"] not in old]
    fl = [(filing_type(e), e) for e in filings if e["date"] >= lo.strftime("%Y-%m-%dT%H:%M")]
    by_type = Counter(h["type"] for h in new)
    if not by_type:
        return None
    typ = max(by_type, key=lambda k: (by_type[k], WEIGHT[k]))
    match = [e for k, e in fl if k == typ]
    if by_type[typ] + min(1, len(match)) < 2:  # one headline alone is often wrong or trivial
        return None
    ranked = sorted((h for h in new if h["type"] == typ), key=lambda h: headline_score(h, 0), reverse=True)
    return {"symbol": u["symbol"], "name": u["name"], "industry": u["industry"], "date": last_day.strftime("%Y-%m-%d"),
            "state": "fresh", "type": typ, "score": round(100 * WEIGHT[typ] * _clip(0.55 + 0.12 * by_type[typ])),
            "close": float(p["close"].iloc[-1]), "news_n": by_type[typ], "links": [_link(h) for h in distinct(ranked, 4)] + [_filing(e) for e in match[:1]]}


def build(universe: list[dict]) -> dict:
    frames = {u["symbol"]: session_frame(u["symbol"]) for u in universe}
    frames = {s: p for s, p in frames.items() if len(p) > 70}
    count = Counter(d for p in frames.values() for d in p.index[-SESSIONS - 3:])
    days = sorted(d for d, n in count.items() if n >= 0.5 * len(frames))[-SESSIONS - 1:]  # skips days only a few stocks have
    if len(days) < 2:
        return {"picks": 0}
    market = {d: float(np.nanmedian([p["r"].get(d, np.nan) for p in frames.values()])) for d in days}
    mcaps = {r["symbol"]: r.get("mcap") for r in read_json(SITE_DATA / "summary.json", []) or []}  # crore, from analyze.build_all
    by_sym: dict[str, list] = {}
    for e in load_events("announcements"):
        by_sym.setdefault(e["symbol"], []).append(e)

    picks, unexplained, skipped = [], [], []
    for u in universe:
        s = u["symbol"]
        p = frames.get(s)
        if p is None:
            continue
        if unadjusted(p):
            skipped.append(s)
            continue
        news, first = clean_news(s, u["name"], mcaps.get(s))
        filings = by_sym.get(s, [])
        for prev, day in zip(days, days[1:]):
            x = reaction(u, p, news, first, filings, day, prev, market)
            if x:
                (unexplained if x.get("unexplained") else picks).append(x)
        x = fresh(u, p, news, filings, days[-1])
        if x:
            picks.append(x)

    # The two latest sessions are always recomputed; for older ones keep a stored pick whose headlines have since been trimmed
    key = lambda x: (x["symbol"], x["date"], x["state"])
    settled = {d.strftime("%Y-%m-%d") for d in days[1:-2]}
    since = (days[-1] - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    first_day = days[1].strftime("%Y-%m-%d")
    merged = {key(x): x for x in (read_json(HISTORY, []) or [])
              if x["state"] == "traded" and since <= x["date"] and (x["date"] < first_day or x["date"] in settled)}
    merged.update({key(x): x for x in picks})
    hist = sorted(merged.values(), key=lambda x: (x["date"], x["score"]), reverse=True)
    write_json(HISTORY, [x for x in hist if x["state"] == "traded"], compact=False)

    out = []
    for x in hist:
        p = frames.get(x["symbol"])
        if p is None or x["symbol"] in skipped or x["date"] < first_day:
            continue
        last, then = float(p["close"].iloc[-1]), p["close"].get(pd.Timestamp(x["date"]))  # from today's file, so splits are adjusted
        out.append({**x, "short": short_name(x["name"]), "last": last, "since": last / float(then) - 1 if then else 0.0})
    write_json(SITE_DATA / "surprises.json", {
        "as_of": days[-1].strftime("%Y-%m-%d"), "updated": now_iso(), "sessions": [d.strftime("%Y-%m-%d") for d in reversed(days[1:])],
        "market": {d.strftime("%Y-%m-%d"): market[d] for d in days[1:]}, "types": LABEL, "weights": WEIGHTS, "min_score": MIN_SCORE,
        "picks": out, "unexplained": sorted(unexplained, key=lambda x: (x["date"], abs(x["z"])), reverse=True), "skipped": skipped})
    return {"picks": len(out), "unexplained": len(unexplained), "skipped": skipped}
