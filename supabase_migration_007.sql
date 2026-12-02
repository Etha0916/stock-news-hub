-- ============================================================
-- supabase_migration_007.sql
--   Taiwan monthly revenue (月營收) — data source for Praesentire's
--   revenue-vs-sentiment tool.
--
--   Source: TWSE OpenAPI t187ap05_L (TWSE-listed companies), fetched
--   daily by revenue.py / .github/workflows/revenue.yml.
--   Amounts are thousands of NTD (千元), exactly as TWSE reports them.
--   One row per (stock_id, month); re-fetches upsert in place.
-- ============================================================

CREATE TABLE IF NOT EXISTS monthly_revenue (
    stock_id              TEXT        NOT NULL,   -- e.g. '2330'
    year_month            DATE        NOT NULL,   -- first day of the revenue month
    market                TEXT        NOT NULL DEFAULT 'twse',
    company_name          TEXT,
    industry              TEXT,
    revenue               BIGINT,                 -- 當月營收 (千元)
    revenue_prev_month    BIGINT,                 -- 上月營收
    revenue_last_year     BIGINT,                 -- 去年當月營收
    mom_pct               REAL,                   -- 上月比較增減 (%)
    yoy_pct               REAL,                   -- 去年同月增減 (%)
    cum_revenue           BIGINT,                 -- 當月累計營收 (YTD)
    cum_revenue_last_year BIGINT,                 -- 去年累計營收
    cum_yoy_pct           REAL,                   -- 前期比較增減 (%) — YTD YoY
    note                  TEXT,                   -- company's own explanation (備註)
    report_date           DATE,                   -- 出表日期
    fetched_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (stock_id, year_month)
);
-- The primary key index (stock_id, year_month) also serves
-- "latest N months for one stock" queries (backward index scan).

-- Lock it down like `articles` after the RLS audit: RLS on, no policies.
-- anon / authenticated roles see nothing. The API and the ingest job
-- connect as the database owner via DATABASE_URL, which bypasses RLS.
ALTER TABLE monthly_revenue ENABLE ROW LEVEL SECURITY;

-- Sanity check after the first revenue.py run:
-- SELECT year_month, count(*) AS companies, max(fetched_at) AS last_fetch
--   FROM monthly_revenue GROUP BY year_month ORDER BY year_month DESC;
--
-- SELECT stock_id, company_name, year_month, revenue, yoy_pct, cum_yoy_pct
--   FROM monthly_revenue
--  WHERE stock_id IN ('2330','2454','2317')
--  ORDER BY stock_id, year_month DESC;
