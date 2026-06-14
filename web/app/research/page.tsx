"use client";
import { useState, useEffect, useRef } from "react";
import { api, ResearchJob } from "@/lib/api";

const AGENT_STEPS = [
  { key: "data",    label: "資料專家",    desc: "分析 FactorContext 資料品質" },
  { key: "regime",  label: "Regime 專家", desc: "判斷市場結構與策略偏向" },
  { key: "analyst", label: "7 流派分析師", desc: "各流派並行分析最佳因子組合" },
  { key: "backtest",label: "回測工程師",  desc: "解讀 backtest_v2 結果" },
  { key: "risk",    label: "風控批判者",  desc: "找出潛在風險與尾部暴露" },
  { key: "chief",   label: "首席策略長",  desc: "整合所有專家意見 → 輸出 v2 策略" },
];

type StepStatus = "pending" | "running" | "done";

function StepRow({ label, desc, status }: { label: string; desc: string; status: StepStatus }) {
  return (
    <div className={`flex items-center gap-3 p-3 rounded-lg border ${
      status === "done"    ? "border-green-700/50 bg-green-950/20" :
      status === "running" ? "border-yellow-700/50 bg-yellow-950/20 animate-pulse" :
                             "border-line bg-panel"
    }`}>
      <div className="text-lg w-6 text-center">
        {status === "done" ? "✅" : status === "running" ? "⚙️" : "⬜"}
      </div>
      <div className="flex-1">
        <div className="text-sm font-medium">{label}</div>
        <div className="text-xs text-muted">{desc}</div>
      </div>
    </div>
  );
}

export default function ResearchPage() {
  const [stockInput, setStockInput] = useState("2330,2454,3711");
  const [job, setJob] = useState<ResearchJob | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stepIdx, setStepIdx] = useState(-1);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  function clearPoll() {
    if (pollRef.current) clearInterval(pollRef.current);
  }

  useEffect(() => () => clearPoll(), []);

  async function doTrigger() {
    const ids = stockInput.split(",").map((s) => s.trim()).filter(Boolean);
    if (ids.length === 0) return;
    setLoading(true);
    setError(null);
    setJob(null);
    setStepIdx(0);
    try {
      const j = await api.triggerResearch(ids);
      setJob(j);
      // Poll for status
      clearPoll();
      let idx = 0;
      pollRef.current = setInterval(async () => {
        try {
          const updated = await api.getResearchStatus(j.job_id);
          setJob(updated);
          if (updated.status === "running") {
            idx = Math.min(idx + 1, AGENT_STEPS.length - 1);
            setStepIdx(idx);
          }
          if (updated.status === "done" || updated.status === "failed") {
            setStepIdx(AGENT_STEPS.length);
            clearPoll();
            setLoading(false);
          }
        } catch {}
      }, 2000);
    } catch (e: any) {
      setError(e.message);
      setLoading(false);
    }
  }

  async function doSave() {
    if (!job?.result) return;
    const name = job.result.name || "research_v2";
    const slug = name.replace(/[^a-zA-Z0-9]/g, "_").toLowerCase();
    try {
      await api.saveStrategy({ ...job.result, id: slug });
      alert(`已存為策略：${slug}`);
    } catch (e: any) {
      alert(`儲存失敗：${e.message}`);
    }
  }

  const stepStatuses: StepStatus[] = AGENT_STEPS.map((_, i) =>
    i < stepIdx ? "done" : i === stepIdx ? "running" : "pending"
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">AI 研發工作室</h1>
        <p className="text-sm text-muted mt-1">
          輸入股票代碼，啟動多 AI 專家流程，自動產出 V2 策略 JSON。
        </p>
      </div>

      <div className="card space-y-4">
        <div>
          <label className="label">股票代碼（逗號分隔）</label>
          <input
            className="input"
            value={stockInput}
            onChange={(e) => setStockInput(e.target.value)}
            placeholder="2330,2454,3711"
            disabled={loading}
          />
        </div>
        <button onClick={doTrigger} disabled={loading} className="btn-primary">
          {loading ? "研發中…" : "▶ 啟動 AI 研發"}
        </button>
        {error && <div className="text-sm text-err">錯誤：{error}</div>}
      </div>

      {job && (
        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-medium">Agent 執行進度</h2>
            <span className={`text-xs px-2 py-1 rounded-full ${
              job.status === "done"    ? "bg-green-900/40 text-green-300" :
              job.status === "failed"  ? "bg-red-900/40 text-red-300" :
              job.status === "running" ? "bg-yellow-900/40 text-yellow-300" :
                                         "bg-gray-700/40 text-gray-300"
            }`}>
              {job.status === "done" ? "完成" : job.status === "failed" ? "失敗" :
               job.status === "running" ? "執行中" : "等待中"}
            </span>
          </div>
          <div className="space-y-2">
            {AGENT_STEPS.map((step, i) => (
              <StepRow key={step.key} label={step.label} desc={step.desc} status={stepStatuses[i] ?? "pending"} />
            ))}
          </div>
          {job.status === "failed" && (
            <div className="text-sm text-err">失敗原因：{job.error}</div>
          )}
        </div>
      )}

      {job?.status === "done" && job.result && (
        <div className="card space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-medium">產出 V2 策略</h2>
            <button onClick={doSave} className="btn-primary text-sm px-4 py-1.5">
              存為新策略
            </button>
          </div>
          {job.result.factors && (
            <div>
              <div className="text-xs text-muted mb-2">因子組合（{job.result.factors.length} 個）</div>
              <div className="space-y-1">
                {job.result.factors.map((f: any, i: number) => (
                  <div key={i} className="flex items-center gap-2 text-sm">
                    <code className="text-accent text-xs font-mono bg-panel px-2 py-0.5 rounded">{f.name}</code>
                    <span className="text-muted">權重 {f.weight}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <details>
            <summary className="text-xs text-muted cursor-pointer hover:text-text">查看完整 JSON</summary>
            <pre className="mt-2 text-xs bg-panel p-3 rounded overflow-auto max-h-96">
              {JSON.stringify(job.result, null, 2)}
            </pre>
          </details>
        </div>
      )}
    </div>
  );
}
