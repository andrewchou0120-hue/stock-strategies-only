"""
V2 回測引擎。

backtest_v2(ctx, factor_list, params) -> BacktestV2Result

設計要點：
- 進場：技術訊號日 T+1 開盤（同 v1）
- 持有：固定 hold_days 或到達 target/stop 為止
- 分市況統計：分別計算 bull/sideways/bear 三段的勝率/夏普/回撤
- 樣本外驗證：最後 30% 時間段做 out-of-sample，分開報告
- 夏普：以 (avg_return / std_return) * sqrt(252/hold_days) 估算
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import CONFIG
from .context import FactorContext
from .factors import compute_all_factors
from .regime import regime_series


@dataclass
class PeriodStats:
    winrate: float | None
    samples: int
    avg_return: float | None
    sharpe: float | None
    max_drawdown: float | None


@dataclass
class BacktestV2Result:
    overall: PeriodStats
    by_regime: dict[str, PeriodStats]
    out_of_sample: PeriodStats
    in_sample: PeriodStats


_EMPTY_STATS = PeriodStats(
    winrate=None, samples=0, avg_return=None, sharpe=None, max_drawdown=None
)


def _calc_stats(returns: list[float], hold_days: int) -> PeriodStats:
    """Calculate PeriodStats from a list of per-trade returns."""
    n = len(returns)
    if n == 0:
        return PeriodStats(
            winrate=None, samples=0, avg_return=None, sharpe=None, max_drawdown=None
        )

    wins = sum(1 for r in returns if r > 0)
    avg_return = float(np.mean(returns))
    std = float(np.std(returns, ddof=0))

    if std == 0 or math.isnan(std):
        sharpe = None
    else:
        sharpe = round(avg_return / std * math.sqrt(252 / max(hold_days, 1)), 4)

    # Max drawdown from starting equity = 1.0
    cum = np.cumprod([1 + r for r in returns])
    cum_with_start = np.concatenate([[1.0], cum])
    running_max = np.maximum.accumulate(cum_with_start)
    drawdowns = cum_with_start / running_max - 1
    max_drawdown = round(float(np.min(drawdowns)), 4)

    return PeriodStats(
        winrate=round(wins / n, 3),
        samples=n,
        avg_return=round(avg_return, 4),
        sharpe=sharpe,
        max_drawdown=max_drawdown,
    )


def _make_sub_ctx(ctx: FactorContext, as_of: pd.Timestamp) -> FactorContext:
    """Point-in-time sub-context: price_df sliced to as_of; other data unchanged."""
    price_df = ctx.price_df
    if "date" in price_df.columns:
        sub_price = price_df[price_df["date"] <= as_of]
    else:
        sub_price = price_df
    return FactorContext(
        stock_id=ctx.stock_id,
        as_of=as_of,
        price_df=sub_price,
        index_df=ctx.index_df,
        inst=ctx.inst,
        revenue=ctx.revenue,
        valuation=ctx.valuation,
        margin=ctx.margin,
        shareholding=ctx.shareholding,
        fundamentals=ctx.fundamentals,
        industry=ctx.industry,
        shares_outstanding=ctx.shares_outstanding,
        market_cap=ctx.market_cap,
        meta={},
    )


def backtest_v2(
    ctx: FactorContext,
    factor_list: list[dict],
    params: dict,
) -> BacktestV2Result:
    """V2 backtest engine with regime classification and OOS validation."""
    empty = PeriodStats(
        winrate=None, samples=0, avg_return=None, sharpe=None, max_drawdown=None
    )
    empty_result = BacktestV2Result(
        overall=empty,
        by_regime={"bull": empty, "sideways": empty, "bear": empty},
        out_of_sample=empty,
        in_sample=empty,
    )

    price_df = ctx.price_df
    if price_df is None or price_df.empty or "date" not in price_df.columns:
        return empty_result

    hold_days = int(params.get("hold_days", CONFIG["hold_days"]))
    target_ret = float(params.get("target_return", CONFIG["target_return"]))
    stop_loss = float(params.get("stop_loss", CONFIG["stop_loss"]))
    # min_total_score_for_buy is on 0-100 scale; composite is 0-1
    min_score = float(params.get("min_total_score_for_buy", CONFIG["min_total_score_for_buy"])) / 100.0

    # Pre-compute regime per index date
    reg_ser = (
        regime_series(ctx.index_df)
        if ctx.index_df is not None and not ctx.index_df.empty
        else pd.Series(dtype=object)
    )

    dates = price_df["date"].values
    n = len(dates)
    if n < 62:
        return empty_result

    # OOS split: last 30% of dates
    split_idx = int(n * 0.7)
    split_date = pd.Timestamp(dates[split_idx])

    trades: list[tuple[pd.Timestamp, float, str]] = []  # (date, return, regime)

    for i in range(60, n - hold_days - 1):
        row_date = pd.Timestamp(dates[i])
        sub_ctx = _make_sub_ctx(ctx, row_date)
        result = compute_all_factors(sub_ctx, factor_list, params)
        if result["composite"] < min_score:
            continue

        next_row = price_df.iloc[i + 1]
        entry = float(next_row["open"]) if "open" in next_row.index else None
        if entry is None or pd.isna(entry) or entry <= 0:
            continue

        future = price_df.iloc[i + 2: i + 2 + hold_days]
        if len(future) < hold_days:
            continue

        hi = float(future["high"].max())
        lo = float(future["low"].min())
        fc = float(future.iloc[-1]["close"])

        hit_target = hi >= entry * (1 + target_ret)
        hit_stop = lo <= entry * (1 - stop_loss)

        if hit_target and not hit_stop:
            ret = target_ret
        elif hit_stop:
            ret = -stop_loss
        else:
            ret = (fc - entry) / entry

        # Regime at signal date
        regime = "sideways"
        if len(reg_ser) > 0:
            prior = reg_ser[reg_ser.index <= row_date]
            if len(prior) > 0:
                regime = str(prior.iloc[-1])

        trades.append((row_date, ret, regime))

    if not trades:
        return empty_result

    overall_returns = [r for _, r, _ in trades]
    is_returns = [r for d, r, _ in trades if d < split_date]
    oos_returns = [r for d, r, _ in trades if d >= split_date]

    regime_returns: dict[str, list[float]] = {"bull": [], "sideways": [], "bear": []}
    for _, r, reg in trades:
        regime_returns.setdefault(reg, []).append(r)
    for k in ("bull", "sideways", "bear"):
        regime_returns.setdefault(k, [])

    return BacktestV2Result(
        overall=_calc_stats(overall_returns, hold_days),
        by_regime={k: _calc_stats(v, hold_days) for k, v in regime_returns.items()},
        out_of_sample=_calc_stats(oos_returns, hold_days),
        in_sample=_calc_stats(is_returns, hold_days),
    )
