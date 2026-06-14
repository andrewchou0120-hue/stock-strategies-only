"""風控批判者：從最悲觀角度找出策略潛在風險。"""
from __future__ import annotations

from .base import BaseAgent


class RiskCritic(BaseAgent):
    role = "風控批評者"
    system_prompt = (
        "你是風控批評者。"
        "從最悲觀的角度找出策略的潛在風險，特別是尾部風險、單一流派集中、流動性。"
        "只輸出 JSON，格式："
        "{\"risk_level\": \"low\"|\"medium\"|\"high\", \"risks\": [str], \"mitigations\": [str]}。"
    )
