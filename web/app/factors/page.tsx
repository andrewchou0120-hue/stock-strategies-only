"use client";
import { useEffect, useState } from "react";
import { api, Factor } from "@/lib/api";

const SCHOOL_LABELS: Record<string, string> = {
  value: "價值派",
  growth: "成長派",
  momentum: "動能派",
  chips: "籌碼派",
  revenue: "營收派",
  reversal: "反轉派",
  breakout: "突破派",
  legacy: "傳統技術",
};

const SCHOOL_COLORS: Record<string, string> = {
  value:    "bg-blue-900/40 text-blue-300",
  growth:   "bg-green-900/40 text-green-300",
  momentum: "bg-purple-900/40 text-purple-300",
  chips:    "bg-yellow-900/40 text-yellow-300",
  revenue:  "bg-orange-900/40 text-orange-300",
  reversal: "bg-red-900/40 text-red-300",
  breakout: "bg-cyan-900/40 text-cyan-300",
  legacy:   "bg-gray-700/40 text-gray-300",
};

function SchoolBadge({ school }: { school: string }) {
  const cls = SCHOOL_COLORS[school] ?? "bg-gray-700/40 text-gray-300";
  return (
    <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${cls}`}>
      {SCHOOL_LABELS[school] ?? school}
    </span>
  );
}

export default function FactorsPage() {
  const [factors, setFactors] = useState<Factor[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<string>("all");

  useEffect(() => {
    api.getFactors().then((d) => {
      setFactors(d.factors);
      setLoading(false);
    }).catch(() => setLoading(false));
  }, []);

  const schools = Array.from(new Set(factors.map((f) => f.school))).sort();
  const visible = filter === "all" ? factors : factors.filter((f) => f.school === filter);

  const grouped = visible.reduce<Record<string, Factor[]>>((acc, f) => {
    if (!acc[f.school]) acc[f.school] = [];
    acc[f.school].push(f);
    return acc;
  }, {});

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">因子百科</h1>
        <p className="text-sm text-muted mt-1">全部 {factors.length} 個量化因子，依流派分組顯示。</p>
      </div>

      {/* 流派篩選 */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setFilter("all")}
          className={`px-3 py-1 rounded-md text-sm ${filter === "all" ? "bg-panel border border-accent text-text" : "text-muted hover:text-text"}`}
        >
          全部
        </button>
        {schools.map((s) => (
          <button
            key={s}
            onClick={() => setFilter(s)}
            className={`px-3 py-1 rounded-md text-sm ${filter === s ? "bg-panel border border-accent text-text" : "text-muted hover:text-text"}`}
          >
            {SCHOOL_LABELS[s] ?? s}
          </button>
        ))}
      </div>

      {loading && <div className="text-muted text-sm">載入中…</div>}

      {Object.entries(grouped).sort().map(([school, flist]) => (
        <div key={school} className="card space-y-3">
          <div className="flex items-center gap-2 mb-1">
            <SchoolBadge school={school} />
            <span className="text-xs text-muted">{flist.length} 個因子</span>
          </div>
          <div className="divide-y divide-line">
            {flist.map((f) => (
              <div key={f.name} className="py-3 flex items-start gap-3">
                <code className="text-xs font-mono text-accent bg-panel px-2 py-1 rounded w-56 shrink-0 break-all">
                  {f.name}
                </code>
                <div className="flex-1">
                  <div className="text-sm">{f.description || "—"}</div>
                  {f.required_data && f.required_data.length > 0 && (
                    <div className="text-xs text-muted mt-1">
                      需要資料：{f.required_data.join("、")}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}

      {!loading && factors.length === 0 && (
        <div className="text-muted text-sm">無法取得因子資料，請確認 API 伺服器是否運行中。</div>
      )}
    </div>
  );
}
