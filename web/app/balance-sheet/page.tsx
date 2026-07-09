"use client";
import { useEffect, useState } from "react";
import { AssetAllocationChart } from "@/components/AssetAllocationChart";
import { NetWorthTrendChart } from "@/components/NetWorthTrendChart";
import { BalanceSheetItemList } from "@/components/BalanceSheetItemList";
import {
  BalanceItem,
  NetWorthSnapshot,
  appendSnapshot,
  computeTotals,
  loadData,
  saveItems,
} from "@/lib/balanceSheet";

function fmt(n: number) {
  return n.toLocaleString("zh-TW");
}

export default function BalanceSheetPage() {
  const [items, setItems] = useState<BalanceItem[]>([]);
  const [history, setHistory] = useState<NetWorthSnapshot[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    const data = loadData();
    setItems(data.items);
    setHistory(data.history);
    setLoaded(true);
  }, []);

  function updateItems(type: "asset" | "liability", updated: BalanceItem[]) {
    const others = items.filter((i) => i.type !== type);
    const merged = [...others, ...updated];
    setItems(merged);
    saveItems(merged);
  }

  function saveSnapshot() {
    const snapshot = appendSnapshot(items);
    setHistory((h) => [...h, snapshot]);
  }

  const { totalAssets, totalLiabilities, netWorth } = computeTotals(items);

  if (!loaded) {
    return <div className="text-sm text-muted">載入中…</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-2xl font-semibold">個人資產負債表</h1>
          <p className="text-sm text-muted mt-1">
            資料僅儲存於本機瀏覽器（localStorage），不會上傳至伺服器。
          </p>
        </div>
        <button className="btn-primary" onClick={saveSnapshot}>
          儲存快照
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="card">
          <div className="text-xs text-muted">總資產</div>
          <div className="text-2xl font-semibold mt-2">{fmt(totalAssets)}</div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">總負債</div>
          <div className="text-2xl font-semibold mt-2">{fmt(totalLiabilities)}</div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">淨資產</div>
          <div className={"text-2xl font-semibold mt-2 " + (netWorth >= 0 ? "text-buy" : "text-err")}>
            {fmt(netWorth)}
          </div>
        </div>
      </div>

      <div className="text-xs text-muted -mt-2">
        點擊「儲存快照」以記錄目前淨資產到趨勢圖，編輯項目不會自動產生新的紀錄點。
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <NetWorthTrendChart history={history} />
        <AssetAllocationChart items={items} />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <BalanceSheetItemList
          type="asset"
          items={items.filter((i) => i.type === "asset")}
          onChange={(updated) => updateItems("asset", updated)}
        />
        <BalanceSheetItemList
          type="liability"
          items={items.filter((i) => i.type === "liability")}
          onChange={(updated) => updateItems("liability", updated)}
        />
      </div>
    </div>
  );
}
