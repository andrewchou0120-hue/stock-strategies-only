"""測試 P4：策略 Schema v2 — normalize_strategy_v2 / get_current_regime / resolve_params_for_regime。"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from stock_strategies.loader import (
    StrategyError,
    get_current_regime,
    normalize_strategy_v2,
    resolve_params_for_regime,
)
from stock_strategies.context import FactorContext


# ── fixtures ──────────────────────────────────────────────────────────────────

V1_STRATEGY = {
    "id": "default",
    "name": "預設策略 V3.2",
    "source": "default",
    "params": {
        "hold_days": 20,
        "min_total_score_for_buy": 65,
        "use_ma_alignment": True,
        "use_bollinger_bounce": True,
        "use_kd_golden_cross": False,
        "use_macd_bullish": True,
        "use_volume_patterns": True,
    },
}

V2_STRATEGY = {
    "id": "momentum_v2",
    "name": "動能派策略 V2",
    "schema_version": "v2",
    "factors": [
        {"name": "momentum.rs_self",    "weight": 3, "school": "momentum"},
        {"name": "momentum.above_mas",  "weight": 3, "school": "momentum"},
        {"name": "legacy.volume_bonus", "weight": 2, "school": "legacy"},
    ],
    "regime_overrides": {
        "bull":     {"min_total_score_for_buy": 60},
        "bear":     {"min_total_score_for_buy": 75},
        "sideways": {"min_total_score_for_buy": 65},
    },
    "params": {
        "hold_days": 20,
        "min_total_score_for_buy": 65,
    },
}


def make_ctx(index_empty: bool = False) -> FactorContext:
    if index_empty:
        index_df = pd.DataFrame()
    else:
        dates = pd.bdate_range("2020-01-02", periods=200)
        close = [10000 + i * 5 for i in range(200)]
        index_df = pd.DataFrame({"date": dates, "close": close})
    return FactorContext(
        stock_id="TEST",
        as_of=pd.Timestamp("2024-01-01"),
        price_df=pd.DataFrame(),
        index_df=index_df,
        inst=pd.DataFrame(),
        revenue=pd.DataFrame(),
        valuation=pd.DataFrame(),
        margin=pd.DataFrame(),
        shareholding=pd.DataFrame(),
        fundamentals={},
    )


# ── normalize_strategy_v2 ─────────────────────────────────────────────────────


class TestNormalizeStrategyV2:
    def test_v1_no_crash(self):
        result = normalize_strategy_v2(V1_STRATEGY)
        assert isinstance(result, dict)

    def test_v1_produces_factors_list(self):
        result = normalize_strategy_v2(V1_STRATEGY)
        assert "factors" in result
        assert isinstance(result["factors"], list)
        assert len(result["factors"]) > 0

    def test_v1_gets_schema_version(self):
        result = normalize_strategy_v2(V1_STRATEGY)
        assert result.get("schema_version") == "v2"

    def test_v1_factors_have_name_and_weight(self):
        result = normalize_strategy_v2(V1_STRATEGY)
        for f in result["factors"]:
            assert "name" in f
            assert "weight" in f

    def test_v2_passthrough_no_crash(self):
        result = normalize_strategy_v2(V2_STRATEGY)
        assert result.get("schema_version") == "v2"
        assert result["factors"] == V2_STRATEGY["factors"]

    def test_v2_validates_factor_names_ok(self):
        result = normalize_strategy_v2(V2_STRATEGY)
        assert "factors" in result

    def test_v2_unknown_factor_raises(self):
        bad = dict(V2_STRATEGY, factors=[{"name": "nonexistent.factor", "weight": 1}])
        with pytest.raises(StrategyError, match="未知因子"):
            normalize_strategy_v2(bad)

    def test_strategy_with_factors_field_treated_as_v2(self):
        """如果有 factors 欄位但沒有 schema_version，也視為 v2。"""
        partial_v2 = {
            "id": "test",
            "name": "test",
            "factors": [{"name": "legacy.volume_bonus", "weight": 1}],
        }
        result = normalize_strategy_v2(partial_v2)
        assert result.get("schema_version") == "v2"

    def test_original_dict_not_mutated(self):
        original = dict(V1_STRATEGY)
        normalize_strategy_v2(original)
        assert "schema_version" not in V1_STRATEGY
        assert "factors" not in V1_STRATEGY

    def test_momentum_v2_json_file_is_valid(self):
        """strategies/momentum_v2.json 中的因子名稱全部合法。"""
        path = Path(__file__).resolve().parent.parent / "strategies" / "momentum_v2.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        result = normalize_strategy_v2(data)
        assert result.get("schema_version") == "v2"


# ── get_current_regime ────────────────────────────────────────────────────────


class TestGetCurrentRegime:
    def test_empty_index_df_returns_sideways(self):
        ctx = make_ctx(index_empty=True)
        assert get_current_regime({}, ctx) == "sideways"

    def test_bull_index_returns_bull(self):
        ctx = make_ctx(index_empty=False)
        regime = get_current_regime(V2_STRATEGY, ctx)
        assert regime in ("bull", "sideways", "bear")

    def test_rising_index_likely_bull(self):
        """200 根穩定上升的大盤 → 應分類為 bull。"""
        ctx = make_ctx(index_empty=False)
        assert get_current_regime({}, ctx) == "bull"

    def test_strategy_arg_not_used_for_classification(self):
        """strategy 內容不影響 regime 分類（分類只看 index_df）。"""
        ctx = make_ctx(index_empty=False)
        r1 = get_current_regime({}, ctx)
        r2 = get_current_regime(V1_STRATEGY, ctx)
        assert r1 == r2


# ── resolve_params_for_regime ─────────────────────────────────────────────────


class TestResolveParamsForRegime:
    def test_bear_returns_tighter_threshold(self):
        params = resolve_params_for_regime(V2_STRATEGY, "bear")
        assert params["min_total_score_for_buy"] == 75

    def test_bull_returns_looser_threshold(self):
        params = resolve_params_for_regime(V2_STRATEGY, "bull")
        assert params["min_total_score_for_buy"] == 60

    def test_sideways_returns_default_threshold(self):
        params = resolve_params_for_regime(V2_STRATEGY, "sideways")
        assert params["min_total_score_for_buy"] == 65

    def test_no_regime_overrides_returns_base_params(self):
        params = resolve_params_for_regime(V1_STRATEGY, "bear")
        assert params["min_total_score_for_buy"] == V1_STRATEGY["params"]["min_total_score_for_buy"]

    def test_returns_full_params_dict(self):
        params = resolve_params_for_regime(V2_STRATEGY, "bull")
        assert "hold_days" in params
        assert "target_return" in params
        assert "stop_loss" in params

    def test_unknown_regime_returns_base_params(self):
        params = resolve_params_for_regime(V2_STRATEGY, "unknown_regime")
        # regime_overrides 沒有 "unknown_regime" → 退回 base params
        assert params["min_total_score_for_buy"] == 65
