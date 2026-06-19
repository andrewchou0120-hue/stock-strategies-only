"""測試 regime.py 與 backtest_v2.py。"""
from __future__ import annotations

import pandas as pd
import pytest

from stock_strategies.regime import regime_classify, regime_series
from stock_strategies.backtest_v2 import (
    BacktestV2Result,
    PeriodStats,
    _calc_stats,
    backtest_v2,
)
from stock_strategies.context import FactorContext
from stock_strategies.indicators import add_indicators


# ── helpers ──────────────────────────────────────────────────────────────────


def make_index_df(n: int = 200, start: str = "2020-01-02", trend: str = "bull") -> pd.DataFrame:
    dates = pd.bdate_range(start=start, periods=n)
    if trend == "bull":
        close = [10000 + i * 5 for i in range(n)]
    elif trend == "bear":
        close = [10000 - i * 3 for i in range(n)]
    else:  # flat → sideways
        close = [10000.0] * n
    return pd.DataFrame({"date": dates, "close": close})


def make_price_df(n: int = 220, start: str = "2020-01-02", base: float = 100.0) -> pd.DataFrame:
    dates = pd.bdate_range(start=start, periods=n)
    close = [base + i * 0.5 for i in range(n)]
    return pd.DataFrame({
        "date": dates,
        "open": [c - 0.2 for c in close],
        "high": [c + 0.5 for c in close],
        "low": [c - 0.5 for c in close],
        "close": close,
        "volume": [10_000] * n,
    })


def make_ctx(n: int = 220, trend: str = "bull") -> FactorContext:
    price_df = add_indicators(make_price_df(n=n))
    index_df = make_index_df(n=n, trend=trend)
    return FactorContext(
        stock_id="TEST",
        as_of=pd.Timestamp(price_df["date"].iloc[-1]),
        price_df=price_df,
        index_df=index_df,
        inst=pd.DataFrame(),
        revenue=pd.DataFrame(),
        valuation=pd.DataFrame(),
        margin=pd.DataFrame(),
        shareholding=pd.DataFrame(),
        fundamentals={},
    )


# ── regime_classify ───────────────────────────────────────────────────────────


class TestRegimeClassify:
    def test_bull(self):
        """Monotonically rising price → bull."""
        idx = make_index_df(n=200, trend="bull")
        as_of = idx["date"].iloc[-1]
        assert regime_classify(idx, as_of) == "bull"

    def test_bear(self):
        """Monotonically falling price → bear."""
        idx = make_index_df(n=200, trend="bear")
        as_of = idx["date"].iloc[-1]
        assert regime_classify(idx, as_of) == "bear"

    def test_sideways_flat(self):
        """Flat price (MA20 == MA60, slope == 0) → sideways."""
        idx = make_index_df(n=200, trend="flat")
        as_of = idx["date"].iloc[-1]
        assert regime_classify(idx, as_of) == "sideways"

    def test_insufficient_data(self):
        """Fewer than 60 rows → sideways (safe default)."""
        idx = make_index_df(n=30, trend="bull")
        as_of = idx["date"].iloc[-1]
        assert regime_classify(idx, as_of) == "sideways"

    def test_empty_df(self):
        assert regime_classify(pd.DataFrame(), pd.Timestamp("2024-01-01")) == "sideways"

    def test_as_of_filters(self):
        """as_of earlier than most data should only use data up to that point."""
        idx = make_index_df(n=200, trend="bull")
        early_as_of = idx["date"].iloc[40]  # only 41 rows → sideways
        assert regime_classify(idx, early_as_of) == "sideways"


# ── regime_series ─────────────────────────────────────────────────────────────


class TestRegimeSeries:
    def test_length_matches(self):
        idx = make_index_df(n=200, trend="bull")
        result = regime_series(idx)
        assert len(result) == len(idx)

    def test_bull_tail(self):
        idx = make_index_df(n=200, trend="bull")
        result = regime_series(idx)
        assert result.iloc[-1] == "bull"

    def test_bear_tail(self):
        idx = make_index_df(n=200, trend="bear")
        result = regime_series(idx)
        assert result.iloc[-1] == "bear"

    def test_flat_all_sideways(self):
        idx = make_index_df(n=200, trend="flat")
        result = regime_series(idx)
        assert (result == "sideways").all()

    def test_empty_df(self):
        result = regime_series(pd.DataFrame())
        assert isinstance(result, pd.Series)
        assert len(result) == 0

    def test_values_are_valid(self):
        idx = make_index_df(n=200, trend="bull")
        result = regime_series(idx)
        assert set(result.unique()).issubset({"bull", "sideways", "bear"})


# ── _calc_stats ───────────────────────────────────────────────────────────────


class TestCalcStats:
    def test_empty_returns(self):
        s = _calc_stats([], hold_days=20)
        assert s.samples == 0
        assert s.winrate is None
        assert s.avg_return is None
        assert s.sharpe is None
        assert s.max_drawdown is None

    def test_identical_returns_no_divide_zero(self):
        """std == 0 → sharpe must be None, not raise ZeroDivisionError."""
        returns = [0.05] * 10
        s = _calc_stats(returns, hold_days=20)
        assert s.samples == 10
        assert s.sharpe is None

    def test_max_drawdown_nonpositive(self):
        returns = [0.1, -0.2, 0.15, -0.05]
        s = _calc_stats(returns, hold_days=20)
        assert s.max_drawdown is not None
        assert s.max_drawdown <= 0

    def test_max_drawdown_all_positive_is_zero(self):
        returns = [0.1, 0.05, 0.08]
        s = _calc_stats(returns, hold_days=20)
        assert s.max_drawdown == 0.0

    def test_sharpe_normal(self):
        returns = [0.1, -0.05, 0.08, -0.02, 0.12]
        s = _calc_stats(returns, hold_days=20)
        assert s.sharpe is not None
        assert isinstance(s.sharpe, float)


# ── backtest_v2 ───────────────────────────────────────────────────────────────


class TestBacktestV2:
    def test_empty_price_df_no_crash(self):
        """Empty price_df → samples=0, all None, no exception."""
        ctx = FactorContext(
            stock_id="EMPTY",
            as_of=pd.Timestamp("2024-01-01"),
            price_df=pd.DataFrame(),
            index_df=pd.DataFrame(),
            inst=pd.DataFrame(),
            revenue=pd.DataFrame(),
            valuation=pd.DataFrame(),
            margin=pd.DataFrame(),
            shareholding=pd.DataFrame(),
            fundamentals={},
        )
        result = backtest_v2(ctx, [], {})
        assert isinstance(result, BacktestV2Result)
        assert result.overall.samples == 0
        assert result.overall.winrate is None

    def test_no_signals_when_threshold_impossibly_high(self):
        """min_total_score_for_buy=999 → no signals → samples=0."""
        ctx = make_ctx(n=220)
        result = backtest_v2(ctx, [], {"min_total_score_for_buy": 999})
        assert result.overall.samples == 0
        assert result.overall.winrate is None

    def test_result_structure(self):
        ctx = make_ctx(n=220)
        result = backtest_v2(ctx, [], {})
        assert hasattr(result, "overall")
        assert hasattr(result, "by_regime")
        assert hasattr(result, "out_of_sample")
        assert hasattr(result, "in_sample")
        assert "bull" in result.by_regime
        assert "sideways" in result.by_regime
        assert "bear" in result.by_regime

    def test_oos_plus_is_equals_overall(self):
        """IS.samples + OOS.samples == overall.samples (±1 allowed)."""
        ctx = make_ctx(n=220)
        result = backtest_v2(ctx, [], {"min_total_score_for_buy": 0})
        total = result.overall.samples
        split = result.in_sample.samples + result.out_of_sample.samples
        assert abs(split - total) <= 1

    def test_max_drawdown_nonpositive_overall(self):
        """overall.max_drawdown must be ≤ 0 whenever samples > 0."""
        ctx = make_ctx(n=220)
        result = backtest_v2(ctx, [], {"min_total_score_for_buy": 0})
        if result.overall.max_drawdown is not None:
            assert result.overall.max_drawdown <= 0

    def test_max_drawdown_nonpositive_by_regime(self):
        """max_drawdown ≤ 0 for each regime bucket."""
        ctx = make_ctx(n=220, trend="bull")
        result = backtest_v2(ctx, [], {"min_total_score_for_buy": 0})
        for stats in result.by_regime.values():
            if stats.max_drawdown is not None:
                assert stats.max_drawdown <= 0

    def test_winrate_in_range(self):
        ctx = make_ctx(n=220)
        result = backtest_v2(ctx, [], {"min_total_score_for_buy": 0})
        if result.overall.winrate is not None:
            assert 0.0 <= result.overall.winrate <= 1.0
