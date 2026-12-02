/**
 * Watchlist store — user's personal list of ticker symbols.
 *
 * Persistence: localStorage now; Phase 6 migrates to server-side per-user.
 *
 * Two kinds of tickers can live here:
 *   1. PRESET tickers (already in config.py THEMES, e.g. NVDA, AAPL).
 *      These work immediately — articles for them are already classified.
 *   2. CUSTOM tickers: any US symbol (BABA) or Taiwan stock code (1101).
 *      The user calls add(), which POSTs to /api/watchlist/register; the
 *      backend validates (Finnhub for US; company list for Taiwan),
 *      registers globally, and inline-fetches the first batch of news so
 *      the user sees something within seconds.
 *
 * `names` keeps the company name the backend returns for Taiwan codes
 * (1101 → 台泥), so the sidebar can show "台泥 1101" instead of a bare number.
 */
import { defineStore } from "pinia";
import { ref, computed } from "vue";

interface RegisterResponse {
  ok: boolean;
  symbol?: string;
  market?: "us" | "tw";
  display_name?: string | null;
  newly_registered?: boolean;
  fresh_articles?: number;
  current_price?: number | null;
  error?: string;
  detail?: string;
}

/** US: 1-6 letters. Taiwan: 4-6 digits. */
const TICKER_RE = /^([A-Za-z]{1,6}|\d{4,6})$/;

/** "2330.tw" → "2330", " nvda " → "NVDA". */
export function normalizeSymbol(raw: string): string {
  return raw.trim().toUpperCase().replace(/\.TWO?$/, "");
}

export const useWatchlistStore = defineStore(
  "watchlist",
  () => {
    // Always uppercase
    const symbols = ref<string[]>([]);
    // Taiwan code → company name (from the register response)
    const names = ref<Record<string, string>>({});

    const symbolsSet = computed(() => new Set(symbols.value));

    function isWatched(sym: string): boolean {
      return symbolsSet.value.has(sym.toUpperCase());
    }

    function displayName(sym: string): string | null {
      return names.value[sym.toUpperCase()] ?? null;
    }

    /** Add a ticker locally without backend round-trip. Used for preset
     *  tickers (already classified) and "+ all from group" bulk adds. */
    function addLocal(sym: string): void {
      const s = sym.toUpperCase();
      if (!symbolsSet.value.has(s)) {
        symbols.value = [...symbols.value, s];
      }
    }

    function addLocalMany(syms: string[]): void {
      const next = new Set(symbolsSet.value);
      for (const s of syms) {
        if (TICKER_RE.test(s)) next.add(s.toUpperCase());
      }
      symbols.value = [...next];
    }

    /** Add a (potentially custom) ticker. Validates with backend, registers
     *  globally, returns success/error. */
    async function add(sym: string): Promise<RegisterResponse> {
      const s = normalizeSymbol(sym);
      if (!TICKER_RE.test(s)) {
        return { ok: false, error: "invalid_symbol" };
      }
      if (symbolsSet.value.has(s)) {
        return { ok: false, error: "already_added" };
      }
      try {
        const res = await fetch("/api/watchlist/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ symbol: s }),
        });
        const data: RegisterResponse = await res.json();
        if (!res.ok) {
          return { ok: false, error: data.error ?? `http_${res.status}` };
        }
        // Persist locally
        addLocal(s);
        if (data.display_name) {
          names.value = { ...names.value, [s]: data.display_name };
        }
        return {
          ok: true,
          symbol: data.symbol,
          market: data.market,
          display_name: data.display_name,
          newly_registered: data.newly_registered,
          fresh_articles: data.fresh_articles,
          current_price: data.current_price,
        };
      } catch (e) {
        return {
          ok: false,
          error: "network_error",
          detail: e instanceof Error ? e.message : String(e),
        };
      }
    }

    function remove(sym: string): void {
      const s = sym.toUpperCase();
      symbols.value = symbols.value.filter((x) => x !== s);
    }

    function clear(): void {
      symbols.value = [];
    }

    return {
      symbols,
      names,
      symbolsSet,
      isWatched,
      displayName,
      add,
      addLocal,
      addLocalMany,
      remove,
      clear,
    };
  },
  {
    persist: {
      storage: localStorage,
      serializer: {
        serialize: (state: Record<string, unknown>) =>
          JSON.stringify({ symbols: state.symbols, names: state.names }),
        deserialize: (s: string) => {
          try {
            const obj = JSON.parse(s);
            const arr = Array.isArray(obj.symbols) ? obj.symbols : [];
            const names: Record<string, string> = {};
            if (obj.names && typeof obj.names === "object") {
              for (const [k, v] of Object.entries(obj.names)) {
                if (typeof v === "string") names[k] = v;
              }
            }
            return {
              symbols: arr.filter((x: unknown) => typeof x === "string"),
              names,
            };
          } catch {
            return { symbols: [], names: {} };
          }
        },
      },
    },
  }
);
