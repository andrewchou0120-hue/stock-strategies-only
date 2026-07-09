"use client";
import { useState } from "react";
import { ASSET_CATEGORIES, BalanceItem, ItemType, LIABILITY_CATEGORIES } from "@/lib/balanceSheet";

function fmt(n: number) {
  return n.toLocaleString("zh-TW");
}

export function BalanceSheetItemList({
  type,
  items,
  onChange,
}: {
  type: ItemType;
  items: BalanceItem[];
  onChange: (items: BalanceItem[]) => void;
}) {
  const categories = type === "asset" ? ASSET_CATEGORIES : LIABILITY_CATEGORIES;
  const datalistId = `categories-${type}`;
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<{ name: string; category: string; amount: string }>({
    name: "",
    category: categories[0],
    amount: "",
  });

  function startAdd() {
    setDraft({ name: "", category: categories[0], amount: "" });
    setEditingId("__new__");
  }

  function startEdit(item: BalanceItem) {
    setDraft({ name: item.name, category: item.category, amount: String(item.amount) });
    setEditingId(item.id);
  }

  function cancelEdit() {
    setEditingId(null);
  }

  function commit() {
    const amount = Number(draft.amount);
    if (!draft.name.trim() || !draft.category.trim() || !Number.isFinite(amount) || amount < 0) return;
    const now = new Date().toISOString();
    if (editingId === "__new__") {
      const item: BalanceItem = {
        id: crypto.randomUUID(),
        type,
        category: draft.category.trim(),
        name: draft.name.trim(),
        amount,
        updatedAt: now,
      };
      onChange([...items, item]);
    } else if (editingId) {
      onChange(
        items.map((i) =>
          i.id === editingId
            ? { ...i, name: draft.name.trim(), category: draft.category.trim(), amount, updatedAt: now }
            : i
        )
      );
    }
    setEditingId(null);
  }

  function remove(id: string) {
    onChange(items.filter((i) => i.id !== id));
  }

  const label = type === "asset" ? "資產" : "負債";

  return (
    <div className="card">
      <div className="flex items-center justify-between mb-4">
        <h2 className="font-medium">{label}項目</h2>
        {editingId === null && (
          <button className="btn-ghost text-xs" onClick={startAdd}>
            + 新增{label}
          </button>
        )}
      </div>

      <datalist id={datalistId}>
        {categories.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>

      <div className="space-y-2">
        {items.length === 0 && editingId !== "__new__" && (
          <div className="text-sm text-muted">尚無{label}項目</div>
        )}

        {items.map((item) =>
          editingId === item.id ? (
            <EditRow
              key={item.id}
              draft={draft}
              setDraft={setDraft}
              datalistId={datalistId}
              onCommit={commit}
              onCancel={cancelEdit}
            />
          ) : (
            <div
              key={item.id}
              className="bg-panel2 border border-line rounded-lg p-3 flex items-center gap-3"
            >
              <div className="flex-1 min-w-0">
                <div className="text-sm truncate">{item.name}</div>
                <div className="text-xs text-muted">{item.category}</div>
              </div>
              <div className="font-mono">{fmt(item.amount)}</div>
              <div className="flex gap-1">
                <button className="btn-ghost text-xs" onClick={() => startEdit(item)}>
                  編輯
                </button>
                <button className="btn-danger text-xs" onClick={() => remove(item.id)}>
                  刪除
                </button>
              </div>
            </div>
          )
        )}

        {editingId === "__new__" && (
          <EditRow
            draft={draft}
            setDraft={setDraft}
            datalistId={datalistId}
            onCommit={commit}
            onCancel={cancelEdit}
          />
        )}
      </div>
    </div>
  );
}

function EditRow({
  draft,
  setDraft,
  datalistId,
  onCommit,
  onCancel,
}: {
  draft: { name: string; category: string; amount: string };
  setDraft: (d: { name: string; category: string; amount: string }) => void;
  datalistId: string;
  onCommit: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="bg-panel2 border border-accent/40 rounded-lg p-3 grid grid-cols-1 md:grid-cols-[1fr_1fr_1fr_auto] gap-2 items-center">
      <input
        className="input"
        placeholder="名稱"
        value={draft.name}
        onChange={(e) => setDraft({ ...draft, name: e.target.value })}
      />
      <input
        className="input"
        placeholder="分類"
        list={datalistId}
        value={draft.category}
        onChange={(e) => setDraft({ ...draft, category: e.target.value })}
      />
      <input
        className="input"
        placeholder="金額"
        type="number"
        min={0}
        value={draft.amount}
        onChange={(e) => setDraft({ ...draft, amount: e.target.value })}
      />
      <div className="flex gap-1">
        <button className="btn-primary text-xs" onClick={onCommit}>
          儲存
        </button>
        <button className="btn-ghost text-xs" onClick={onCancel}>
          取消
        </button>
      </div>
    </div>
  );
}
