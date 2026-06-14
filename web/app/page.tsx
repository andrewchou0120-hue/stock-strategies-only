"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Strategy, RunResult, RegimeResult } from "@/lib/api";
import { ActionBadge, SourceBadge } from "@/components/ActionBadge";

const REGIME_LABELS: Record<string, { label: string; cls: string }> = {
  bull:     { label: "多頭", cls: "bg-green-900/40 text-green-300 border-green-700/50" },
  sideways: { label: "盤整", cls: "bg-yellow-900/40 text-yellow-300 border-yellow-700/50" },
  bear:     { label: "空頭", cls: "bg-red-900/40 text-red-300 border-red-700/50" },
};

function RegimeBadge({ regime }: { regime: string }) {
  const r = REGIME_LABELS[regime] ?? { label: regime, cls: "bg-gray-700/40 text-gray-300 border-line" };
  return (
    <span className={`inline-block px-3 py-1 rounded-full border text-xs font-semibold ${r.cls}`}>
      {r.label}
    </span>
  );
}

export default function Dashboard() {
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [picked, setPicked] = useState<string>("default");
  const [market, setMarket] = useState<any>(null);
  const [regime, setRegime] = useState<RegimeResult | null>(null);
  const [watchCount, setWatchCount] = useState<number | null>(null);
  const [running, setRunning] = useState(false);
  const [run, setRun] = useState<RunResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  useEffect(() => {
    api.listStrategies().then((d) => {
      setStrategies(d.strategies);
      if (d.strategies.find((s) => s.id === "default")) setPicked("default");
      else if (d.strategies[0]) setPicked(d.strategies[0].id);
    });
    api.getMarket().then(setMarket).catch(() => setMarket(null));
    api.getRegime().then(setRegime).catch(() => setRegime(null));
    api.getWatchlist().then((w) => setWatchCount(w.items?.length ?? 0)).catch(() => setWatchCount(null));
  }, []);

  async function doRun() {
    setRunning(true);
    setError(null);
    setRun(null);
    try {
      const r = await api.run(picked);
      setRun(r);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  }

  const selected = strategies.find((s) => s.id === picked);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <p className="text-sm text-muted mt-1">選一個策略，按下執行即可掃描 watchlist。</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="card">
          <div className="text-xs text-muted">大盤狀態</div>
          {market ? (
            <>
              <div className={"text-2xl font-semibold mt-2 " + (market.bullish ? "text-buy" : "text-err")}>
                {market.bullish ? "🟢 多頭" : "🔴 空頭"}
              </div>
              <div className="text-xs text-muted mt-2 leading-relaxed">{market.note}</div>
            </>
          ) : (
            <div className="text-muted mt-2 text-sm">載入中…</div>
          )}
        </div>
        <div className="card">
          <div className="text-xs text-muted">Watchlist</div>
          <div className="text-2xl font-semibold mt-2">{watchCount ?? "—"} 檔</div>
          <div className="text-xs text-muted mt-2">來自 Google Sheet</div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">大盤 Regime</div>
          <div className="mt-2">
            {regime ? (
              <>
                <RegimeBadge regime={regime.regime} />
                {regime.as_of && (
                  <div className="text-xs text-muted mt-2">截至 {regime.as_of}</div>
                )}
              </>
            ) : (
              <div className="text-muted text-sm mt-2">載入中…</div>
            )}
          </div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">可用策略</div>
          <div className="text-2xl font-semibold mt-2">{strategies.length}</div>
          <div className="text-xs text-muted mt-2">
            <Link href="/strategies/ai" className="hover:text-text underline-offset-4 hover:underline">+ AI 生一個</Link>
          </div>
        </div>
      </div>

      <div className="card">
        <h2 className="font-medium mb-4">執行今日選股</h2>
        <div className="grid grid-cols-1 md:grid-cols-[1fr_auto] gap-3 items-end">
          <div>
            <label className="label">選擇策略</label>
            <select className="input" value={picked} onChange={(e) => setPicked(e.target.value)}>
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>{s.name}（{s.id}）</option>
              ))}
            </select>
            {selected && (
              <div className="flex items-center gap-2 mt-2 text-xs">
                <SourceBadge source={selected.source} />
                <span className="text-muted">{selected.description}</span>
              </div>
            )}
          </div>
          <button onClick={doRun} disabled={running || !picked} className="btn-primary h-10">
            {running ? "執行中…可能要一兩分鐘" : "▶ 執行"}
          </button>
        </div>
        {error && <div className="text-sm text-err mt-3">錯誤：{error}</div>}
      </div>

      {run && (
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-medium">執行結果</h2>
            <div className="flex gap-2 text-xs">
              <span className="badge-buy">BUY {run.summary.buy}</span>
              <span className="badge-watch">WATCH {run.summary.watch}</span>
              <span className="badge-skip">SKIP {run.summary.skip}</span>
              {run.summary.error > 0 && <span className="badge-err">ERR {run.summary.error}</span>}
            </div>
          </div>
          <div className="text-xs text-muted mb-3">{run.market.note}</div>
          <div className="space-y-2">
            {run.results.filter((r) => r.action !== "ERROR").map((r) => {
              const isOpen = expanded[r.stock_id];
              const factors = r.factor_details?.used ?? [];
              return (
                <div key={r.stock_id} className="bg-panel2 border border-line rounded-lg overflow-hidden">
                  <div className="p-3 flex items-center gap-3">
                    <ActionBadge action={r.action} />
                    <div className="font-mono w-16">{r.stock_id}</div>
                    <div className="flex-1 truncate">
                      <div className="text-sm">{r.name}</div>
                      <div className="flex items-center gap-2 mt-0.5">
                        {r.regime && <RegimeBadge regime={r.regime} />}
                        <div className="text-xs text-muted">
                          {r.components?.tech_signals?.join(" · ") || "—"}
                        </div>
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="font-mono">{r.signal_score}</div>
                      <div className="text-xs text-muted">
                        {r.components?.composite != null
                          ? `composite ${(r.components.composite * 100).toFixed(0)}`
                          : r.components?.backtest_winrate != null
                          ? `勝率 ${(r.components.backtest_winrate * 100).toFixed(0)}%`
                          : "—"}
                      </div>
                    </div>
                    {factors.length > 0 && (
                      <button
                        onClick={() => setExpanded((prev) => ({ ...prev, [r.stock_id]: !isOpen }))}
                        className="text-xs text-muted hover:text-text ml-1"
                      >
                        {isOpen ? "收" : "展"}
                      </button>
                    )}
                  </div>
                  {isOpen && (
                    <div className="border-t border-line px-3 pb-3 pt-2 space-y-2">
                      <div className="text-xs text-muted mb-1">因子分數</div>
                      {factors.map((f: any) => (
                        <div key={f.name} className="flex items-center gap-2 text-xs">
                          <code className="text-accent font-mono bg-panel px-1.5 py-0.5 rounded w-48 truncate">
                            {f.name}
                          </code>
                          <div className="flex-1 bg-panel rounded-full h-1.5">
                            <div
                              className="bg-accent h-1.5 rounded-full"
                              style={{ width: `${(f.score * 100).toFixed(0)}%` }}
                            />
                          </div>
                          <span className="w-10 text-right text-muted">
                            {(f.score * 100).toFixed(0)}
                          </span>
                        </div>
                      ))}
                      {r.llm_comment && (
                        <div className="mt-2 text-xs text-muted bg-panel p-2 rounded leading-relaxed">
                          {r.llm_comment}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
