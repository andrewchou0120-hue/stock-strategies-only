"use client";
import { useEffect, useState } from "react";
import { api, PerformanceResult } from "@/lib/api";

type Horizon = "t1" | "t5" | "t10" | "t20";
const HORIZONS: { key: Horizon; label: string }[] = [
  { key: "t1",  label: "T+1" },
  { key: "t5",  label: "T+5" },
  { key: "t10", label: "T+10" },
  { key: "t20", label: "T+20" },
];

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="card text-center">
      <div className="text-xs text-muted">{label}</div>
      <div className="text-2xl font-semibold mt-2">{value}</div>
      {sub && <div className="text-xs text-muted mt-1">{sub}</div>}
    </div>
  );
}

function WinrateBar({ pct }: { pct: number }) {
  const width = Math.min(100, Math.max(0, pct));
  const color = pct >= 55 ? "bg-buy" : pct >= 45 ? "bg-watch" : "bg-err";
  return (
    <div className="w-full bg-panel2 rounded-full h-2 mt-1">
      <div className={`${color} h-2 rounded-full transition-all`} style={{ width: `${width}%` }} />
    </div>
  );
}

export default function PerformancePage() {
  const [data, setData] = useState<PerformanceResult | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getPerformance().then((d) => {
      setData(d);
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  const summary = data?.summary ?? {};
  const records = data?.records ?? [];

  // Group by strategy_id
  const byStrategy = records.reduce<Record<string, any[]>>((acc, r) => {
    const sid = r.strategy_id || "default";
    if (!acc[sid]) acc[sid] = [];
    acc[sid].push(r);
    return acc;
  }, {});

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">成績單</h1>
        <p className="text-sm text-muted mt-1">
          每個 BUY 訊號的 T+1 / T+5 / T+10 / T+20 實際報酬追蹤。
        </p>
      </div>

      {loading && <div className="text-muted text-sm">載入中…</div>}

      {data?.error && (
        <div className="text-sm text-err card">
          無法讀取成績單：{data.error}（請確認 Google Sheet 設定）
        </div>
      )}

      {!loading && !data?.error && (
        <>
          {/* 總覽統計 */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard
              label="已追蹤訊號"
              value={String(summary.count ?? records.length)}
            />
            <StatCard
              label="T+20 勝率"
              value={summary.winrate_t20 != null ? `${summary.winrate_t20}%` : "—"}
            />
            <StatCard
              label="T+20 平均報酬"
              value={summary.avg_t20 != null ? `${summary.avg_t20}%` : "—"}
            />
            <StatCard
              label="停利 / 停損"
              value={`${summary.hit_target ?? "—"} / ${summary.hit_stop ?? "—"}`}
              sub="次"
            />
          </div>

          {/* 各 horizon 勝率欄 */}
          <div className="card">
            <h2 className="font-medium mb-4">勝率曲線（按 T+N 統計）</h2>
            <div className="space-y-4">
              {HORIZONS.map(({ key, label }) => {
                const wr = summary[`winrate_${key}`];
                const pct = wr != null ? Number(wr) : null;
                return (
                  <div key={key}>
                    <div className="flex items-center justify-between text-sm mb-1">
                      <span>{label}</span>
                      <span className={pct == null ? "text-muted" : pct >= 50 ? "text-buy" : "text-err"}>
                        {pct != null ? `${pct}%` : "—"}
                      </span>
                    </div>
                    {pct != null && <WinrateBar pct={pct} />}
                  </div>
                );
              })}
            </div>
          </div>

          {/* 分策略比較 */}
          {Object.keys(byStrategy).length > 1 && (
            <div className="card">
              <h2 className="font-medium mb-4">按策略分組</h2>
              <div className="space-y-3">
                {Object.entries(byStrategy).map(([sid, recs]) => {
                  const t20 = recs.filter((r) => r.ret_t20 != null);
                  const wins = t20.filter((r) => r.ret_t20 > 0).length;
                  const wr = t20.length > 0 ? Math.round(wins / t20.length * 100) : null;
                  return (
                    <div key={sid} className="flex items-center justify-between py-2 border-b border-line last:border-0">
                      <div>
                        <div className="text-sm font-mono">{sid}</div>
                        <div className="text-xs text-muted">{recs.length} 個訊號</div>
                      </div>
                      <div className="text-right">
                        <div className={`text-sm font-semibold ${wr == null ? "text-muted" : wr >= 50 ? "text-buy" : "text-err"}`}>
                          T+20 勝率 {wr != null ? `${wr}%` : "—"}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* 明細 */}
          {records.length > 0 && (
            <div className="card overflow-x-auto">
              <h2 className="font-medium mb-4">訊號明細</h2>
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-xs text-muted border-b border-line">
                    <th className="text-left py-2 pr-4">日期</th>
                    <th className="text-left pr-4">股票</th>
                    <th className="text-right pr-4">T+1</th>
                    <th className="text-right pr-4">T+5</th>
                    <th className="text-right pr-4">T+10</th>
                    <th className="text-right">T+20</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {records.slice(0, 50).map((r, i) => (
                    <tr key={i}>
                      <td className="py-2 pr-4 text-muted">{r.date}</td>
                      <td className="pr-4">
                        <span className="font-mono">{r.stock_id}</span>
                        {r.name && <span className="text-muted ml-1 text-xs">{r.name}</span>}
                      </td>
                      {(["ret_t1", "ret_t5", "ret_t10", "ret_t20"] as const).map((k) => (
                        <td key={k} className={`text-right pr-4 font-mono ${
                          r[k] == null ? "text-muted" :
                          r[k] > 0 ? "text-buy" : r[k] < 0 ? "text-err" : ""
                        }`}>
                          {r[k] != null ? `${(r[k] * 100).toFixed(1)}%` : "—"}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {records.length > 50 && (
                <div className="text-xs text-muted mt-2">僅顯示最新 50 筆，完整資料見 Google Sheet。</div>
              )}
            </div>
          )}

          {records.length === 0 && !data?.error && (
            <div className="text-muted text-sm card">
              尚未有追蹤紀錄。每次 BUY 訊號發出後，系統會在 T+1/T+5/T+10/T+20 自動記錄實際表現。
            </div>
          )}
        </>
      )}
    </div>
  );
}
