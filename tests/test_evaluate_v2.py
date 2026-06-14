"""
P6 測試：evaluate_v2。
- FINMIND 一律 mock（conftest 的 _isolate_cache 已設 test-token，但 API 回失敗）
- build_context mock 以控制 ctx 內容
- 不消耗真實 Anthropic API
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from stock_strategies.context import FactorContext
from stock_strategies.indicators import add_indicators

# ── v1 所有頂層欄位白名單 ──
V1_FIELDS = {
    "stock_id", "name", "date", "strategy_id", "risk_notes",
    "action", "signal_score", "components", "trend",
    "entry_price", "stop_loss_price", "target_price",
    "risk_reward_ratio", "position_size_pct", "entry_rule",
}

V2_STRATEGY = {
    "id": "momentum_v2",
    "name": "動能派 V2",
    "schema_version": "v2",
    "factors": [
        {"name": "momentum.rs_self", "weight": 3},
        {"name": "legacy.volume_bonus", "weight": 2},
    ],
    "regime_overrides": {
        "bull":     {"min_total_score_for_buy": 60},
        "bear":     {"min_total_score_for_buy": 75},
        "sideways": {"min_total_score_for_buy": 65},
    },
    "params": {"hold_days": 20, "target_return": 0.10, "stop_loss": 0.08},
}


# ── helpers ───────────────────────────────────────────────────────────────────


def _make_rich_ctx(stock_id: str = "2330", n: int = 120) -> FactorContext:
    """Context 內含足夠的 price_df（含 indicators）。"""
    dates = pd.bdate_range("2022-01-03", periods=n)
    close = [100.0 + i * 0.5 for i in range(n)]
    price_df = pd.DataFrame({
        "date": dates,
        "open": [c - 0.2 for c in close],
        "high": [c + 0.5 for c in close],
        "low":  [c - 0.5 for c in close],
        "close": close,
        "volume": [10_000] * n,
    })
    price_df = add_indicators(price_df)

    idx_dates = pd.bdate_range("2022-01-03", periods=n)
    index_df = pd.DataFrame({"date": idx_dates, "close": [15_000 + i * 10 for i in range(n)]})

    return FactorContext(
        stock_id=stock_id,
        as_of=pd.Timestamp(dates[-1]),
        price_df=price_df,
        index_df=index_df,
        inst=pd.DataFrame(),
        revenue=pd.DataFrame(),
        valuation=pd.DataFrame(),
        margin=pd.DataFrame(),
        shareholding=pd.DataFrame(),
        fundamentals={},
        meta={},
    )


def _make_empty_ctx(stock_id: str = "2330") -> FactorContext:
    """Context 含空 price_df（模擬 token 無效 / 無資料）。"""
    return FactorContext(
        stock_id=stock_id,
        as_of=pd.Timestamp("2024-01-01"),
        price_df=pd.DataFrame(),
        index_df=pd.DataFrame(),
        inst=pd.DataFrame(),
        revenue=pd.DataFrame(),
        valuation=pd.DataFrame(),
        margin=pd.DataFrame(),
        shareholding=pd.DataFrame(),
        fundamentals={},
        meta={"missing": ["price_history_insufficient"]},
    )


# ── Test: 無 FINMIND_TOKEN（空資料）→ action="ERROR" ──────────────────────────


class TestEvaluateV2ErrorHandling:
    def test_empty_ctx_returns_error_not_crash(self):
        """build_context 回空 ctx → action='ERROR'，不 raise。"""
        with patch("stock_strategies.evaluate_v2.build_context", return_value=_make_empty_ctx()):
            from stock_strategies.evaluate_v2 import evaluate_v2
            result = evaluate_v2("2330", "台積電", V2_STRATEGY)
        assert result["action"] == "ERROR"
        assert isinstance(result["risk_notes"], list)
        assert len(result["risk_notes"]) > 0

    def test_build_context_exception_returns_error(self):
        """build_context 拋例外 → action='ERROR'，不 crash。"""
        with patch("stock_strategies.evaluate_v2.build_context", side_effect=RuntimeError("no token")):
            from stock_strategies.evaluate_v2 import evaluate_v2
            result = evaluate_v2("2330", "台積電", V2_STRATEGY)
        assert result["action"] == "ERROR"

    def test_error_result_has_stock_id(self):
        with patch("stock_strategies.evaluate_v2.build_context", return_value=_make_empty_ctx()):
            from stock_strategies.evaluate_v2 import evaluate_v2
            result = evaluate_v2("2454", "聯發科", V2_STRATEGY)
        assert result["stock_id"] == "2454"
        assert result["name"] == "聯發科"


# ── Test: v1 欄位向後相容 ─────────────────────────────────────────────────────


class TestEvaluateV2V1Compatibility:
    def _run(self) -> dict:
        with patch("stock_strategies.evaluate_v2.build_context", return_value=_make_rich_ctx()):
            from stock_strategies.evaluate_v2 import evaluate_v2
            return evaluate_v2("2330", "台積電", V2_STRATEGY)

    def test_all_v1_fields_present(self):
        result = self._run()
        missing = V1_FIELDS - set(result.keys())
        assert not missing, f"缺少 v1 欄位：{missing}"

    def test_action_is_valid(self):
        result = self._run()
        assert result["action"] in ("BUY", "WATCH", "SKIP", "ERROR")

    def test_signal_score_range(self):
        result = self._run()
        if result["action"] != "ERROR":
            assert 0 <= result["signal_score"] <= 100

    def test_components_has_v1_keys(self):
        result = self._run()
        if result["action"] != "ERROR":
            v1_comp_keys = {"fundamental_pass", "tech_score", "backtest_winrate", "backtest_samples"}
            assert v1_comp_keys.issubset(set(result["components"].keys()))

    def test_components_has_v2_keys(self):
        result = self._run()
        if result["action"] != "ERROR":
            assert "composite" in result["components"]
            assert "used_factors" in result["components"]

    def test_trend_has_required_keys(self):
        result = self._run()
        if result["action"] != "ERROR":
            assert {"chg_5d", "chg_20d", "vol_ratio", "above_ma20", "above_ma60"}.issubset(
                set(result["trend"].keys())
            )

    def test_regime_field_present(self):
        result = self._run()
        # regime 即使失敗也應存在（None 或 str）
        assert "regime" in result

    def test_factor_details_present(self):
        result = self._run()
        assert "factor_details" in result

    def test_llm_comment_field_present(self):
        result = self._run()
        assert "llm_comment" in result

    def test_entry_price_positive(self):
        result = self._run()
        if result["action"] != "ERROR":
            assert result["entry_price"] > 0

    def test_stop_loss_price_below_entry(self):
        result = self._run()
        if result["action"] not in ("ERROR",):
            assert result["stop_loss_price"] < result["entry_price"]


# ── Test: ENABLE_LLM_COMMENT=false → llm_comment=None ────────────────────────


class TestEvaluateV2LLMComment:
    def test_llm_comment_none_when_disabled(self):
        """預設 ENABLE_LLM_COMMENT=false → llm_comment 為 None，不呼叫 API。"""
        with patch("stock_strategies.evaluate_v2.build_context", return_value=_make_rich_ctx()):
            with patch("stock_strategies.evaluate_v2.ENABLE_LLM_COMMENT", False):
                with patch("anthropic.Anthropic") as mock_api:
                    from stock_strategies.evaluate_v2 import evaluate_v2
                    result = evaluate_v2("2330", "台積電", V2_STRATEGY)
        assert result["llm_comment"] is None
        mock_api.assert_not_called()

    def test_llm_comment_called_when_enabled(self):
        """ENABLE_LLM_COMMENT=true → _call_llm_commentator 應被呼叫。"""
        mock_content = MagicMock()
        mock_content.text = "台積電在多頭市況下動能強勁，因子分數優異。"
        mock_msg = MagicMock()
        mock_msg.content = [mock_content]
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_msg

        with patch("stock_strategies.evaluate_v2.build_context", return_value=_make_rich_ctx()):
            with patch("stock_strategies.evaluate_v2.ENABLE_LLM_COMMENT", True):
                with patch("anthropic.Anthropic", return_value=mock_client):
                    from stock_strategies.evaluate_v2 import evaluate_v2
                    result = evaluate_v2("2330", "台積電", V2_STRATEGY)

        if result["action"] != "ERROR":
            assert result["llm_comment"] is not None


# ── Test: regime 感知 ─────────────────────────────────────────────────────────


class TestEvaluateV2Regime:
    def test_regime_field_is_valid_string(self):
        with patch("stock_strategies.evaluate_v2.build_context", return_value=_make_rich_ctx()):
            from stock_strategies.evaluate_v2 import evaluate_v2
            result = evaluate_v2("2330", "台積電", V2_STRATEGY)
        if result["action"] != "ERROR":
            assert result["regime"] in ("bull", "sideways", "bear")

    def test_strategy_without_regime_overrides_no_crash(self):
        simple = {"id": "s1", "name": "簡單策略", "schema_version": "v2", "factors": []}
        with patch("stock_strategies.evaluate_v2.build_context", return_value=_make_rich_ctx()):
            from stock_strategies.evaluate_v2 import evaluate_v2
            result = evaluate_v2("2330", "台積電", simple)
        assert result["action"] in ("BUY", "WATCH", "SKIP", "ERROR")
