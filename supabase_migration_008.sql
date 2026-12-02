-- ============================================================
-- supabase_migration_008.sql
--   Watchlist: Taiwan stock codes.
--   A US symbol is its own news query (Yahoo per-ticker RSS). A Taiwan
--   code is not: ingest needs the company name to search news
--   ("台泥" 1101). The API stores it here when someone adds the code.
--   NULL for US symbols. Safe to re-run.
-- ============================================================

ALTER TABLE watchlist_tickers
    ADD COLUMN IF NOT EXISTS display_name TEXT;

-- Check after adding a Taiwan code on the site:
-- SELECT symbol, display_name, added_at FROM watchlist_tickers ORDER BY added_at DESC;
