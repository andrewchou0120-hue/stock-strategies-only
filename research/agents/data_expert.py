"""資料專家：分析 FactorContext 的資料品質。"""
from __future__ import annotations

from .base import BaseAgent


class DataExpert(BaseAgent):
    role = "資料品質專家"
    system_prompt = (
        "你是台股量化資料品質專家。"
        "分析 FactorContext 的資料完整度，指出缺漏欄位、異常值、資料稀疏問題，"
        "建議哪些因子可靠、哪些需謹慎。"
        "只輸出 JSON，格式：{\"summary\": str, \"reliable_data\": [str], \"weak_data\": [str]}。"
    )
