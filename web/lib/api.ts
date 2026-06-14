// 若設了 NEXT_PUBLIC_API_BASE 就直接打 FastAPI（避開 Next dev proxy 的 socket hang up），
// 否則走 next.config rewrites 代理。長請求如 /api/run 強烈建議走直連。
const BASE = process.env.NEXT_PUBLIC_API_BASE || "";

export type Strategy = {
  id: string;
  name: string;
  description?: string;
  source?: "default" | "manual" | "ai";
  created_at?: string;
  updated_at?: string;
  params: Record<string, any>;
};

export type RunResult = {
  strategy: { id: string; name: string };
  market: { bullish: boolean; close: number | null; ma20: number | null; note: string };
  downgraded: number;
  summary: { total: number; buy: number; watch: number; skip: number; error: number };
  results: any[];
};

export type Factor = {
  name: string;
  school: string;
  description?: string;
  required_data?: string[];
};

export type RegimeResult = {
  regime: "bull" | "sideways" | "bear";
  as_of?: string;
  error?: string;
};

export type ResearchJob = {
  job_id: string;
  status: "pending" | "running" | "done" | "failed";
  stock_ids?: string[];
  as_of?: string;
  result?: any;
  error?: string;
};

export type PerformanceResult = {
  records: any[];
  summary: Record<string, any>;
  error?: string;
};

async function jfetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = "";
    try { detail = (await res.json()).detail || ""; } catch {}
    throw new Error(detail || `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listStrategies: () => jfetch<{ strategies: Strategy[] }>("/api/strategies"),
  getDefaults: () => jfetch<{ params: Record<string, any> }>("/api/strategies/defaults"),
  getStrategy: (id: string) => jfetch<Strategy>(`/api/strategies/${id}`),
  saveStrategy: (s: Partial<Strategy>) =>
    jfetch<Strategy>("/api/strategies", { method: "POST", body: JSON.stringify(s) }),
  deleteStrategy: (id: string) =>
    jfetch<{ ok: boolean }>(`/api/strategies/${id}`, { method: "DELETE" }),
  generateAI: (prompt: string, name?: string) =>
    jfetch<Strategy>("/api/strategies/generate", {
      method: "POST",
      body: JSON.stringify({ prompt, name }),
    }),
  getMarket: () => jfetch<any>("/api/market"),
  getWatchlist: () => jfetch<{ items: any[]; error?: string }>("/api/watchlist"),
  run: (strategy_id: string, limit?: number) =>
    jfetch<RunResult>("/api/run", {
      method: "POST",
      body: JSON.stringify({ strategy_id, limit }),
    }),
  // V2 endpoints
  getFactors: (school?: string) =>
    jfetch<{ factors: Factor[] }>(`/api/factors${school ? `?school=${school}` : ""}`),
  getRegime: () => jfetch<RegimeResult>("/api/regime"),
  getSignalsLatest: () => jfetch<RunResult & { note?: string }>("/api/signals/latest"),
  triggerResearch: (stock_ids: string[], as_of?: string, output_path?: string) =>
    jfetch<ResearchJob>("/api/research", {
      method: "POST",
      body: JSON.stringify({ stock_ids, as_of, output_path }),
    }),
  getResearchStatus: (job_id: string) =>
    jfetch<ResearchJob>(`/api/research/status/${job_id}`),
  getPerformance: () => jfetch<PerformanceResult>("/api/performance"),
};
