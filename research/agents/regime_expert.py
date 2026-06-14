"""Regime 專家：判斷市場結構並給出策略偏向。"""
from __future__ import annotations

from .base import BaseAgent


class RegimeExpert(BaseAgent):
    role = "市場結構分析師"
    system_prompt = (
        "你是台股市場結構分析師。"
        "根據大盤 regime 分類結果，分析目前市場適合哪種策略風格。"
        "只輸出 JSON，格式："
        "{\"current_regime\": str, \"regime_confidence\": float, \"strategy_bias\": str}。"
    )
