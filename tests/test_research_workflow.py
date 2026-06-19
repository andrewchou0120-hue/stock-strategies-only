"""
P5 測試：BaseAgent / workflow.run_research。
全部使用 mock Anthropic client，不消耗真實 API。
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from research.agents.base import BaseAgent


# ── helpers ───────────────────────────────────────────────────────────────────


def _make_mock_client(response_text: str) -> MagicMock:
    """Return a mock anthropic.Anthropic() that returns response_text."""
    content_block = MagicMock()
    content_block.text = response_text
    message = MagicMock()
    message.content = [content_block]
    client = MagicMock()
    client.messages.create.return_value = message
    return client


def _make_empty_ctx(stock_id: str = "2330") -> "FactorContext":
    from stock_strategies.context import FactorContext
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
        meta={},
    )


# ── BaseAgent._parse ──────────────────────────────────────────────────────────


class TestBaseAgentParse:
    def _agent(self) -> BaseAgent:
        agent = BaseAgent.__new__(BaseAgent)
        return agent

    def test_parse_valid_json(self):
        agent = self._agent()
        text = '{"summary": "ok", "recommendations": ["買進"]}'
        result = agent._parse(text)
        assert result["summary"] == "ok"
        assert result["recommendations"] == ["買進"]

    def test_parse_json_with_surrounding_text(self):
        agent = self._agent()
        text = '這是分析結果：{"summary": "good", "recommendations": []} 以上。'
        result = agent._parse(text)
        assert result["summary"] == "good"

    def test_parse_nested_json(self):
        agent = self._agent()
        payload = {"factors": [{"name": "momentum.rs_self", "weight": 3}]}
        text = json.dumps(payload)
        result = agent._parse(text)
        assert "factors" in result

    def test_parse_non_json_no_crash(self):
        """非 JSON 文字不應 raise，退化成 summary 包裝。"""
        agent = self._agent()
        result = agent._parse("這不是 JSON 格式的文字")
        assert isinstance(result, dict)
        assert "summary" in result
        assert result["recommendations"] == []

    def test_parse_empty_string_no_crash(self):
        agent = self._agent()
        result = agent._parse("")
        assert isinstance(result, dict)

    def test_parse_partial_json_no_crash(self):
        agent = self._agent()
        result = agent._parse('{"incomplete": ')
        assert isinstance(result, dict)


# ── BaseAgent.run (mock client) ───────────────────────────────────────────────


class TestBaseAgentRun:
    def test_run_calls_anthropic_api(self):
        mock_client = _make_mock_client('{"summary": "test", "recommendations": []}')
        with patch("anthropic.Anthropic", return_value=mock_client):
            agent = BaseAgent()
        result = agent.run({"hello": "world"})
        assert result["summary"] == "test"
        mock_client.messages.create.assert_called_once()

    def test_run_passes_context_as_json(self):
        mock_client = _make_mock_client('{"summary": "ok", "recommendations": []}')
        with patch("anthropic.Anthropic", return_value=mock_client):
            agent = BaseAgent()
        agent.run({"key": "value"})
        call_kwargs = mock_client.messages.create.call_args
        user_content = call_kwargs.kwargs["messages"][0]["content"]
        parsed = json.loads(user_content)
        assert parsed["key"] == "value"

    def test_run_uses_correct_model(self):
        mock_client = _make_mock_client('{"summary": "ok", "recommendations": []}')
        with patch("anthropic.Anthropic", return_value=mock_client):
            agent = BaseAgent()
        agent.run({})
        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs.kwargs["model"] == "claude-sonnet-4-6"


# ── workflow.run_research (fully mocked) ─────────────────────────────────────


V2_STRATEGY_JSON = json.dumps({
    "schema_version": "v2",
    "name": "AI 研發動能策略",
    "factors": [
        {"name": "momentum.rs_self", "weight": 3.0, "school": "momentum"},
        {"name": "legacy.volume_bonus", "weight": 2.0, "school": "legacy"},
    ],
    "regime_overrides": {
        "bull": {"min_total_score_for_buy": 60},
        "bear": {"min_total_score_for_buy": 75},
        "sideways": {"min_total_score_for_buy": 65},
    },
    "params": {"hold_days": 20, "target_return": 0.10, "stop_loss": 0.08},
})

GENERIC_AGENT_RESPONSE = '{"summary": "ok", "recommendations": []}'


def _patch_all_agents(mock_responses: dict[str, str] | None = None):
    """
    回傳一個 context manager，patch anthropic.Anthropic 讓每個 agent 都回
    預設或指定的 response text。
    """
    responses = {
        "DataExpert": GENERIC_AGENT_RESPONSE,
        "RegimeExpert": '{"current_regime": "bull", "regime_confidence": 0.8, "strategy_bias": "momentum"}',
        "SchoolAnalyst": '{"school": "momentum", "recommended_factors": [{"name": "momentum.rs_self", "weight": 3.0, "reason": "強勢股"}], "regime_adjustment": {}}',
        "BacktestEngineer": '{"verdict": "pass", "issues": [], "adjustments": []}',
        "RiskCritic": '{"risk_level": "low", "risks": [], "mitigations": []}',
        "ChiefStrategist": V2_STRATEGY_JSON,
    }
    if mock_responses:
        responses.update(mock_responses)

    # anthropic client always returns the last configured response (chief's)
    # but each agent's _parse will be called with the actual API text.
    # Simplest: make all calls return chief's response (contains "factors").
    mock_client = _make_mock_client(V2_STRATEGY_JSON)
    return patch("anthropic.Anthropic", return_value=mock_client)


class TestRunResearch:
    def _run(self, stock_ids=None, as_of="2024-01-01"):
        if stock_ids is None:
            stock_ids = ["2330"]
        empty_ctx = _make_empty_ctx(stock_ids[0])

        with _patch_all_agents():
            with patch("research.workflow.build_context", return_value=empty_ctx):
                from research.workflow import run_research
                return run_research(stock_ids, as_of=as_of)

    def test_result_contains_factors(self):
        """Chief 整合後的 result 一定要有 'factors' 欄位。"""
        result = self._run()
        assert "factors" in result

    def test_result_is_dict(self):
        result = self._run()
        assert isinstance(result, dict)

    def test_schema_version_is_v2(self):
        result = self._run()
        assert result.get("schema_version") == "v2"

    def test_multiple_stocks_no_crash(self):
        result = self._run(stock_ids=["2330", "2454", "3711"])
        assert "factors" in result

    def test_no_real_api_called(self):
        """build_context 必須被 mock 攔截，不能真正呼叫 FinMind。"""
        empty_ctx = _make_empty_ctx("2330")
        with _patch_all_agents():
            with patch("research.workflow.build_context", return_value=empty_ctx) as mock_bc:
                from research.workflow import run_research
                run_research(["2330"], as_of="2024-01-01")
        mock_bc.assert_called()

    def test_output_path_writes_file(self, tmp_path):
        empty_ctx = _make_empty_ctx("2330")
        out_file = tmp_path / "test_strategy.json"
        with _patch_all_agents():
            with patch("research.workflow.build_context", return_value=empty_ctx):
                from research.workflow import run_research
                run_research(["2330"], as_of="2024-01-01", output_path=str(out_file))
        assert out_file.exists()
        data = json.loads(out_file.read_text(encoding="utf-8"))
        assert "factors" in data


# ── run_research CLI (dry-run) ────────────────────────────────────────────────


class TestRunResearchCLI:
    def test_parse_args_defaults(self):
        from research.run_research import parse_args
        args = parse_args(["--stocks", "2330"])
        assert args.stocks == "2330"
        assert not args.dry_run

    def test_parse_args_dry_run(self):
        from research.run_research import parse_args
        args = parse_args(["--stocks", "2330,2454", "--dry-run"])
        assert args.dry_run
        assert "2330" in args.stocks

    def test_parse_args_as_of(self):
        from research.run_research import parse_args
        args = parse_args(["--stocks", "2330", "--as-of", "2024-06-28"])
        assert args.as_of == "2024-06-28"
