"""7 流派分析師 — 每個流派一個 SchoolAnalyst 實例。"""
from __future__ import annotations

from .base import BaseAgent

SCHOOLS = ("value", "growth", "momentum", "chips", "revenue", "reversal", "breakout")

_SCHOOL_DESCRIPTIONS = {
    "value":     "價值派",
    "growth":    "成長派",
    "momentum":  "動能派",
    "chips":     "籌碼派",
    "revenue":   "營收派",
    "reversal":  "反轉派",
    "breakout":  "突破派",
}


class SchoolAnalyst(BaseAgent):
    """單一流派分析師。"""

    def __init__(self, school: str) -> None:
        super().__init__()
        self.school = school
        label = _SCHOOL_DESCRIPTIONS.get(school, school)
        self.role = f"{label}分析師"
        self.system_prompt = (
            f"你是{label}（{school}）派分析師。"
            "根據該流派的因子計算結果，設計最佳因子組合和權重。"
            "只輸出 JSON，格式："
            "{\"school\": str, "
            "\"recommended_factors\": [{\"name\": str, \"weight\": float, \"reason\": str}], "
            "\"regime_adjustment\": {}}。"
        )


# 預先建立 7 個分析師（workflow 直接取用）
SCHOOL_ANALYSTS: dict[str, SchoolAnalyst] = {}


def _build_analysts() -> None:
    for s in SCHOOLS:
        SCHOOL_ANALYSTS[s] = SchoolAnalyst(s)


_build_analysts()
