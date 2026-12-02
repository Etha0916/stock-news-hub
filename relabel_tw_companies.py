"""
relabel_tw_companies.py — one-time backfill of per-company Taiwan labels.

Re-runs the keyword classifier over articles already in the DB and appends
any new Taiwan stock-code labels (e.g. "2330") from config.TW_COMPANIES.
Sentiment scores are untouched, so this costs zero Claude API calls: every
article that was already scored instantly becomes per-company history.

Only ADDS Taiwan-company labels. Existing labels are never removed or changed.

Usage (from the repo root, DATABASE_URL in env):
    python relabel_tw_companies.py --days 180 --dry-run   # preview counts
    python relabel_tw_companies.py --days 180             # apply
"""
from __future__ import annotations

import argparse
from collections import Counter

from classify import classify
from config import TW_COMPANIES
from db import get_conn

TW_CODES = set(TW_COMPANIES)
BATCH = 500


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=180,
                    help="look back this many days (default 180)")
    ap.add_argument("--dry-run", action="store_true",
                    help="count what would change, write nothing")
    args = ap.parse_args()

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, title, summary, labels
                  FROM articles
                 WHERE published_at > NOW() - %s::interval
                """,
                (f"{int(args.days)} days",),
            )
            rows = cur.fetchall()
        print(f"[relabel] scanned {len(rows)} articles from the last {args.days} days")

        updates: list[tuple[list[str], object]] = []
        per_code: Counter = Counter()
        for r in rows:
            # Same text shape ingest.py feeds the classifier: "title. summary"
            text = f"{r['title']}. {r['summary'] or ''}"
            existing = set(r["labels"] or [])
            add = [l for l in classify(text)["labels"]
                   if l in TW_CODES and l not in existing]
            if add:
                updates.append((add, r["id"]))
                per_code.update(add)

        print(f"[relabel] {len(updates)} articles gain at least one company label")
        for code in sorted(TW_COMPANIES):
            print(f"    {code} {TW_COMPANIES[code]['zh']:<6} +{per_code.get(code, 0)}")

        if args.dry_run:
            print("[relabel] dry run — nothing written")
            return

        with conn.cursor() as cur:
            for i in range(0, len(updates), BATCH):
                cur.executemany(
                    "UPDATE articles SET labels = labels || %s::text[] WHERE id = %s",
                    updates[i:i + BATCH],
                )
                print(f"[relabel] wrote {min(i + BATCH, len(updates))}/{len(updates)}")
        # get_conn() commits on clean exit

    print("[relabel] done")


if __name__ == "__main__":
    main()
