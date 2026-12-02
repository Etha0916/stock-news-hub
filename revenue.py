"""
revenue.py — Taiwan monthly revenue (月營收) ingest.

Source: TWSE OpenAPI dataset t187ap05_L (上市公司每月營業收入彙總表).
One request returns the latest reported month for every TWSE-listed company,
with YoY / MoM / year-to-date figures already computed and the company's own
explanation (備註) for large swings.

Stores ALL listed companies, not just the tracked ones: it's one request either
way, the table stays tiny (~1,000 rows/month), and widening coverage later
needs no backfill.

Amounts are kept exactly as TWSE reports them: thousands of NTD (千元).

Runs daily from .github/workflows/revenue.yml. The upsert is idempotent:
re-running the same month refreshes it (companies occasionally restate).
TWSE refreshes this dataset roughly mid-month, after the 10th-of-month
filing deadline, so new months appear around the 15th.

History: TWSE only serves the latest month, so `--backfill` loads earlier
months from FinMind (see tw_data.py) for every company already in the table.
Backfilled rows never overwrite existing ones (TWSE's figures and notes win),
and companies that already have the requested history are skipped, so the
backfill is safe to re-run and resumes where it stopped.

Usage:  python revenue.py                      (DATABASE_URL in env)
        python revenue.py --dry-run            (fetch + parse only, no DB)
        python revenue.py --backfill           (36 months, every stored company)
        python revenue.py --backfill --codes 2330,1101 --months 48
        python revenue.py --backfill --codes 2330 --dry-run   (no DB)
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from datetime import date

TWSE_URL = "https://openapi.twse.com.tw/v1/opendata/t187ap05_L"
MIN_EXPECTED_ROWS = 500   # ~1,000 listed companies; far fewer = bad response

# TWSE field names (Chinese keys, exactly as the API returns them)
F_REPORT_DATE = "出表日期"
F_YEAR_MONTH  = "資料年月"
F_CODE        = "公司代號"
F_NAME        = "公司名稱"
F_INDUSTRY    = "產業別"
F_REV         = "營業收入-當月營收"
F_REV_PREV    = "營業收入-上月營收"
F_REV_LY      = "營業收入-去年當月營收"
F_MOM         = "營業收入-上月比較增減(%)"
F_YOY         = "營業收入-去年同月增減(%)"
F_CUM         = "累計營業收入-當月累計營收"
F_CUM_LY      = "累計營業收入-去年累計營收"
F_CUM_YOY     = "累計營業收入-前期比較增減(%)"
F_NOTE        = "備註"
REQUIRED_FIELDS = (F_YEAR_MONTH, F_CODE, F_REV, F_YOY)


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------
def roc_year_month(s: str) -> date:
    """'11509' (ROC year 115, month 09) -> date(2026, 9, 1)."""
    s = s.strip()
    return date(int(s[:-2]) + 1911, int(s[-2:]), 1)


def roc_date(s: str | None) -> date | None:
    """'1151017' -> date(2026, 10, 17). None if missing/malformed."""
    if not s or len(s.strip()) < 6:
        return None
    s = s.strip()
    try:
        return date(int(s[:-4]) + 1911, int(s[-4:-2]), int(s[-2:]))
    except ValueError:
        return None


def _clean(s) -> str | None:
    if s is None:
        return None
    s = str(s).strip().replace(",", "")
    return None if s in ("", "-", "--", "N/A") else s


def to_int(s) -> int | None:
    s = _clean(s)
    try:
        return int(float(s)) if s is not None else None
    except ValueError:
        return None


def to_float(s) -> float | None:
    s = _clean(s)
    try:
        return round(float(s), 4) if s is not None else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Fetch + parse
# ---------------------------------------------------------------------------
def fetch_twse() -> list[dict]:
    req = urllib.request.Request(
        TWSE_URL,
        headers={"Accept": "application/json", "User-Agent": "praesentire-revenue-ingest/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if not isinstance(data, list) or len(data) < MIN_EXPECTED_ROWS:
        raise RuntimeError(
            f"TWSE returned {len(data) if isinstance(data, list) else type(data).__name__} "
            f"rows (expected >= {MIN_EXPECTED_ROWS}) — refusing to write a partial snapshot"
        )
    missing = [f for f in REQUIRED_FIELDS if f not in data[0]]
    if missing:
        raise RuntimeError(f"TWSE schema changed — missing fields: {missing}")

    rows = []
    for d in data:
        code = (d.get(F_CODE) or "").strip()
        revenue = to_int(d.get(F_REV))
        if not code or revenue is None:
            continue
        rows.append({
            "stock_id":              code,
            "year_month":            roc_year_month(d[F_YEAR_MONTH]),
            "market":                "twse",
            "company_name":          (d.get(F_NAME) or "").strip() or None,
            "industry":              (d.get(F_INDUSTRY) or "").strip() or None,
            "revenue":               revenue,
            "revenue_prev_month":    to_int(d.get(F_REV_PREV)),
            "revenue_last_year":     to_int(d.get(F_REV_LY)),
            "mom_pct":               to_float(d.get(F_MOM)),
            "yoy_pct":               to_float(d.get(F_YOY)),
            "cum_revenue":           to_int(d.get(F_CUM)),
            "cum_revenue_last_year": to_int(d.get(F_CUM_LY)),
            "cum_yoy_pct":           to_float(d.get(F_CUM_YOY)),
            "note":                  _clean(d.get(F_NOTE)),
            "report_date":           roc_date(d.get(F_REPORT_DATE)),
        })
    return rows


_INSERT_SQL = """
INSERT INTO monthly_revenue (
    stock_id, year_month, market, company_name, industry,
    revenue, revenue_prev_month, revenue_last_year, mom_pct, yoy_pct,
    cum_revenue, cum_revenue_last_year, cum_yoy_pct, note, report_date
) VALUES (
    %(stock_id)s, %(year_month)s, %(market)s, %(company_name)s, %(industry)s,
    %(revenue)s, %(revenue_prev_month)s, %(revenue_last_year)s, %(mom_pct)s, %(yoy_pct)s,
    %(cum_revenue)s, %(cum_revenue_last_year)s, %(cum_yoy_pct)s, %(note)s, %(report_date)s
)"""

# Backfill: never touch a row that exists (TWSE's own figures win)
INSERT_IF_MISSING_SQL = _INSERT_SQL + "\nON CONFLICT (stock_id, year_month) DO NOTHING"

UPSERT_SQL = _INSERT_SQL + """
ON CONFLICT (stock_id, year_month) DO UPDATE SET
    market                = EXCLUDED.market,
    company_name          = EXCLUDED.company_name,
    industry              = EXCLUDED.industry,
    revenue               = EXCLUDED.revenue,
    revenue_prev_month    = EXCLUDED.revenue_prev_month,
    revenue_last_year     = EXCLUDED.revenue_last_year,
    mom_pct               = EXCLUDED.mom_pct,
    yoy_pct               = EXCLUDED.yoy_pct,
    cum_revenue           = EXCLUDED.cum_revenue,
    cum_revenue_last_year = EXCLUDED.cum_revenue_last_year,
    cum_yoy_pct           = EXCLUDED.cum_yoy_pct,
    note                  = EXCLUDED.note,
    report_date           = EXCLUDED.report_date,
    fetched_at            = NOW()
"""


# ---------------------------------------------------------------------------
# History backfill (FinMind)
# ---------------------------------------------------------------------------
QUOTA_PAUSE_S = 600     # FinMind's quota is hourly; wait it out in chunks
QUOTA_RETRIES = 6


def _finmind_with_retry(dataset: str, code: str, start: str) -> list[dict]:
    import tw_data
    for attempt in range(QUOTA_RETRIES + 1):
        try:
            return tw_data.finmind_get(dataset, code, start, timeout=30)
        except tw_data.FinMindError as e:
            if e.status != 402 or attempt == QUOTA_RETRIES:
                raise
            print(f"[backfill] FinMind quota reached — sleeping {QUOTA_PAUSE_S}s "
                  f"(retry {attempt + 1}/{QUOTA_RETRIES})")
            time.sleep(QUOTA_PAUSE_S)
    return []


def backfill(codes: list[str], months: int, dry_run: bool) -> None:
    import tw_data

    known: dict[str, dict] = {}
    have: dict[str, int] = {}
    if not dry_run:
        from db import get_conn
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (stock_id) stock_id, company_name, industry, market
                  FROM monthly_revenue
                 ORDER BY stock_id, year_month DESC
                """
            )
            known = {r["stock_id"]: r for r in cur.fetchall()}
            cur.execute("SELECT stock_id, count(*) AS n FROM monthly_revenue GROUP BY stock_id")
            have = {r["stock_id"]: r["n"] for r in cur.fetchall()}
    elif not codes:
        raise SystemExit("--backfill --dry-run needs --codes (it doesn't read the DB)")

    targets = codes or sorted(known)
    if not targets:
        raise SystemExit("monthly_revenue is empty: run `python revenue.py` first, or pass --codes")

    # ~290 requests/hour without a token, ~550 with one (FinMind: 300 / 600)
    pause = 6.5 if os.environ.get("FINMIND_TOKEN", "").strip() else 12.5
    # 12 extra months so the oldest kept month still has a YoY base
    start = tw_data.month_add(date.today().replace(day=1), -(months + 13)).isoformat()
    print(f"[backfill] {len(targets)} companies, {months} months each, "
          f"FinMind from {start}, {pause}s between requests")

    written = skipped = failed = empty = 0
    for i, code in enumerate(targets, 1):
        if have.get(code, 0) >= months:
            skipped += 1
            continue
        meta = known.get(code) or {}
        try:
            raw = _finmind_with_retry("TaiwanStockMonthRevenue", code, start)
            if not meta.get("company_name"):
                info = tw_data.stock_info(code, timeout=30) or {}
                meta = {"company_name": info.get("name"), "industry": info.get("industry"),
                        "market": info.get("market")}
        except Exception as e:
            failed += 1
            print(f"[backfill] {code} FAILED: {e}")
            time.sleep(pause)
            continue

        rows = tw_data.revenue_rows_from_finmind(
            code, raw, months=months,
            market=meta.get("market") or "twse",
            company_name=meta.get("company_name"),
            industry=meta.get("industry"),
        )
        if not rows:
            empty += 1
        elif dry_run:
            for r in rows[:3]:
                print(f"    {code} {r['year_month']:%Y-%m}: revenue={r['revenue']:,}k "
                      f"yoy={r['yoy_pct']}% mom={r['mom_pct']}% ytd_yoy={r['cum_yoy_pct']}%")
        else:
            from db import get_conn
            with get_conn() as conn, conn.cursor() as cur:   # commit per company = resumable
                cur.executemany(INSERT_IF_MISSING_SQL, rows)
            written += 1
        if i % 25 == 0:
            print(f"[backfill] {i}/{len(targets)} — written {written}, skipped {skipped}, "
                  f"empty {empty}, failed {failed}")
        time.sleep(pause)

    print(f"[backfill] done — written {written}, skipped {skipped} (already had history), "
          f"empty {empty} (no FinMind data), failed {failed}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Fetch TWSE monthly revenue into Supabase")
    ap.add_argument("--dry-run", action="store_true", help="fetch + parse only, no DB writes")
    ap.add_argument("--backfill", action="store_true",
                    help="load earlier months from FinMind instead of the TWSE snapshot")
    ap.add_argument("--codes", default="",
                    help="comma-separated stock codes for --backfill (default: every stored company)")
    ap.add_argument("--months", type=int, default=36, help="months of history for --backfill")
    args = ap.parse_args()

    if args.backfill:
        codes = [c.strip() for c in args.codes.split(",") if c.strip()]
        backfill(codes, max(1, min(args.months, 120)), args.dry_run)
        return

    rows = fetch_twse()
    months = sorted({r["year_month"].isoformat()[:7] for r in rows})
    print(f"[revenue] parsed {len(rows)} companies, month(s): {', '.join(months)}")

    if args.dry_run:
        for r in rows:
            if r["stock_id"] in ("2330", "2454", "2317"):
                print(f"    {r['stock_id']} {r['company_name']}: revenue={r['revenue']:,}k "
                      f"yoy={r['yoy_pct']}% mom={r['mom_pct']}% ytd_yoy={r['cum_yoy_pct']}%")
        print("[revenue] dry run — nothing written")
        return

    from db import get_conn  # imported here so --dry-run works without DATABASE_URL
    with get_conn() as conn, conn.cursor() as cur:
        cur.executemany(UPSERT_SQL, rows)
    print(f"[revenue] upserted {len(rows)} rows")


if __name__ == "__main__":
    main()
