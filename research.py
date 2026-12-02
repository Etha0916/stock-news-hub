"""
research.py — per-stock research bundle for the News Hub ticker page.

For one ticker it combines:
  - news sentiment over a window (overall + English + Chinese),
  - the latest scored headlines with Claude's one-line rationale,
  - Taiwan monthly revenue momentum (Taiwan stock codes only),
  - a transparent sentiment-vs-revenue divergence label.

Semantics mirror Praesentire's API (praesentire/api/index.py) so the website
and the API never disagree. Pure functions work on plain rows; DB helpers take
an open connection. That keeps everything testable without a database.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

TW_CODE_RE = re.compile(r"^\d{4,6}$")
US_TICKER_RE = re.compile(r"^[A-Z]{1,6}$")

# Thresholds behind the divergence label (same as Praesentire's API)
SENTIMENT_BULLISH = 0.3
SENTIMENT_BEARISH = -0.3
REVENUE_UP_PCT = 5.0       # trend YoY >= +5%  -> revenue "up"
REVENUE_DOWN_PCT = -5.0    # trend YoY <= -5%  -> revenue "down"
MIN_ARTICLES = 3           # fewer scored articles than this = no news signal

DIVERGENCE_TEXT = {
    "hype_warning": ("新聞偏多，但營收年減。",
                     "News tone is bullish, but revenue is shrinking year over year."),
    "possibly_overlooked": ("新聞偏空，但營收年增。",
                            "News tone is bearish, but revenue is growing year over year."),
    "aligned": ("新聞情緒與營收趨勢方向一致。",
                "News tone and revenue trend point the same way."),
    "no_clear_signal": ("新聞情緒或營收趨勢偏中性，沒有明顯訊號。",
                        "News tone or revenue trend is roughly neutral."),
    "insufficient_news": (f"時間窗內評過分的新聞少於 {MIN_ARTICLES} 篇。",
                          f"Fewer than {MIN_ARTICLES} scored articles in the window."),
    "insufficient_revenue_data": ("目前還沒有這檔股票的月營收資料。",
                                  "No monthly revenue on file for this stock yet."),
}


# ---------------------------------------------------------------------------
# Symbols
# ---------------------------------------------------------------------------
def normalize_symbol(raw: str | None) -> Optional[str]:
    """'2330.tw' -> '2330', ' nvda ' -> 'NVDA'. None if neither format."""
    s = (raw or "").strip().upper()
    if s.endswith(".TW"):
        s = s[:-3]
    if TW_CODE_RE.match(s) or US_TICKER_RE.match(s):
        return s
    return None


def is_tw_code(symbol: str) -> bool:
    return bool(TW_CODE_RE.match(symbol or ""))


# ---------------------------------------------------------------------------
# Sentiment aggregation
# ---------------------------------------------------------------------------
def classify_lang(source: str | None) -> str:
    """CJK characters in the source NAME -> 'zh', else 'en'."""
    for ch in source or "":
        if "一" <= ch <= "鿿":
            return "zh"
    return "en"


def _r(x: Optional[float], nd: int = 2) -> Optional[float]:
    return round(x, nd) if x is not None else None


def aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {"article_count": 0, "average_score": None, "confidence": None,
                "distribution": {"bullish": 0, "neutral": 0, "bearish": 0}}
    scores = [r["sentiment_score"] for r in rows]
    confs = [r.get("sentiment_confidence") or 0 for r in rows]
    bullish = sum(1 for s in scores if s >= SENTIMENT_BULLISH)
    bearish = sum(1 for s in scores if s <= SENTIMENT_BEARISH)
    return {
        "article_count": len(rows),
        "average_score": round(sum(scores) / len(scores), 3),
        "confidence": round(sum(confs) / len(confs), 3),
        "distribution": {"bullish": bullish,
                         "neutral": len(scores) - bullish - bearish,
                         "bearish": bearish},
    }


# ---------------------------------------------------------------------------
# Monthly revenue momentum
# ---------------------------------------------------------------------------
def prev_month(d: date) -> date:
    return (d.replace(day=1) - timedelta(days=1)).replace(day=1)


def revenue_momentum(rows: list[dict]) -> Optional[dict]:
    """Newest-first revenue rows -> momentum signals.

    trend_yoy_pct = mean of the last 3 monthly YoY figures once 3 consecutive
    months are stored; until then, year-to-date cumulative YoY."""
    if not rows:
        return None
    latest = rows[0]
    run = [latest]
    for r in rows[1:]:
        if r["year_month"] == prev_month(run[-1]["year_month"]):
            run.append(r)
        else:
            break

    def streak(pred) -> int:
        n = 0
        for r in run:
            if r["yoy_pct"] is None or not pred(r["yoy_pct"]):
                break
            n += 1
        return n

    last3 = [r["yoy_pct"] for r in run[:3] if r["yoy_pct"] is not None]
    if len(last3) == 3:
        trend, basis = sum(last3) / 3, "3m_avg_yoy"
    else:
        trend, basis = latest["cum_yoy_pct"], "ytd_cumulative_yoy"

    is_12m_high = None
    if len(run) >= 12:
        is_12m_high = latest["revenue"] >= max(
            r["revenue"] for r in run[:12] if r["revenue"] is not None)

    return {
        "latest_month": latest["year_month"].strftime("%Y-%m"),
        "revenue": latest["revenue"],
        "yoy_pct": _r(latest["yoy_pct"]),
        "mom_pct": _r(latest["mom_pct"]),
        "ytd_yoy_pct": _r(latest["cum_yoy_pct"]),
        "trend_yoy_pct": _r(trend),
        "trend_basis": basis,
        "consecutive_yoy_growth": streak(lambda y: y > 0),
        "consecutive_yoy_decline": streak(lambda y: y < 0),
        "is_12m_high": is_12m_high,
        "history_months": len(run),
        "company_note": latest.get("note"),
    }


def classify_divergence(sentiment_avg: Optional[float], article_count: int,
                        trend_yoy: Optional[float]) -> dict:
    s_state = None
    if sentiment_avg is not None:
        s_state = ("bullish" if sentiment_avg >= SENTIMENT_BULLISH
                   else "bearish" if sentiment_avg <= SENTIMENT_BEARISH else "neutral")
    r_state = None
    if trend_yoy is not None:
        r_state = ("up" if trend_yoy >= REVENUE_UP_PCT
                   else "down" if trend_yoy <= REVENUE_DOWN_PCT else "flat")

    if r_state is None:
        label = "insufficient_revenue_data"
    elif s_state is None or article_count < MIN_ARTICLES:
        label = "insufficient_news"
    elif s_state == "bullish" and r_state == "down":
        label = "hype_warning"
    elif s_state == "bearish" and r_state == "up":
        label = "possibly_overlooked"
    elif (s_state, r_state) in (("bullish", "up"), ("bearish", "down")):
        label = "aligned"
    else:
        label = "no_clear_signal"

    zh, en = DIVERGENCE_TEXT[label]
    return {"label": label, "sentiment_state": s_state, "revenue_state": r_state,
            "explanation_zh": zh, "explanation_en": en}


# ---------------------------------------------------------------------------
# DB helpers (caller owns the connection)
# ---------------------------------------------------------------------------
def fetch_sentiment_rows(conn, label: str, hours: int) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT sentiment_score, sentiment_confidence, sentiment_rationale,
                   title, source, published_at, url
              FROM articles
             WHERE %s = ANY(labels)
               AND published_at > NOW() - %s::interval
               AND sentiment_score IS NOT NULL
             ORDER BY published_at DESC
            """,
            (label, f"{int(hours)} hours"),
        )
        return cur.fetchall()


def fetch_revenue_rows(conn, code: str, months: int = 12) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT year_month, company_name, industry, revenue, mom_pct, yoy_pct,
                   cum_yoy_pct, note
              FROM monthly_revenue
             WHERE stock_id = %s
             ORDER BY year_month DESC
             LIMIT %s
            """,
            (code, int(months)),
        )
        return cur.fetchall()


def lookup_company_names(conn, codes: list[str]) -> dict[str, str]:
    """Latest company name per Taiwan code, from monthly_revenue."""
    if not codes:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (stock_id) stock_id, company_name
              FROM monthly_revenue
             WHERE stock_id = ANY(%s)
             ORDER BY stock_id, year_month DESC
            """,
            (list(codes),),
        )
        return {r["stock_id"]: r["company_name"] for r in cur.fetchall() if r["company_name"]}


# ---------------------------------------------------------------------------
# Bundle
# ---------------------------------------------------------------------------
def build_research(symbol: str, sentiment_rows: list[dict],
                   revenue_rows: list[dict], hours: int, headlines: int = 5) -> dict:
    """Assemble the ticker-page payload from already-fetched rows."""
    en = [r for r in sentiment_rows if classify_lang(r.get("source")) == "en"]
    zh = [r for r in sentiment_rows if classify_lang(r.get("source")) == "zh"]
    overall = aggregate(sentiment_rows)
    tw = is_tw_code(symbol)

    out = {
        "symbol": symbol,
        "market": "tw" if tw else "us",
        "company_name": None,
        "sentiment": {"window_hours": hours, "overall": overall,
                      "english": aggregate(en), "chinese": aggregate(zh)},
        "headlines": [
            {"title": r["title"], "source": r["source"], "url": r["url"],
             "published": r["published_at"].isoformat() if r["published_at"] else None,
             "score": _r(r["sentiment_score"]), "rationale": r["sentiment_rationale"]}
            for r in sentiment_rows[:headlines]
        ],
        "revenue": None,
        "divergence": None,
    }
    if tw:
        momentum = revenue_momentum(revenue_rows)
        if revenue_rows:
            out["company_name"] = revenue_rows[0].get("company_name")
            out["revenue"] = {
                "unit": "thousand TWD",
                "momentum": momentum,
                "history": [
                    {"month": r["year_month"].strftime("%Y-%m"), "revenue": r["revenue"],
                     "yoy_pct": _r(r["yoy_pct"]), "mom_pct": _r(r["mom_pct"]),
                     "ytd_yoy_pct": _r(r["cum_yoy_pct"])}
                    for r in revenue_rows
                ],
            }
        out["divergence"] = classify_divergence(
            overall["average_score"], overall["article_count"],
            momentum["trend_yoy_pct"] if momentum else None,
        )
    return out
