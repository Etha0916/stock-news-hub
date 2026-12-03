"""
db.py — Supabase / Postgres connection + queries.

Uses psycopg v3 directly (no ORM) because our schema is small and the queries
are simple. Reads DATABASE_URL from environment.

For Vercel serverless: use the **Supabase Connection Pooler** URL (port 6543,
"transaction mode") — direct connections (port 5432) will exhaust the limit
under any real load. The pooler URL looks like:
    postgresql://postgres.XXX:PWD@aws-0-REGION.pooler.supabase.com:6543/postgres
"""
from __future__ import annotations

import os
import json
from contextlib import contextmanager
from typing import Iterable

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set. Add it to Vercel project env vars "
            "(for the API) and to GitHub Actions secrets (for ingest.py)."
        )
    return url


@contextmanager
def get_conn():
    url = _db_url()
    # Sanity check the URL — fail fast with a useful error if it's the wrong shape.
    # GitHub Actions has no IPv6, so the Direct connection (port 5432) hangs forever.
    # Always use the Transaction Pooler (port 6543).
    if ":5432/" in url and "pooler.supabase.com" not in url:
        raise RuntimeError(
            "DATABASE_URL points to Supabase Direct (port 5432). "
            "GitHub Actions runners are IPv4-only — Direct connections will hang. "
            "Use the Transaction Pooler URL (port 6543, host pooler.supabase.com)."
        )
    # prepare_threshold=None turns off server-side prepared statements.
    # The Supabase transaction pooler hands one server session to many
    # clients, so a statement one client prepared ("_pg3_0") is still there
    # when the next client prepares its own, and Postgres answers
    # 'prepared statement "_pg3_0" already exists'. psycopg prepares on every
    # executemany() and after 5 repeats of a query, which is what the revenue
    # backfill (one connection per company) and the ingest insert loop do.
    conn = psycopg.connect(url, row_factory=dict_row, connect_timeout=10,
                           prepare_threshold=None)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Write path — used by ingest.py
# Caller is responsible for connection lifecycle (one conn for the whole
# ingest run), so we don't pay 30 × connect-timeout if the DB is unreachable.
# ---------------------------------------------------------------------------
def upsert_article(conn, article: dict) -> int | None:
    """
    Insert if URL is new; skip if URL already exists.
    Returns the new article's id on insert, or None on duplicate.

    `article` may carry optional:
      - 'simhash' (signed 64-bit BIGINT)
      - 'minhash_bytes' (raw bytes, see dedupe.serialize_minhash)
      - 'sentiment_score' / 'sentiment_confidence' (float in [-1,1] / [0,1])
      - 'sentiment_rationale' / 'sentiment_model' / 'sentiment_scored_at'
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO articles
              (url_hash, url, title, summary, published_at,
               source, labels, scores, simhash, minhash_bytes,
               sentiment_score, sentiment_confidence, sentiment_rationale,
               sentiment_model, sentiment_scored_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s)
            ON CONFLICT (url_hash) DO NOTHING
            RETURNING id
            """,
            (
                article["url_hash"],
                article["url"],
                article["title"],
                article["summary"],
                article["published"],
                article["source"],
                article["labels"],
                Jsonb(article["scores"]),
                article.get("simhash"),
                article.get("minhash_bytes"),
                article.get("sentiment_score"),
                article.get("sentiment_confidence"),
                article.get("sentiment_rationale"),
                article.get("sentiment_model"),
                article.get("sentiment_scored_at"),
            ),
        )
        row = cur.fetchone()
        return row["id"] if row else None


def load_recent_simhashes(conn, hours: int = 24, limit: int = 5000) -> list[int]:
    """Pull simhashes from the last `hours` for the in-memory dedup pool.

    Bounded by `limit` (newest first) to keep the query under 5s even when
    article volume spikes. Missing older entries is fine: they'll still be
    caught at INSERT time via the url_hash UNIQUE constraint.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT simhash FROM articles
            WHERE published_at > NOW() - %s::interval
              AND simhash IS NOT NULL
            ORDER BY published_at DESC
            LIMIT %s
            """,
            (f"{int(hours)} hours", limit),
        )
        return [row["simhash"] for row in cur.fetchall()]


def load_recent_minhashes(
    conn, hours: int = 24, limit: int = 5000
) -> list[tuple[int, bytes]]:
    """Pull (id, minhash_bytes) pairs from the last `hours` for LSH building.

    Same bounding logic as load_recent_simhashes — `limit` keeps the query
    fast even with thousands of articles per day. Each MinHash is ~512 bytes,
    so 5000 rows = ~2.5 MB transfer (fits in a couple seconds over the
    Supabase pooler).
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, minhash_bytes FROM articles
            WHERE published_at > NOW() - %s::interval
              AND minhash_bytes IS NOT NULL
            ORDER BY published_at DESC
            LIMIT %s
            """,
            (f"{int(hours)} hours", limit),
        )
        return [(row["id"], bytes(row["minhash_bytes"])) for row in cur.fetchall()]


# ---------------------------------------------------------------------------
# Read path — used by api/index.py
# ---------------------------------------------------------------------------
def query_articles(
    themes: Iterable[str] | None = None,
    days: int = 14,
    limit: int = 500,
) -> list[dict]:
    """
    Return articles within the last `days`, optionally filtered to those
    tagged with any of the given themes (OR semantics via array overlap).
    Newest first.
    """
    interval = f"{int(days)} days"
    with get_conn() as conn, conn.cursor() as cur:
        if themes:
            theme_list = list(themes)
            cur.execute(
                """
                SELECT id, url, title, summary, published_at,
                       source, labels, scores,
                       sentiment_score, sentiment_confidence,
                       sentiment_rationale
                FROM articles
                WHERE published_at > NOW() - %s::interval
                  AND labels && %s
                ORDER BY published_at DESC
                LIMIT %s
                """,
                (interval, theme_list, limit),
            )
        else:
            cur.execute(
                """
                SELECT id, url, title, summary, published_at,
                       source, labels, scores,
                       sentiment_score, sentiment_confidence,
                       sentiment_rationale
                FROM articles
                WHERE published_at > NOW() - %s::interval
                ORDER BY published_at DESC
                LIMIT %s
                """,
                (interval, limit),
            )
        return cur.fetchall()


def stats() -> dict:
    """Quick health stats — used by /api/health."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
              COUNT(*)                         AS total,
              MAX(published_at)                AS newest,
              MIN(published_at)                AS oldest,
              COUNT(*) FILTER (
                WHERE published_at > NOW() - INTERVAL '24 hours'
              )                                AS last_24h,
              -- when ingest last stored an article (not when it was published)
              MAX(fetched_at)                  AS last_ingest,
              (EXTRACT(EPOCH FROM NOW() - MAX(fetched_at)) / 3600)::float8
                                               AS hours_since_ingest
            FROM articles
            """
        )
        row = cur.fetchone()
        hours = row["hours_since_ingest"]
        return {
            "total":   row["total"],
            "newest":  row["newest"].isoformat() if row["newest"] else None,
            "oldest":  row["oldest"].isoformat() if row["oldest"] else None,
            "last_24h": row["last_24h"],
            "last_ingest": row["last_ingest"].isoformat() if row["last_ingest"] else None,
            "hours_since_ingest": round(hours, 1) if hours is not None else None,
        }


# ---------------------------------------------------------------------------
# Watchlist (dynamic ticker registry)
# ---------------------------------------------------------------------------
def register_watchlist_ticker(conn, symbol: str, display_name: str | None = None) -> bool:
    """Register a ticker. Returns True if newly inserted, False if it
    already existed.

    `display_name` (Taiwan codes: the company name, e.g. 台泥) is what
    ingest needs to build the news query. It needs migration 008; US
    symbols don't pass it, so their path works without that migration."""
    with conn.cursor() as cur:
        if display_name is None:
            cur.execute(
                """
                INSERT INTO watchlist_tickers (symbol)
                VALUES (%s)
                ON CONFLICT (symbol) DO NOTHING
                RETURNING symbol
                """,
                (symbol.upper(),),
            )
            return cur.fetchone() is not None
        # xmax = 0 only on a freshly inserted row, so this still reports
        # "newly registered" while refreshing the name on re-registration.
        cur.execute(
            """
            INSERT INTO watchlist_tickers (symbol, display_name)
            VALUES (%s, %s)
            ON CONFLICT (symbol) DO UPDATE SET display_name = EXCLUDED.display_name
            RETURNING (xmax = 0) AS inserted
            """,
            (symbol.upper(), display_name),
        )
        row = cur.fetchone()
        return bool(row and row["inserted"])


def load_watchlist_symbols(conn) -> list[str]:
    """Return all registered watchlist tickers (uppercase)."""
    with conn.cursor() as cur:
        cur.execute("SELECT symbol FROM watchlist_tickers ORDER BY symbol")
        return [row["symbol"] for row in cur.fetchall()]


def load_watchlist_entries(conn) -> list[dict]:
    """Registered tickers with their display name (migration 008)."""
    with conn.cursor() as cur:
        cur.execute("SELECT symbol, display_name FROM watchlist_tickers ORDER BY symbol")
        return cur.fetchall()


def touch_watchlist_ticker(conn, symbol: str, articles_added: int = 0) -> None:
    """Update last_fetched_at + article_count after an ingest pass."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE watchlist_tickers
            SET last_fetched_at = NOW(),
                article_count   = article_count + %s
            WHERE symbol = %s
            """,
            (articles_added, symbol.upper()),
        )
