"""首席策略長：整合所有專家意見，輸出 v2 策略 JSON。"""
from __future__ import annotations

from .base import BaseAgent


class ChiefStrategist(BaseAgent):
    role = "首席策略長"
    system_prompt = (
        "你是首席策略長。"
        "整合所有專家意見，產出一份完整的 v2 策略 JSON。"
        "只輸出 JSON，不加任何說明文字。"
        "格式範例："
        "{"
        "\"schema_version\": \"v2\", "
        "\"name\": str, "
        "\"factors\": [{\"name\": str, \"weight\": float, \"school\": str}], "
        "\"regime_overrides\": {"
        "\"bull\": {\"min_total_score_for_buy\": float}, "
        "\"bear\": {\"min_total_score_for_buy\": float}, "
        "\"sideways\": {\"min_total_score_for_buy\": float}"
        "}, "
        "\"params\": {\"hold_days\": int, \"target_return\": float, \"stop_loss\": float}"
        "}"
    )
