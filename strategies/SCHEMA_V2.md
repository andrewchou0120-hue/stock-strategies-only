# 策略 v2 Schema

## 版本識別
- 新增頂層欄位 `schema_version: "v2"`（v1 沒這欄，以此區分）

## 新增欄位

### `factors` (array) — 取代 v1 的技術訊號 boolean 開關
每個元素：
  - name: string  — 對應 FACTOR_REGISTRY 的 key（e.g. "momentum.rs_self"）
  - weight: number — 加權（0~10，會正規化）
  - school: string — 冗餘欄位，方便閱讀

### `regime_overrides` (object) — 分市況調整門檻
  - bull.min_total_score_for_buy: number  — 多頭放寬（可低於預設）
  - bear.min_total_score_for_buy: number  — 空頭收緊
  - sideways.min_total_score_for_buy: number

### `hold_period` (object) — 持有週期
  - default: int  — 預設持有日（同 v1 hold_days）
  - bull: int     — 多頭可拉長
  - bear: int     — 空頭縮短

## v1 向後相容
loader 讀到沒有 schema_version 或 factors 的策略，
自動用 legacy_params_to_factors() 轉換成 v2 格式在記憶體中使用，
不修改磁碟上的 JSON 檔。

## 完整範例（v2）

```json
{
  "id": "momentum_v2",
  "name": "動能派策略 V2",
  "schema_version": "v2",
  "factors": [
    {"name": "momentum.rs_self",      "weight": 3, "school": "momentum"},
    {"name": "momentum.above_mas",    "weight": 3, "school": "momentum"},
    {"name": "momentum.ma_slope",     "weight": 2, "school": "momentum"},
    {"name": "legacy.volume_bonus",   "weight": 2, "school": "legacy"}
  ],
  "regime_overrides": {
    "bull":     {"min_total_score_for_buy": 60},
    "bear":     {"min_total_score_for_buy": 75},
    "sideways": {"min_total_score_for_buy": 65}
  },
  "hold_period": {
    "default": 20,
    "bull": 30,
    "bear": 10
  },
  "params": {
    "hold_days": 20,
    "target_return": 0.10,
    "stop_loss": 0.08,
    "min_total_score_for_buy": 65
  }
}
```
