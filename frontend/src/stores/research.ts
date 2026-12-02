/**
 * Research store — /api/research/:ticker per (symbol, window).
 * In-memory for the session; the API response is edge-cached for 5 min.
 */
import { defineStore } from "pinia";
import { ref } from "vue";
import type { Research } from "@/types";
import { apiGet } from "@/composables/useApi";

const key = (sym: string, hours: number) => `${sym.toUpperCase()}:${hours}`;

export const useResearchStore = defineStore("research", () => {
  const data = ref<Record<string, Research>>({});
  const loading = ref<Record<string, boolean>>({});
  const errors = ref<Record<string, string | null>>({});

  async function fetchResearch(symbol: string, hours = 168) {
    const k = key(symbol, hours);
    if (loading.value[k]) return;
    loading.value = { ...loading.value, [k]: true };
    errors.value = { ...errors.value, [k]: null };
    try {
      const res = await apiGet<Research>(
        `/api/research/${encodeURIComponent(symbol.toUpperCase())}?hours=${hours}`
      );
      data.value = { ...data.value, [k]: res };
    } catch (e) {
      errors.value = { ...errors.value, [k]: e instanceof Error ? e.message : "Unknown error" };
    } finally {
      loading.value = { ...loading.value, [k]: false };
    }
  }

  const get = (sym: string, hours: number) => data.value[key(sym, hours)];
  const isLoading = (sym: string, hours: number) => !!loading.value[key(sym, hours)];
  const error = (sym: string, hours: number) => errors.value[key(sym, hours)] ?? null;

  return { data, fetchResearch, get, isLoading, error };
});
