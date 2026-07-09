"use client";
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { BalanceItem } from "@/lib/balanceSheet";

const PALETTE = ["#3987e5", "#199e70", "#c98500", "#008300", "#9085e9", "#e66767"];
const OVERFLOW_COLOR = "#d55181";
const MAX_SLICES = 6;

function fmt(n: number) {
  return n.toLocaleString("zh-TW");
}

function CustomTooltip({ active, payload, total }: any) {
  if (!active || !payload?.length) return null;
  const { name, value } = payload[0];
  const pct = total > 0 ? ((value / total) * 100).toFixed(1) : "0";
  return (
    <div
      className="rounded-lg text-xs px-3 py-2"
      style={{ background: "#1a1f27", border: "1px solid #252b35", color: "#e6e9ee" }}
    >
      <div>{name}</div>
      <div>{fmt(value)}（{pct}%）</div>
    </div>
  );
}

export function AssetAllocationChart({ items }: { items: BalanceItem[] }) {
  const assets = items.filter((i) => i.type === "asset");

  if (assets.length === 0) {
    return (
      <div className="card">
        <h2 className="font-medium mb-4">資產配置圖</h2>
        <div className="text-sm text-muted">尚無資產項目</div>
      </div>
    );
  }

  const order: string[] = [];
  const totals = new Map<string, number>();
  for (const item of assets) {
    if (!totals.has(item.category)) order.push(item.category);
    totals.set(item.category, (totals.get(item.category) || 0) + item.amount);
  }

  let entries = order.map((category) => ({ name: category, value: totals.get(category)! }));

  if (entries.length > MAX_SLICES) {
    const sorted = [...entries].sort((a, b) => b.value - a.value);
    const top = sorted.slice(0, MAX_SLICES - 1);
    const restTotal = sorted.slice(MAX_SLICES - 1).reduce((s, e) => s + e.value, 0);
    entries = order
      .filter((c) => top.some((t) => t.name === c))
      .map((category) => ({ name: category, value: totals.get(category)! }));
    entries.push({ name: "其他", value: restTotal });
  }

  const total = entries.reduce((s, e) => s + e.value, 0);
  const colorOf = (idx: number, name: string) => (name === "其他" ? OVERFLOW_COLOR : PALETTE[idx % PALETTE.length]);

  return (
    <div className="card">
      <h2 className="font-medium mb-4">資產配置圖</h2>
      <div style={{ width: "100%", height: 280 }}>
        <ResponsiveContainer>
          <PieChart>
            <Pie
              data={entries}
              dataKey="value"
              nameKey="name"
              innerRadius={60}
              outerRadius={90}
              paddingAngle={2}
              isAnimationActive={false}
            >
              {entries.map((e, idx) => (
                <Cell key={e.name} fill={colorOf(idx, e.name)} />
              ))}
            </Pie>
            <Tooltip content={<CustomTooltip total={total} />} />
            <Legend
              formatter={(value: string) => <span style={{ color: "#e6e9ee" }}>{value}</span>}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
