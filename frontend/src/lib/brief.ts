/**
 * Research brief → Markdown, for pasting into Gemini (or any chat model).
 *
 * Pure function: everything it needs comes in as arguments, so the output
 * is predictable and easy to check. The brief carries the data AND the
 * definitions behind it (score scale, thresholds, units), because the model
 * on the other end knows nothing about this site.
 */
import type { Candle, Lang, Quote, Research, SentimentAggregate } from "@/types";

export interface BriefInput {
  research: Research;
  quote?: Quote;
  candles: Candle[];
  rangeDays: number;
  displayName: string | null; // e.g. 台泥
  lang: Lang;
  now?: Date;
}

// ---------------------------------------------------------------------------
// Formatting
// ---------------------------------------------------------------------------
const signed = (x: number, digits = 2) => `${x > 0 ? "+" : ""}${x.toFixed(digits)}`;
export const fmtScore = (x: number | null | undefined) => (x == null ? "—" : signed(x));
export const fmtPct = (x: number | null | undefined) => (x == null ? "—" : `${signed(x)}%`);
export const fmtInt = (x: number | null | undefined) =>
  x == null ? "—" : Math.round(x).toLocaleString("en-US");
const fix2 = (x: number) =>
  x.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Revenue is stored in thousand TWD (千元). */
export function fmtRevenue(k: number | null | undefined, lang: Lang): string {
  if (k == null) return "—";
  if (lang === "zh") {
    return k >= 100_000 ? `${fix2(k / 100_000)} 億元` : `${Math.round(k / 10).toLocaleString("en-US")} 萬元`;
  }
  return k >= 1_000_000 ? `NT$${fix2(k / 1_000_000)}B` : `NT$${(k / 1_000).toFixed(1)}M`;
}

export function sentimentWord(x: number | null | undefined, lang: Lang): string {
  if (x == null) return lang === "zh" ? "無資料" : "no data";
  if (x >= 0.3) return lang === "zh" ? "偏多" : "bullish";
  if (x <= -0.3) return lang === "zh" ? "偏空" : "bearish";
  return lang === "zh" ? "中性" : "neutral";
}

const TPE: Intl.DateTimeFormatOptions = { timeZone: "Asia/Taipei" };

function shortDate(iso: string | null, lang: Lang): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString(lang === "zh" ? "zh-TW" : "en-US", {
    ...TPE, month: "2-digit", day: "2-digit",
  });
}

/** Google News source names are internal feed names, not publishers. */
function publisher(source: string): string | null {
  return /^Google(ZH|EN):/.test(source) ? null : source;
}

// ---------------------------------------------------------------------------
// Sections
// ---------------------------------------------------------------------------
function priceSection(q: Quote | undefined, candles: Candle[], days: number, lang: Lang): string[] {
  const zh = lang === "zh";
  const out = [zh ? "## 股價" : "## Price"];
  if (q) {
    const arrow = q.change == null ? ""
      : q.change === 0 ? (zh ? "持平" : "unchanged")
      : `${q.change > 0 ? "▲" : "▼"}${fix2(Math.abs(q.change))}`;
    const when = q.as_of ?? (q.ts ? q.ts.slice(0, 10) : "");
    const kind = q.session === "eod" ? (zh ? "收盤" : "Close") : (zh ? "價格" : "Price");
    out.push(zh
      ? `- ${kind} ${fix2(q.price)}${arrow ? `（${arrow}，${fmtPct(q.change_pct)}）` : ""}${when ? `，${when}` : ""}`
      : `- ${kind} ${fix2(q.price)}${arrow ? ` (${arrow}, ${fmtPct(q.change_pct)})` : ""}${when ? `, ${when}` : ""}`);
  }
  if (candles.length >= 2) {
    const first = candles[0].close;
    const last = candles[candles.length - 1].close;
    const hi = Math.max(...candles.map((c) => c.high));
    const lo = Math.min(...candles.map((c) => c.low));
    const ret = first > 0 ? ((last / first - 1) * 100) : null;
    out.push(zh
      ? `- 近 ${days} 天：${fmtPct(ret)}，區間 ${fix2(lo)}–${fix2(hi)}（${candles.length} 個交易日）`
      : `- Last ${days} days: ${fmtPct(ret)}, range ${fix2(lo)}–${fix2(hi)} (${candles.length} trading days)`);
  }
  if (out.length === 1) out.push(zh ? "- （沒有股價資料）" : "- (no price data)");
  return out;
}

function sentimentRow(name: string, a: SentimentAggregate): string {
  const d = a.distribution;
  return `| ${name} | ${a.article_count} | ${fmtScore(a.average_score)} | ${d.bullish} / ${d.neutral} / ${d.bearish} |`;
}

function sentimentSection(r: Research, lang: Lang): string[] {
  const zh = lang === "zh";
  const s = r.sentiment;
  const days = Math.round(s.window_hours / 24);
  return [
    zh ? `## 新聞情緒（近 ${days} 天）` : `## News sentiment (last ${days} days)`,
    zh
      ? `整體 ${fmtScore(s.overall.average_score)}，${sentimentWord(s.overall.average_score, lang)}。`
      : `Overall ${fmtScore(s.overall.average_score)}, ${sentimentWord(s.overall.average_score, lang)}.`,
    "",
    zh ? "| 來源 | 篇數 | 平均分數 | 偏多 / 中性 / 偏空 |" : "| Sources | Articles | Avg score | Bullish / neutral / bearish |",
    "|---|---:|---:|---|",
    sentimentRow(zh ? "全部" : "All", s.overall),
    sentimentRow(zh ? "英文來源" : "English sources", s.english),
    sentimentRow(zh ? "中文來源" : "Chinese sources", s.chinese),
  ];
}

function revenueSection(r: Research, lang: Lang): string[] {
  const zh = lang === "zh";
  const rev = r.revenue;
  if (!rev || !rev.momentum) {
    return [zh ? "## 月營收" : "## Monthly revenue",
      zh ? "目前沒有這檔股票的月營收資料（ETF、上櫃股票第一階段尚未支援）。"
         : "No monthly revenue on file for this stock (ETFs and TPEx stocks aren't covered yet)."];
  }
  const m = rev.momentum;
  const out = [zh ? "## 月營收（單位：千元）" : "## Monthly revenue (thousand TWD)"];
  out.push(zh
    ? `最新 ${m.latest_month}：${fmtInt(m.revenue)} 千元（${fmtRevenue(m.revenue, lang)}），年增 ${fmtPct(m.yoy_pct)}，月增 ${fmtPct(m.mom_pct)}，今年累計年增 ${fmtPct(m.ytd_yoy_pct)}。`
    : `Latest ${m.latest_month}: ${fmtInt(m.revenue)} thousand TWD (${fmtRevenue(m.revenue, lang)}), YoY ${fmtPct(m.yoy_pct)}, MoM ${fmtPct(m.mom_pct)}, year-to-date YoY ${fmtPct(m.ytd_yoy_pct)}.`);
  const trend: string[] = [];
  trend.push(m.trend_basis === "3m_avg_yoy"
    ? (zh ? `近 3 個月平均年增 ${fmtPct(m.trend_yoy_pct)}` : `3-month average YoY ${fmtPct(m.trend_yoy_pct)}`)
    : (zh ? `今年累計年增 ${fmtPct(m.trend_yoy_pct)}（連續月份不足 3 個，以累計代替）` : `year-to-date YoY ${fmtPct(m.trend_yoy_pct)} (fewer than 3 consecutive months stored)`));
  if (m.consecutive_yoy_growth > 0) trend.push(zh ? `連續 ${m.consecutive_yoy_growth} 個月年增` : `${m.consecutive_yoy_growth} straight months of YoY growth`);
  if (m.consecutive_yoy_decline > 0) trend.push(zh ? `連續 ${m.consecutive_yoy_decline} 個月年減` : `${m.consecutive_yoy_decline} straight months of YoY decline`);
  if (m.is_12m_high) trend.push(zh ? "最新月營收為近 12 個月新高" : "latest month is a 12-month high");
  out.push(zh ? `趨勢：${trend.join("；")}。` : `Trend: ${trend.join("; ")}.`);
  if (m.company_note) out.push(zh ? `公司說明：${m.company_note}` : `Company note: ${m.company_note}`);
  out.push("");
  out.push(zh ? "| 月份 | 營收（千元） | 年增 | 月增 | 累計年增 |" : "| Month | Revenue (k TWD) | YoY | MoM | YTD YoY |");
  out.push("|---|---:|---:|---:|---:|");
  for (const h of rev.history) {
    out.push(`| ${h.month} | ${fmtInt(h.revenue)} | ${fmtPct(h.yoy_pct)} | ${fmtPct(h.mom_pct)} | ${fmtPct(h.ytd_yoy_pct)} |`);
  }
  return out;
}

function divergenceSection(r: Research, lang: Lang): string[] {
  const d = r.divergence;
  if (!d) return [];
  const zh = lang === "zh";
  return [
    zh ? "## 新聞情緒 vs 營收" : "## Sentiment vs revenue",
    zh ? `標籤：**${d.label}**，${d.explanation_zh}` : `Label: **${d.label}**: ${d.explanation_en}`,
    zh
      ? "判斷規則：平均情緒 ≥ +0.30 為偏多、≤ -0.30 為偏空；營收趨勢 ≥ +5% 為成長、≤ -5% 為衰退；評分新聞少於 3 篇不判斷。這是描述性標籤，尚未用股價報酬驗證，不是買賣訊號。"
      : "Rules: average sentiment ≥ +0.30 is bullish, ≤ -0.30 bearish; revenue trend ≥ +5% is up, ≤ -5% down; fewer than 3 scored articles means no call. Descriptive only, not validated against returns, not a trade signal.",
  ];
}

function headlineSection(r: Research, lang: Lang): string[] {
  const zh = lang === "zh";
  if (!r.headlines.length) return [];
  const out = [zh ? "## 最新評分新聞" : "## Latest scored headlines"];
  r.headlines.forEach((h, i) => {
    const meta = [publisher(h.source), shortDate(h.published, lang)].filter(Boolean).join(", ");
    out.push(`${i + 1}. [${fmtScore(h.score)}] [${h.title.replace(/[[\]]/g, "")}](${h.url})${meta ? ` (${meta})` : ""}`);
    if (h.rationale) out.push(zh ? `   AI 評分理由：${h.rationale}` : `   Scoring rationale: ${h.rationale}`);
  });
  return out;
}

function askSection(lang: Lang): string[] {
  return lang === "zh"
    ? [
        "## 請協助我",
        "1. 根據以上資料，摘要這檔股票的基本面（營收）與消息面（新聞情緒），兩者是否一致？",
        "2. 列出 3 個值得追蹤的風險與 3 個可能的催化劑，並標明根據哪一筆資料。",
        "3. 指出資料缺口，以及我需要自己查證的地方（例如財報、法說會、三大法人籌碼）。",
        "請不要給買賣建議；資料以外的推論請明確標示為推論。",
      ]
    : [
        "## What I need",
        "1. Summarize the fundamentals (revenue) and the news flow (sentiment). Do they agree?",
        "2. List 3 risks and 3 possible catalysts worth tracking, citing the data point behind each.",
        "3. Point out gaps in this data and what I should verify myself (filings, earnings calls, institutional flows).",
        "No buy/sell advice; label anything beyond the data as inference.",
      ];
}

// ---------------------------------------------------------------------------
// Public
// ---------------------------------------------------------------------------
export function buildBrief(input: BriefInput): string {
  const { research: r, lang } = input;
  const zh = lang === "zh";
  const now = (input.now ?? new Date()).toLocaleString(zh ? "zh-TW" : "en-US", { ...TPE, hour12: false });
  const name = input.displayName ?? r.company_name;
  const title = !name ? r.symbol : zh ? `${name}（${r.symbol}）` : `${name} (${r.symbol})`;

  const tw = r.market === "tw";
  const defs = zh
    ? ["新聞情緒由 Claude 逐篇評分，-1 為強烈偏空、+1 為強烈偏多",
       ...(tw ? ["月營收來自證交所（較早月份由 FinMind 補齊）", "股價為日收盤"] : [])].join("；")
    : ["News sentiment is scored per article by Claude, from -1 (strongly bearish) to +1 (strongly bullish)",
       ...(tw ? ["monthly revenue from TWSE (older months backfilled from FinMind)", "prices are daily closes"] : [])].join("; ");

  const sections: string[][] = [
    [
      zh ? `# ${title}研究資料` : `# ${title} research data`,
      zh
        ? `> 產生時間：${now}（台北）｜來源：Stock News Hub`
        : `> Generated ${now} (Taipei time) | Source: Stock News Hub`,
      `> ${defs}${zh ? "。" : "."}`,
    ],
    priceSection(input.quote, input.candles, input.rangeDays, lang),
    sentimentSection(r, lang),
  ];
  if (tw) sections.push(revenueSection(r, lang));
  const div = divergenceSection(r, lang);
  if (div.length) sections.push(div);
  const heads = headlineSection(r, lang);
  if (heads.length) sections.push(heads);
  sections.push(askSection(lang));
  return sections.map((s) => s.join("\n")).join("\n\n") + "\n";
}
