export type ItemType = "asset" | "liability";

export type BalanceItem = {
  id: string;
  type: ItemType;
  category: string;
  name: string;
  amount: number;
  updatedAt: string;
};

export type NetWorthSnapshot = {
  timestamp: string;
  totalAssets: number;
  totalLiabilities: number;
  netWorth: number;
};

export type BalanceSheetData = {
  version: 1;
  items: BalanceItem[];
  history: NetWorthSnapshot[];
};

export const ASSET_CATEGORIES = ["現金", "股票/證券", "房地產", "其他資產"] as const;
export const LIABILITY_CATEGORIES = ["信用卡", "貸款", "其他負債"] as const;

const STORAGE_KEY = "balanceSheet.v1";

function emptyData(): BalanceSheetData {
  return { version: 1, items: [], history: [] };
}

export function loadData(): BalanceSheetData {
  if (typeof window === "undefined") return emptyData();
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return emptyData();
    const parsed = JSON.parse(raw);
    return {
      version: 1,
      items: Array.isArray(parsed.items) ? parsed.items : [],
      history: Array.isArray(parsed.history) ? parsed.history : [],
    };
  } catch {
    return emptyData();
  }
}

function writeData(data: BalanceSheetData) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
}

export function saveItems(items: BalanceItem[]): void {
  const data = loadData();
  writeData({ ...data, items });
}

export function computeTotals(items: BalanceItem[]) {
  const totalAssets = items
    .filter((i) => i.type === "asset")
    .reduce((sum, i) => sum + i.amount, 0);
  const totalLiabilities = items
    .filter((i) => i.type === "liability")
    .reduce((sum, i) => sum + i.amount, 0);
  return { totalAssets, totalLiabilities, netWorth: totalAssets - totalLiabilities };
}

export function appendSnapshot(items: BalanceItem[]): NetWorthSnapshot {
  const data = loadData();
  const totals = computeTotals(items);
  const snapshot: NetWorthSnapshot = { timestamp: new Date().toISOString(), ...totals };
  writeData({ ...data, items, history: [...data.history, snapshot] });
  return snapshot;
}
