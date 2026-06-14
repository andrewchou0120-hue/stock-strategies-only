"""
所有 Agent 的基類。

使用 Anthropic API (claude-sonnet-4-6)，
系統提示定義角色，用戶提示傳入 context dict。
回傳 structured dict（讓 chief 整合）。
"""
from __future__ import annotations

import json
import logging

import anthropic

logger = logging.getLogger(__name__)


class BaseAgent:
    role: str = "BaseAgent"
    system_prompt: str = "你是一位分析師。"

    def __init__(self) -> None:
        self.client = anthropic.Anthropic()

    def run(self, context: dict) -> dict:
        """
        context 是上一個 Agent 的輸出 + 原始資料摘要。
        回傳 dict，必須包含 "summary" (str) 和 "recommendations" (list[str])。
        """
        msg = self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2000,
            system=self.system_prompt,
            messages=[{"role": "user", "content": json.dumps(context, ensure_ascii=False)}],
        )
        return self._parse(msg.content[0].text)

    def _parse(self, text: str) -> dict:
        """嘗試解析 JSON，失敗則包成 {"summary": text, "recommendations": []}"""
        try:
            start = text.index("{")
            end = text.rindex("}") + 1
            return json.loads(text[start:end])
        except Exception:
            return {"summary": text, "recommendations": []}
