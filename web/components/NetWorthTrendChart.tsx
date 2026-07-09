"use client";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { NetWorthSnapshot } from "@/lib/balanceSheet";

function fmtDate(iso: string) {
  const d = new Date(iso);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

function fmt(n: number) {
  return n.toLocaleString("zh-TW");
}

function CustomTooltip({ active, payload }: any) {
  if (!active || !payload?.length) return null;
  const p: NetWorthSnapshot = payload[0].payload;
  return (
    <div
      className="rounded-lg text-xs px-3 py-2"
      style={{ background: "#1a1f27", border: "1px solid #252b35", color: "#e6e9ee" }}
    >
      <div className="text-muted mb-1">{new Date(p.timestamp).toLocaleString("zh-TW")}</div>
      <div>淨資產：{fmt(p.netWorth)}</div>
      <div>總資產：{fmt(p.totalAssets)}</div>
      <div>總負債：{fmt(p.totalLiabilities)}</div>
    </div>
  );
}

export function NetWorthTrendChart({ history }: { history: NetWorthSnapshot[] }) {
  if (history.length === 0) {
    return (
      <div className="card">
        <h2 className="font-medium mb-4">淨資產趨勢圖</h2>
        <div className="text-sm text-muted">尚無快照紀錄，請先點擊「儲存快照」。</div>
      </div>
    );
  }

  return (
    <div className="card">
      <h2 className="font-medium mb-4">淨資產趨勢圖</h2>
      <div style={{ width: "100%", height: 260 }}>
        <ResponsiveContainer>
          <LineChart data={history} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#252b35" vertical={false} />
            <XAxis
              dataKey="timestamp"
              tickFormatter={fmtDate}
              stroke="#8a93a0"
              tick={{ fontSize: 12 }}
            />
            <YAxis
              tickFormatter={(v) => fmt(v)}
              stroke="#8a93a0"
              tick={{ fontSize: 12 }}
              width={70}
            />
            <Tooltip content={<CustomTooltip />} />
            <Line
              type="monotone"
              dataKey="netWorth"
              stroke="#3b82f6"
              strokeWidth={2}
              dot={{ r: 4 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
