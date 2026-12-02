"""
tw_data.py — Taiwan market data from FinMind (https://finmindtrade.com).

FinMind's free API works without a key. A free account token raises the
hourly quota: set FINMIND_TOKEN (Vercel env + GitHub secret). Datasets used:

    TaiwanStockInfo          code -> name, industry, market (twse / tpex)
    TaiwanStockPrice         daily OHLCV, published after the 13:30 close
    TaiwanStockMonthRevenue  monthly revenue in NTD (we store 千元, like TWSE)

Covers TWSE- and TPEx-listed stocks and ETFs. Parsers are pure functions
(plain dicts in, plain dicts out) so they are testable offline.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from typing import Optional

FINMIND_URL = "https://api.finmindtrade.com/api/v4/data"
USER_AGENT = "stock-news-hub/1.0 (+https://stock-news-hub.vercel.app)"
TAIPEI = timezone(timedelta(hours=8))   # no DST in Taiwan


class FinMindError(RuntimeError):
    def __init__(self, status, msg):
        super().__init__(f"finmind {status}: {msg}")
        self.status = status


def finmind_get(dataset: str, data_id: str, start_date: str | None = None,
                timeout: float = 10) -> list[dict]:
    params = {"dataset": dataset, "data_id": data_id}
    if start_date:
        params["start_date"] = start_date
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    token = os.environ.get("FINMIND_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"{FINMIND_URL}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                    timeout=timeout) as resp:
            body = json.loads(resp.read())
    except urllib.error.HTTPError as e:   # 402 = hourly quota used up
        raise FinMindError(e.code, e.read()[:200].decode("utf-8", "replace")) from None
    if body.get("status") != 200:
        raise FinMindError(body.get("status"), body.get("msg"))
    return body.get("data") or []


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def days_ago(n: int, today: date | None = None) -> str:
    return ((today or date.today()) - timedelta(days=int(n))).isoformat()


def month_add(d: date, n: int) -> date:
    """First day of the month `n` months after (or before) d."""
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def _num(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v


def _pct(cur, base) -> Optional[float]:
    if cur is None or not base or base <= 0:
        return None
    return round((cur / base - 1) * 100, 2)


# ---------------------------------------------------------------------------
# TaiwanStockInfo
# ---------------------------------------------------------------------------
def parse_stock_info(rows: list[dict]) -> Optional[dict]:
    """Rows for one code -> {code, name, industry, market}. FinMind lists some
    codes more than once (ETFs under several categories); newest row wins."""
    rows = [r for r in rows if r.get("stock_name")]
    if not rows:
        return None
    r = max(rows, key=lambda r: r.get("date") or "")
    return {"code": r.get("stock_id"), "name": r["stock_name"].strip(),
            "industry": r.get("industry_category"), "market": r.get("type")}


def stock_info(code: str, timeout: float = 8) -> Optional[dict]:
    return parse_stock_info(finmind_get("TaiwanStockInfo", code, timeout=timeout))


# ---------------------------------------------------------------------------
# TaiwanStockPrice
# ---------------------------------------------------------------------------
def _utc_midnight(d: str) -> int:
    return int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def parse_price_rows(rows: list[dict]) -> list[dict]:
    """Daily rows -> oldest-first candles in the shape the chart uses.
    Days without trades (close 0) are dropped."""
    out = []
    for r in rows:
        try:
            close = float(r["close"])
            if close <= 0:
                continue
            out.append({
                "time":   _utc_midnight(r["date"]),
                "open":   float(r["open"]),
                "high":   float(r["max"]),
                "low":    float(r["min"]),
                "close":  close,
                "volume": int(r.get("Trading_Volume") or 0),
            })
        except (KeyError, TypeError, ValueError):
            continue
    out.sort(key=lambda c: c["time"])
    return out


def quote_from_price_rows(code: str, rows: list[dict]) -> Optional[dict]:
    """Latest daily bar -> quote with the same keys as the US quote.
    FinMind's `spread` is the signed change vs the previous reference price."""
    valid = [r for r in rows if (_num(r.get("close")) or 0) > 0 and r.get("date")]
    if not valid:
        return None
    r = max(valid, key=lambda r: r["date"])
    close = float(r["close"])
    change = _num(r.get("spread")) or 0.0
    prev = close - change
    return {
        "ticker":     code,
        "price":      close,
        "change":     round(change, 4),
        "change_pct": round(change / prev * 100, 2) if prev > 0 else None,
        "high":       _num(r.get("max")),
        "low":        _num(r.get("min")),
        "open":       _num(r.get("open")),
        "prev_close": round(prev, 4),
        "ts":         f"{r['date']}T13:30:00+08:00",
        "as_of":      r["date"],
        "session":    "eod",
        "currency":   "TWD",
        "source":     "finmind",
    }


def quote_from_candles(code: str, candles: list[dict]) -> Optional[dict]:
    """Fallback quote from daily candles (Yahoo). The last bar may still be
    forming during the session, hence session='delayed'."""
    bars = [c for c in candles if c.get("close")]
    if not bars:
        return None
    last = bars[-1]
    prev = bars[-2]["close"] if len(bars) >= 2 else None
    change = (last["close"] - prev) if prev else None
    as_of = datetime.fromtimestamp(last["time"], TAIPEI).date().isoformat()
    return {
        "ticker":     code,
        "price":      last["close"],
        "change":     round(change, 4) if change is not None else None,
        "change_pct": round(change / prev * 100, 2) if prev else None,
        "high":       last.get("high"),
        "low":        last.get("low"),
        "open":       last.get("open"),
        "prev_close": prev,
        "ts":         datetime.fromtimestamp(last["time"], timezone.utc).isoformat(),
        "as_of":      as_of,
        "session":    "delayed",
        "currency":   "TWD",
        "source":     "yahoo",
    }


# ---------------------------------------------------------------------------
# TaiwanStockMonthRevenue
# ---------------------------------------------------------------------------
def revenue_rows_from_finmind(code: str, rows: list[dict], *, months: int = 36,
                              market: str = "twse", company_name: str | None = None,
                              industry: str | None = None) -> list[dict]:
    """FinMind monthly revenue -> monthly_revenue rows, newest first.

    FinMind's `date` is the filing month; `revenue_year` / `revenue_month` is
    the period, which is what we key on. Revenue comes in NTD and is stored
    in thousands (千元) to match TWSE. The percentages TWSE publishes are
    recomputed from the series: mom vs the previous month, yoy vs the same
    month a year earlier, cum_yoy = year-to-date vs the same span last year
    (only when every month of both spans is present)."""
    rev: dict[date, int] = {}
    for r in rows:
        try:
            ym = date(int(r["revenue_year"]), int(r["revenue_month"]), 1)
            rev[ym] = int(round(float(r["revenue"]) / 1000))
        except (KeyError, TypeError, ValueError):
            continue

    def ytd(ym: date) -> Optional[int]:
        span = [date(ym.year, m, 1) for m in range(1, ym.month + 1)]
        return sum(rev[m] for m in span) if all(m in rev for m in span) else None

    out = []
    for ym in sorted(rev, reverse=True)[:months]:
        cur = rev[ym]
        prev = rev.get(month_add(ym, -1))
        last_year = rev.get(month_add(ym, -12))
        cum, cum_ly = ytd(ym), ytd(month_add(ym, -12))
        out.append({
            "stock_id":              code,
            "year_month":            ym,
            "market":                market,
            "company_name":          company_name,
            "industry":              industry,
            "revenue":               cur,
            "revenue_prev_month":    prev,
            "revenue_last_year":     last_year,
            "mom_pct":               _pct(cur, prev),
            "yoy_pct":               _pct(cur, last_year),
            "cum_revenue":           cum,
            "cum_revenue_last_year": cum_ly,
            "cum_yoy_pct":           _pct(cum, cum_ly),
            "note":                  None,
            "report_date":           None,
        })
    return out
