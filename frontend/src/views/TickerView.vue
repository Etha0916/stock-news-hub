<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, RouterLink } from "vue-router";
import type { Article, ArticlesPayload } from "@/types";
import { TW_CODE_RE } from "@/types";
import { apiGet } from "@/composables/useApi";
import { useNewsStore } from "@/stores/news";
import { useUiStore } from "@/stores/ui";
import { useQuoteStore } from "@/stores/quote";
import { useResearchStore } from "@/stores/research";
import { useWatchlistStore, normalizeSymbol } from "@/stores/watchlist";
import QuoteHeader from "@/components/QuoteHeader.vue";
import PriceChart from "@/components/PriceChart.vue";
import ResearchPanel from "@/components/ResearchPanel.vue";
import ArticleCard from "@/components/ArticleCard.vue";

const route = useRoute();
const news = useNewsStore();
const ui = useUiStore();
const quoteStore = useQuoteStore();
const researchStore = useResearchStore();
const watchlist = useWatchlistStore();

// "2330.TW" → "2330"; article labels are the code itself, or the lowercase US symbol
const symbol = computed(() => normalizeSymbol(route.params.symbol as string));
const themeKey = computed(() => symbol.value.toLowerCase());
const isTw = computed(() => TW_CODE_RE.test(symbol.value));

const days = ref(90);
const dayOptions = [7, 30, 90, 180, 365];
const hours = ref(168); // research window

const research = computed(() => researchStore.get(symbol.value, hours.value));
const displayName = computed(
  () => research.value?.company_name ?? watchlist.displayName(symbol.value)
);

const themeName = computed(() => {
  if (isTw.value && displayName.value) return displayName.value;
  const t = news.themes[themeKey.value];
  if (t) return ui.lang === "zh" ? t.label_zh : t.label_en;
  return displayName.value ?? symbol.value;
});

// Articles: this ticker's own query (so niche tickers aren't crowded out of
// the sitewide newest-500), merged with live arrivals from the shared store.
const ownArticles = ref<Article[]>([]);
async function loadOwnArticles() {
  const key = themeKey.value;
  try {
    const res = await apiGet<ArticlesPayload>(
      `/api/articles?themes=${encodeURIComponent(key)}&days=14&limit=100`
    );
    if (key === themeKey.value) ownArticles.value = res.articles ?? [];
  } catch {
    // fall back to the sitewide list below
  }
}
const ts = (a: Article) => (a.published ? Date.parse(a.published) || 0 : 0);
const tickerArticles = computed(() => {
  const byId = new Map<number, Article>();
  for (const a of ownArticles.value) byId.set(a.id, a);
  for (const a of news.articles) {
    if (a.labels.includes(themeKey.value)) byId.set(a.id, a);
  }
  return [...byId.values()].sort((a, b) => ts(b) - ts(a));
});

const quote = computed(() => quoteStore.quotes[symbol.value]);
const candles = computed(() => quoteStore.candles[symbol.value] ?? []);

// ---- watch / unwatch ----
const watched = computed(() => watchlist.isWatched(symbol.value));
const watchBusy = ref(false);
const watchErr = ref<string | null>(null);
async function toggleWatch() {
  watchErr.value = null;
  if (watched.value) {
    watchlist.remove(symbol.value);
    return;
  }
  if (news.themes[themeKey.value]) {
    watchlist.addLocal(symbol.value); // preset: its feeds already exist
    return;
  }
  watchBusy.value = true;
  const res = await watchlist.add(symbol.value); // custom: register for news
  watchBusy.value = false;
  if (!res.ok) watchErr.value = res.error ?? "error";
}

async function loadAll() {
  if (news.articles.length === 0) news.fetchAll();
  ownArticles.value = [];
  watchErr.value = null;
  loadOwnArticles();
  researchStore.fetchResearch(symbol.value, hours.value);
  await Promise.all([
    quoteStore.fetchQuote(symbol.value),
    quoteStore.fetchCandles(symbol.value, days.value),
  ]);
}

onMounted(loadAll);

watch(symbol, loadAll);
watch(days, () => quoteStore.fetchCandles(symbol.value, days.value));
watch(hours, (h) => {
  if (!researchStore.get(symbol.value, h)) researchStore.fetchResearch(symbol.value, h);
});
</script>

<template>
  <div class="max-w-4xl mx-auto px-4 sm:px-6 py-4 sm:py-6">
    <!-- Breadcrumb / nav -->
    <div class="flex items-center text-xs text-ink-low mb-3">
      <RouterLink to="/" class="hover:text-ink-high">
        ← {{ ui.lang === "zh" ? "回首頁" : "Home" }}
      </RouterLink>
      <span class="ml-auto text-ink-faint">
        {{ tickerArticles.length }}
        {{ ui.lang === "zh" ? "篇相關新聞" : "related articles" }}
      </span>
    </div>

    <!-- Header: symbol + name + watch -->
    <div class="mb-4 flex flex-wrap items-baseline gap-3">
      <h2 class="text-2xl font-bold text-ink-high">{{ symbol }}</h2>
      <span v-if="themeName !== symbol" class="text-ink-low">{{ themeName }}</span>
      <span v-if="isTw" class="text-[11px] px-1.5 rounded bg-surface-2 text-ink-faint">
        {{ ui.lang === "zh" ? "台股" : "Taiwan" }}
      </span>
      <button
        class="ml-auto text-xs px-2.5 py-1 rounded-md border transition-colors"
        :class="watched
          ? 'border-amber-400/40 text-amber-300 hover:bg-surface-2'
          : 'border-surface-border text-ink-low hover:text-ink-high hover:bg-surface-2'"
        :disabled="watchBusy"
        @click="toggleWatch"
      >
        {{ watchBusy
          ? (ui.lang === "zh" ? "加入中…" : "Adding…")
          : watched
            ? (ui.lang === "zh" ? "★ 已關注" : "★ Watching")
            : (ui.lang === "zh" ? "☆ 加入關注" : "☆ Watch") }}
      </button>
    </div>
    <div v-if="watchErr" class="-mt-3 mb-3 text-xs text-rose-400 text-right">
      {{ ui.lang === "zh" ? "加入失敗：" : "Couldn't add: " }}{{ watchErr }}
    </div>

    <!-- Quote -->
    <QuoteHeader
      :quote="quote"
      :loading="quoteStore.isLoadingQuote(symbol)"
      :error="quoteStore.quoteError(symbol)"
      class="mb-3"
    />

    <!-- Range selector + chart -->
    <div class="flex items-center gap-1 mb-2 text-xs">
      <span class="text-ink-faint mr-1">
        {{ ui.lang === "zh" ? "區間" : "Range" }}:
      </span>
      <button
        v-for="d in dayOptions"
        :key="d"
        class="px-2 py-1 rounded transition-colors"
        :class="
          days === d
            ? 'bg-brand text-white'
            : 'text-ink-low hover:bg-surface-2'
        "
        @click="days = d"
      >
        {{ d < 30 ? `${d}d` : d < 365 ? `${d / 30 | 0}M` : `${d / 365}Y` }}
      </button>
    </div>

    <PriceChart
      :candles="candles"
      :loading="quoteStore.isLoadingCandles(symbol)"
      :error="quoteStore.candleError(symbol)"
      :tw-colors="isTw"
      class="mb-6"
    />

    <!-- Research: sentiment, revenue, divergence, copy for Gemini -->
    <ResearchPanel
      v-model:hours="hours"
      :research="research"
      :loading="researchStore.isLoading(symbol, hours)"
      :error="researchStore.error(symbol, hours)"
      :quote="quote"
      :candles="candles"
      :range-days="days"
      :display-name="displayName"
    />

    <!-- News list -->
    <h3 class="text-sm font-semibold text-ink-low uppercase tracking-wider mb-3">
      {{ ui.lang === "zh" ? "相關新聞" : "Related news" }}
    </h3>

    <div
      v-if="news.loading && tickerArticles.length === 0"
      class="text-center py-12 text-ink-low text-sm"
    >
      {{ ui.lang === "zh" ? "載入中…" : "Loading…" }}
    </div>
    <div
      v-else-if="tickerArticles.length === 0"
      class="text-center py-12 text-ink-low text-sm"
    >
      {{
        ui.lang === "zh"
          ? `近 14 天沒有 ${symbol} 相關新聞`
          : `No ${symbol} news in last 14 days`
      }}
    </div>
    <div v-else class="space-y-3">
      <ArticleCard
        v-for="article in tickerArticles"
        :key="article.id"
        :article="article"
      />
    </div>
  </div>
</template>
