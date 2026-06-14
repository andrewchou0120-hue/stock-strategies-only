"""
大盤 Regime 分類器。

Rules:
  bull:     index MA20 > MA60，且 MA20 斜率（5日） > 0
  bear:      index MA20 < MA60，且 MA20 斜率（5日） < 0
  sideways:  其餘

回傳 Literal["bull", "sideways", "bear"]
"""
from __future__ import annotations

import pandas as pd

RegimeType = str  # "bull" | "sideways" | "bear"


def _prepare(index_df: pd.DataFrame) -> pd.DataFrame:
    """Normalise index_df: ensure date/close columns, sort ascending."""
    if index_df is None or index_df.empty:
        return pd.DataFrame()
    df = index_df.copy()
    if "date" not in df.columns and df.index.name == "date":
        df = df.reset_index()
    if "date" not in df.columns or "close" not in df.columns:
        return pd.DataFrame()
    df = df.sort_values("date").reset_index(drop=True)
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    return df


def regime_classify(index_df: pd.DataFrame, as_of: pd.Timestamp) -> RegimeType:
    """
    以 as_of 為基準，對大盤指數做 regime 分類。
    index_df 需有 date, close 欄（或以 date 為 index）。
    """
    as_of = pd.Timestamp(as_of)
    df = _prepare(index_df)
    if df.empty:
        return "sideways"

    df = df[df["date"] <= as_of].reset_index(drop=True)
    if len(df) < 60:
        return "sideways"

    ma20 = df["close"].rolling(20).mean()
    ma60 = df["close"].rolling(60).mean()
    slope = ma20 - ma20.shift(5)

    last_ma20 = ma20.iloc[-1]
    last_ma60 = ma60.iloc[-1]
    last_slope = slope.iloc[-1]

    if pd.isna(last_ma20) or pd.isna(last_ma60) or pd.isna(last_slope):
        return "sideways"

    if last_ma20 > last_ma60 and last_slope > 0:
        return "bull"
    if last_ma20 < last_ma60 and last_slope < 0:
        return "bear"
    return "sideways"


def regime_series(index_df: pd.DataFrame) -> pd.Series:
    """
    對 index_df 每個日期算 regime，回傳 Series(index=date, values=regime)。
    用於 backtest_v2 做分段統計。
    """
    df = _prepare(index_df)
    if df.empty:
        return pd.Series(dtype=str)

    ma20 = df["close"].rolling(20).mean()
    ma60 = df["close"].rolling(60).mean()
    slope = ma20 - ma20.shift(5)

    valid = ma20.notna() & ma60.notna() & slope.notna()
    result = pd.Series("sideways", index=df.index, dtype=object)
    bull_mask = valid & (ma20 > ma60) & (slope > 0)
    bear_mask = valid & (ma20 < ma60) & (slope < 0)
    result[bull_mask] = "bull"
    result[bear_mask] = "bear"

    result.index = df["date"].values
    return result
