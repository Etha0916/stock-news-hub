/**
 * Shared TypeScript types — single source of truth for the app's domain model.
 * These mirror the JSON shapes returned by /api/themes and /api/articles
 * (see api/index.py).
 */

export interface Theme {
  label_en: string;
  label_zh: string;
  groups: string[];
}

export interface ThemeGroup {
  label_en: string;
  label_zh: string;
}

export interface ThemesPayload {
  groups: Record<string, ThemeGroup>;
  themes: Record<string, Theme>;
}

export interface Article {
  id: number;
  url: string;
  title: string;
  summary: string | null;
  published: string | null; // ISO 8601
  source: string;
  labels: string[];
  scores?: Record<string, number>; // per-theme classifier scores
  // Sentiment (added in migration 006; null for older articles)
  sentiment_score?: number | null;       // -1.0 .. +1.0
  sentiment_confidence?: number | null;  // 0.0 .. 1.0
  sentiment_rationale?: string | null;
}

export type SortMode = "time" | "relevance";

/** A user-created group of tickers (like a private Mag7). Stored in
 *  localStorage now; will move to server-side per-user in Phase 6. */
export interface CustomCategory {
  id: string;        // crypto.randomUUID()
  name: string;      // user-chosen, e.g. "我的 AI 板塊"
  symbols: string[]; // uppercase tickers, e.g. ["NVDA", "AAPL", "PLTR"]
  createdAt: number; // ms epoch
}

export interface ArticlesPayload {
  updated_at: string;
  count: number;
  articles: Article[];
}

export type Lang = "zh" | "en";

/** Per-ticker quote returned by /api/quote/:ticker (Phase 4 stage 4).
 *  Taiwan codes return the latest end-of-day bar: `session` "eod" (FinMind)
 *  or "delayed" (Yahoo fallback), `as_of` = trading date, currency TWD. */
export interface Quote {
  ticker: string;
  price: number;
  change: number | null;
  change_pct: number | null;
  high: number | null;
  low: number | null;
  open: number | null;
  prev_close: number | null;
  ts: string | null;
  as_of?: string;
  session?: "eod" | "delayed";
  currency?: string;
  source?: string;
}

/** Taiwan stock codes are 4-6 digits (2330, 0050, 00878). */
export const TW_CODE_RE = /^\d{4,6}$/;

/** /api/research/:ticker — see research.py for the exact semantics. */
export interface SentimentAggregate {
  article_count: number;
  average_score: number | null;   // -1 .. +1
  confidence: number | null;
  distribution: { bullish: number; neutral: number; bearish: number };
}

export interface ResearchHeadline {
  title: string;
  source: string;
  url: string;
  published: string | null;
  score: number | null;
  rationale: string | null;
}

export interface RevenueMonth {
  month: string;          // "2026-10"
  revenue: number | null; // thousand TWD (千元)
  yoy_pct: number | null;
  mom_pct: number | null;
  ytd_yoy_pct: number | null;
}

export interface RevenueMomentum {
  latest_month: string;
  revenue: number | null;
  yoy_pct: number | null;
  mom_pct: number | null;
  ytd_yoy_pct: number | null;
  trend_yoy_pct: number | null;
  trend_basis: "3m_avg_yoy" | "ytd_cumulative_yoy";
  consecutive_yoy_growth: number;
  consecutive_yoy_decline: number;
  is_12m_high: boolean | null;
  history_months: number;
  company_note: string | null;
}

export type DivergenceLabel =
  | "hype_warning"
  | "possibly_overlooked"
  | "aligned"
  | "no_clear_signal"
  | "insufficient_news"
  | "insufficient_revenue_data";

export interface Divergence {
  label: DivergenceLabel;
  sentiment_state: "bullish" | "neutral" | "bearish" | null;
  revenue_state: "up" | "flat" | "down" | null;
  explanation_zh: string;
  explanation_en: string;
}

export interface Research {
  symbol: string;
  market: "tw" | "us";
  company_name: string | null;
  sentiment: {
    window_hours: number;
    overall: SentimentAggregate;
    english: SentimentAggregate;
    chinese: SentimentAggregate;
  };
  headlines: ResearchHeadline[];
  revenue: {
    unit: string;
    momentum: RevenueMomentum | null;
    history: RevenueMonth[];
  } | null;
  divergence: Divergence | null;
}

/** Single OHLCV bar for K-line. */
export interface Candle {
  time: number; // unix seconds
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}
