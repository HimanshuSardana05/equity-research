"""Keep a weekly record of every company's verdict, so it can later be checked against what the price did.

The site's own files are rebuilt on every run, which would otherwise leave no trace of past verdicts.
One row per company, at most once every 7 days, in data/raw/verdicts.csv.
"""
from __future__ import annotations

import csv
from datetime import date

from common import RAW, SITE_DATA, read_json

PATH = RAW / "verdicts.csv"
COLS = ["date", "symbol", "price", "verdict", "score", "upside", "pe", "coffee_can", "buffett_score"]
EVERY_DAYS = 7


def record(path=PATH) -> int:
    rows = [r for r in read_json(SITE_DATA / "summary.json", []) or [] if r.get("price_date")]
    if not rows:
        return 0
    day = max(r["price_date"] for r in rows)
    last = None
    if path.exists():
        with path.open() as f:
            last = max((r["date"] for r in csv.DictReader(f)), default=None)
    if last and (date.fromisoformat(day) - date.fromisoformat(last)).days < EVERY_DAYS:
        return 0
    with path.open("a", newline="") as f:
        w = csv.writer(f)
        if last is None:
            w.writerow(COLS)
        for r in rows:
            w.writerow([day] + [r.get(c) for c in COLS[1:]])
    return len(rows)
