<script setup lang="ts">
/**
 * Research panel on the ticker page: news sentiment (all / English /
 * Chinese), Taiwan monthly revenue momentum, the sentiment-vs-revenue label,
 * and "copy for Gemini", which puts a self-describing Markdown brief on
 * the clipboard.
 */
import { computed, ref, watch } from "vue";
import type { Candle, DivergenceLabel, Quote, Research, SentimentAggregate } from "@/types";
import { useUiStore } from "@/stores/ui";
import { buildBrief, fmtPct, fmtRevenue, fmtScore, sentimentWord } from "@/lib/brief";

const props = defineProps<{
  research: Research | undefined;
  loading?: boolean;
  error?: string | null;
  hours: number;
  quote?: Quote;
  candles: Candle[];
  rangeDays: number;
  displayName: string | null;
}>();
const emit = defineEmits<{ (e: "update:hours", hours: number): void }>();

const ui = useUiStore();
const zh = computed(() => ui.lang === "zh");

const WINDOWS = [72, 168, 720];
const winLabel = (h: number) => (zh.value ? `${h / 24} 天` : `${h / 24}d`);

// ---- sentiment ----
const s = computed(() => props.research?.sentiment);
function toneClass(x: number | null | undefined) {
  if (x == null) return "text-ink-faint";
  if (x >= 0.3) return "text-emerald-400";
  if (x <= -0.3) return "text-rose-400";
  return "text-ink-mid";
}
function barParts(a: SentimentAggregate) {
  const n = a.article_count || 1;
  const d = a.distribution;
  return [
    { cls: "bg-emerald-500", w: (d.bullish / n) * 100 },
    { cls: "bg-slate-500", w: (d.neutral / n) * 100 },
    { cls: "bg-rose-500", w: (d.bearish / n) * 100 },
  ];
}
const langRows = computed(() =>
  s.value
    ? [
        { name: zh.value ? "英文來源" : "English", a: s.value.english },
        { name: zh.value ? "中文來源" : "Chinese", a: s.value.chinese },
      ]
    : []
);
/** EN vs ZH gap, only when both sides have enough articles to mean anything. */
const langGap = computed(() => {
  const e = s.value?.english, c = s.value?.chinese;
  if (!e || !c || e.average_score == null || c.average_score == null) return null;
  if (e.article_count < 3 || c.article_count < 3) return null;
  return c.average_score - e.average_score;
});

// ---- revenue ----
const isTw = computed(() => props.research?.market === "tw");
const rev = computed(() => props.research?.revenue ?? null);
const mom = computed(() => rev.value?.momentum ?? null);
const showTable = ref(false);

// ---- divergence ----
const DIV_TEXT: Record<DivergenceLabel, [string, string, string]> = {
  //                         zh             en                     badge colour
  hype_warning:              ["消息面過熱？", "Hype warning",        "bg-amber-500/20 text-amber-300"],
  possibly_overlooked:       ["可能被忽略",   "Possibly overlooked", "bg-sky-500/20 text-sky-300"],
  aligned:                   ["方向一致",     "Aligned",             "bg-surface-2 text-ink-mid"],
  no_clear_signal:           ["無明顯訊號",   "No clear signal",     "bg-surface-2 text-ink-low"],
  insufficient_news:         ["新聞不足",     "Not enough news",     "bg-surface-2 text-ink-faint"],
  insufficient_revenue_data: ["無營收資料",   "No revenue data",     "bg-surface-2 text-ink-faint"],
};
const div = computed(() => props.research?.divergence ?? null);
const STATE_ZH: Record<string, string> = {
  bullish: "偏多", neutral: "中性", bearish: "偏空", up: "成長", flat: "持平", down: "衰退",
};
const stateText = (x: string | null) => (x == null ? "—" : zh.value ? STATE_ZH[x] ?? x : x);

// ---- copy for Gemini ----
const copyState = ref<"idle" | "ok" | "err">("idle");
const fallbackText = ref("");
let resetTimer: ReturnType<typeof setTimeout> | undefined;

async function copyBrief() {
  if (!props.research) return;
  const text = buildBrief({
    research: props.research,
    quote: props.quote,
    candles: props.candles,
    rangeDays: props.rangeDays,
    displayName: props.displayName,
    lang: ui.lang,
  });
  try {
    await navigator.clipboard.writeText(text);
    copyState.value = "ok";
    fallbackText.value = "";
  } catch {
    // Clipboard blocked (permissions / old browser): show the text instead
    copyState.value = "err";
    fallbackText.value = text;
  }
  clearTimeout(resetTimer);
  resetTimer = setTimeout(() => { if (copyState.value === "ok") copyState.value = "idle"; }, 4000);
}

watch(() => props.research?.symbol, () => {
  copyState.value = "idle";
  fallbackText.value = "";
  showTable.value = false;
});
</script>

<template>
  <section class="mb-6">
    <!-- Toolbar -->
    <div class="flex flex-wrap items-center gap-2 mb-2">
      <h3 class="text-sm font-semibold text-ink-low uppercase tracking-wider">
        {{ zh ? "研究摘要" : "Research" }}
      </h3>
      <div class="flex items-center gap-1 text-xs ml-1">
        <button
          v-for="h in WINDOWS"
          :key="h"
          class="px-2 py-1 rounded transition-colors"
          :class="hours === h ? 'bg-brand text-white' : 'text-ink-low hover:bg-surface-2'"
          @click="emit('update:hours', h)"
        >{{ winLabel(h) }}</button>
      </div>
      <div class="ml-auto flex items-center gap-2">
        <a
          v-if="copyState === 'ok'"
          href="https://gemini.google.com/app"
          target="_blank"
          rel="noopener noreferrer"
          class="text-xs text-brand-subtle hover:underline"
        >{{ zh ? "開啟 Gemini ↗" : "Open Gemini ↗" }}</a>
        <button
          class="text-xs px-3 py-1.5 rounded-md bg-brand hover:bg-brand-dark text-white disabled:bg-surface-2 disabled:text-ink-faint"
          :disabled="!research"
          :title="zh ? '把這頁的資料整理成 Markdown，貼到 Gemini 分析' : 'Copy this page as a Markdown brief for Gemini'"
          @click="copyBrief"
        >
          {{ copyState === "ok" ? (zh ? "已複製 ✓" : "Copied ✓") : (zh ? "複製給 Gemini" : "Copy for Gemini") }}
        </button>
      </div>
    </div>

    <div v-if="copyState === 'err'" class="mb-3">
      <div class="text-xs text-rose-400 mb-1">
        {{ zh ? "瀏覽器擋住了剪貼簿，請手動全選複製：" : "Clipboard blocked. Select all and copy:" }}
      </div>
      <textarea
        readonly
        :value="fallbackText"
        class="w-full h-40 text-xs font-mono bg-surface-0 border border-surface-border rounded p-2 text-ink-mid"
        @focus="($event.target as HTMLTextAreaElement).select()"
      />
    </div>

    <div v-if="error && !research" class="bg-surface-1 border border-surface-border rounded-xl p-4 text-sm text-rose-400">
      {{ zh ? "讀取研究資料失敗：" : "Failed to load research: " }}{{ error }}
    </div>
    <div v-else-if="loading && !research" class="bg-surface-1 border border-surface-border rounded-xl p-4 text-sm text-ink-low">
      {{ zh ? "讀取研究資料中…" : "Loading research…" }}
    </div>

    <template v-else-if="research && s">
      <div class="grid gap-3 sm:grid-cols-2">
        <!-- Sentiment -->
        <div class="bg-surface-1 border border-surface-border rounded-xl p-4">
          <div class="text-xs text-ink-faint mb-1">
            {{ zh ? `新聞情緒 · 近 ${s.window_hours / 24} 天 · ${s.overall.article_count} 篇` : `News sentiment · ${s.window_hours / 24}d · ${s.overall.article_count} articles` }}
          </div>
          <div class="flex items-baseline gap-2 mb-2">
            <span class="text-2xl font-semibold" :class="toneClass(s.overall.average_score)">
              {{ fmtScore(s.overall.average_score) }}
            </span>
            <span class="text-sm" :class="toneClass(s.overall.average_score)">
              {{ sentimentWord(s.overall.average_score, ui.lang) }}
            </span>
          </div>
          <div v-if="s.overall.article_count" class="flex h-1.5 rounded overflow-hidden mb-1">
            <div v-for="(p, i) in barParts(s.overall)" :key="i" :class="p.cls" :style="{ width: `${p.w}%` }" />
          </div>
          <div v-if="s.overall.article_count" class="text-[11px] text-ink-faint mb-3">
            {{ zh ? "偏多" : "Bull" }} {{ s.overall.distribution.bullish }} ·
            {{ zh ? "中性" : "Neutral" }} {{ s.overall.distribution.neutral }} ·
            {{ zh ? "偏空" : "Bear" }} {{ s.overall.distribution.bearish }}
          </div>
          <div class="space-y-1 text-xs">
            <div v-for="row in langRows" :key="row.name" class="flex items-center gap-2">
              <span class="text-ink-low w-16">{{ row.name }}</span>
              <span class="font-medium" :class="toneClass(row.a.average_score)">{{ fmtScore(row.a.average_score) }}</span>
              <span class="text-ink-faint ml-auto">{{ row.a.article_count }} {{ zh ? "篇" : "art." }}</span>
            </div>
          </div>
          <div v-if="langGap != null" class="mt-2 text-[11px] text-ink-faint">
            {{ zh ? `中文 − 英文 = ${fmtScore(langGap)}` : `Chinese − English = ${fmtScore(langGap)}` }}
            <span v-if="Math.abs(langGap) >= 0.3" class="text-amber-300">
              {{ zh ? "（中英文看法分歧明顯）" : "(notable split)" }}
            </span>
          </div>
          <div v-if="s.overall.article_count === 0" class="text-xs text-ink-faint">
            {{ zh ? "這段期間還沒有評過分的新聞。剛加入的股票，分數會在下一輪更新補上。" : "No scored articles in this window yet. Newly added stocks get scores with the next update." }}
          </div>
        </div>

        <!-- Revenue (Taiwan) -->
        <div v-if="isTw" class="bg-surface-1 border border-surface-border rounded-xl p-4">
          <template v-if="mom">
            <div class="text-xs text-ink-faint mb-1">
              {{ zh ? `月營收 · ${mom.latest_month}` : `Monthly revenue · ${mom.latest_month}` }}
              · {{ fmtRevenue(mom.revenue, ui.lang) }}
            </div>
            <div class="flex items-baseline gap-2 mb-2">
              <span class="text-2xl font-semibold text-ink-high">{{ fmtPct(mom.yoy_pct) }}</span>
              <span class="text-sm text-ink-low">{{ zh ? "年增" : "YoY" }}</span>
            </div>
            <div class="grid grid-cols-3 gap-2 text-xs mb-2">
              <div>
                <div class="text-ink-faint">{{ zh ? "月增" : "MoM" }}</div>
                <div class="text-ink-mid font-medium">{{ fmtPct(mom.mom_pct) }}</div>
              </div>
              <div>
                <div class="text-ink-faint">{{ zh ? "累計年增" : "YTD YoY" }}</div>
                <div class="text-ink-mid font-medium">{{ fmtPct(mom.ytd_yoy_pct) }}</div>
              </div>
              <div :title="mom.trend_basis === '3m_avg_yoy'
                    ? (zh ? '近 3 個月年增率平均' : 'Average of the last 3 monthly YoY figures')
                    : (zh ? '連續月份不足 3 個，以今年累計年增代替' : 'Fewer than 3 consecutive months stored: year-to-date YoY instead')">
                <div class="text-ink-faint">{{ zh ? "趨勢" : "Trend" }}{{ mom.trend_basis === "3m_avg_yoy" ? (zh ? "(3個月)" : " (3m)") : (zh ? "(累計)" : " (YTD)") }}</div>
                <div class="text-ink-mid font-medium">{{ fmtPct(mom.trend_yoy_pct) }}</div>
              </div>
            </div>
            <div class="flex flex-wrap gap-1.5 text-[11px]">
              <span v-if="mom.consecutive_yoy_growth > 0" class="px-1.5 py-0.5 rounded bg-surface-2 text-ink-mid">
                {{ zh ? `連續 ${mom.consecutive_yoy_growth} 個月年增` : `${mom.consecutive_yoy_growth} months of YoY growth` }}
              </span>
              <span v-if="mom.consecutive_yoy_decline > 0" class="px-1.5 py-0.5 rounded bg-surface-2 text-ink-mid">
                {{ zh ? `連續 ${mom.consecutive_yoy_decline} 個月年減` : `${mom.consecutive_yoy_decline} months of YoY decline` }}
              </span>
              <span v-if="mom.is_12m_high" class="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">
                {{ zh ? "12 個月新高" : "12-month high" }}
              </span>
              <span class="px-1.5 py-0.5 text-ink-faint">
                {{ zh ? `資料 ${mom.history_months} 個月` : `${mom.history_months} months on file` }}
              </span>
            </div>
            <p v-if="mom.company_note" class="mt-2 text-[11px] text-ink-low leading-relaxed line-clamp-3" :title="mom.company_note">
              {{ zh ? "公司說明：" : "Company note: " }}{{ mom.company_note }}
            </p>
          </template>
          <div v-else class="text-xs text-ink-faint">
            {{ zh ? "目前沒有這檔股票的月營收資料（ETF、上櫃股票第一階段尚未支援）。" : "No monthly revenue on file (ETFs and TPEx stocks aren't covered yet)." }}
          </div>
        </div>

        <!-- US: no fundamentals yet -->
        <div v-else class="bg-surface-1 border border-surface-border rounded-xl p-4 text-xs text-ink-faint">
          {{ zh ? "美股財報資料（SEC EDGAR）會在下一階段加入。" : "US fundamentals (SEC EDGAR) are coming in the next phase." }}
        </div>
      </div>

      <!-- Divergence -->
      <div v-if="div" class="mt-3 bg-surface-1 border border-surface-border rounded-xl p-4">
        <div class="flex flex-wrap items-center gap-2 mb-1">
          <span class="text-xs text-ink-faint">{{ zh ? "情緒 vs 營收" : "Sentiment vs revenue" }}</span>
          <span class="text-xs px-2 py-0.5 rounded-full font-medium" :class="DIV_TEXT[div.label][2]">
            {{ zh ? DIV_TEXT[div.label][0] : DIV_TEXT[div.label][1] }}
          </span>
          <span class="text-[11px] text-ink-faint ml-auto">
            {{ zh ? "情緒" : "Sentiment" }} {{ stateText(div.sentiment_state) }} ·
            {{ zh ? "營收" : "Revenue" }} {{ stateText(div.revenue_state) }}
          </span>
        </div>
        <p class="text-sm text-ink-mid">{{ zh ? div.explanation_zh : div.explanation_en }}</p>
        <p class="mt-1 text-[11px] text-ink-faint leading-relaxed">
          {{ zh
            ? "規則：平均情緒 ≥ +0.30 偏多、≤ −0.30 偏空；營收趨勢 ≥ +5% 成長、≤ −5% 衰退；評分新聞少於 3 篇不判斷。描述性標籤，尚未用股價報酬驗證，不是買賣訊號。"
            : "Rules: sentiment ≥ +0.30 bullish, ≤ −0.30 bearish; revenue trend ≥ +5% up, ≤ −5% down; fewer than 3 scored articles means no call. Descriptive, not validated against returns, not a trade signal." }}
        </p>
      </div>

      <!-- Revenue history table -->
      <div v-if="rev && rev.history.length" class="mt-3">
        <button class="text-xs text-ink-low hover:text-ink-high" @click="showTable = !showTable">
          {{ showTable ? "▾" : "▸" }}
          {{ zh ? `月營收明細（${rev.history.length} 個月）` : `Revenue by month (${rev.history.length})` }}
        </button>
        <div v-if="showTable" class="mt-2 overflow-x-auto bg-surface-1 border border-surface-border rounded-xl">
          <table class="w-full text-xs">
            <thead class="text-ink-faint">
              <tr class="border-b border-surface-border">
                <th class="text-left font-normal px-3 py-2">{{ zh ? "月份" : "Month" }}</th>
                <th class="text-right font-normal px-3 py-2">{{ zh ? "營收" : "Revenue" }}</th>
                <th class="text-right font-normal px-3 py-2">{{ zh ? "年增" : "YoY" }}</th>
                <th class="text-right font-normal px-3 py-2">{{ zh ? "月增" : "MoM" }}</th>
                <th class="text-right font-normal px-3 py-2">{{ zh ? "累計年增" : "YTD YoY" }}</th>
              </tr>
            </thead>
            <tbody class="text-ink-mid">
              <tr v-for="h in rev.history" :key="h.month" class="border-b border-surface-border last:border-0">
                <td class="px-3 py-1.5">{{ h.month }}</td>
                <td class="px-3 py-1.5 text-right">{{ fmtRevenue(h.revenue, ui.lang) }}</td>
                <td class="px-3 py-1.5 text-right">{{ fmtPct(h.yoy_pct) }}</td>
                <td class="px-3 py-1.5 text-right">{{ fmtPct(h.mom_pct) }}</td>
                <td class="px-3 py-1.5 text-right">{{ fmtPct(h.ytd_yoy_pct) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.line-clamp-3 {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
