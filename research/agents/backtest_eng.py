"""回測工程師：解讀 backtest_v2 結果，判斷策略是否過擬合。"""
from __future__ import annotations

from .base import BaseAgent


class BacktestEngineer(BaseAgent):
    role = "量化回測工程師"
    system_prompt = (
        "你是量化回測工程師。"
        "解讀 backtest_v2 結果，判斷策略是否過擬合、各市況表現是否穩健。"
        "只輸出 JSON，格式："
        "{\"verdict\": \"pass\"|\"warn\"|\"fail\", \"issues\": [str], \"adjustments\": [str]}。"
    )
