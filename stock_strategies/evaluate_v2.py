"""
V2 評分引擎。

evaluate_v2(stock_id, name, strategy) -> dict

流程：
1. build_context(stock_id, as_of=today)
2. 判 regime（regime_classify）
3. resolve_params_for_regime → 取得此 regime 下的門檻
4. compute_all_factors(ctx, strategy["factors"], params)
5. 計算 signal_score = composite * 100
6. 套用 regime 門檻判 BUY/WATCH/SKIP
7. call_llm_commentator（ENABLE_LLM_COMMENT=true 才跑）
8. 回傳格式與舊 evaluate 相容 + 新增 regime / factor_details / llm_comment
"""
from __future__ import annotations

import json
import logging
from datetime import datetime

import pandas as pd

from .config import CONFIG, ENABLE_LLM_COMMENT, LLM_COMMENT_MODEL, MIN_PRICE_ROWS
from .context import build_context
from .factors import compute_all_factors
from .loader import normalize_strategy_v2, resolve_params_for_regime, get_current_regime

logger = logging.getLogger(__name__)

# v1 欄位白名單，用於相容性檢查
_V1_TOP_LEVEL_FIELDS = {
    "stock_id", "name", "date", "strategy_id", "risk_notes",
    "action", "signal_score", "components", "trend",
    "entry_price", "stop_loss_price", "target_price",
    "risk_reward_ratio", "position_size_pct", "entry_rule",
}


def _call_llm_commentator(ctx, factors_result: dict, regime: str) -> str | None:
    """呼叫 Anthropic 產「專家紀要」風格個股評語（100 字內，繁體中文）。"""
    try:
        import anthropic
        client = anthropic.Anthropic()
        system = (
            f"你是台股策略分析師，用繁體中文寫一段 100 字內的個股評語，"
            f"說明此股在目前{regime}市況下的選股理由，語氣像機構研究員，"
            "不要提具體買賣建議，不要捏造數字。"
        )
        payload = {
            "stock_id": ctx.stock_id,
            "regime": regime,
            "factors_used": factors_result.get("used", []),
        }
        msg = client.messages.create(
            model=LLM_COMMENT_MODEL,
            max_tokens=300,
            system=system,
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        return msg.content[0].text.strip()
    except Exception:
        logger.warning("LLM commentator 失敗", exc_info=True)
        return None


def evaluate_v2(
    stock_id: str,
    name: str,
    strategy: dict,
    as_of: str | None = None,
) -> dict:
    """V2 評分引擎，回傳與 v1 evaluate 相容的 dict + 新增 v2 欄位。"""
    today = as_of or datetime.now().strftime("%Y-%m-%d")

    result: dict = {
        "stock_id": stock_id,
        "name": name,
        "date": today,
        "strategy_id": strategy.get("id", "v2"),
        "risk_notes": [],
        # v2 新增欄位
        "regime": None,
        "factor_details": None,
        "llm_comment": None,
    }

    try:
        strategy_v2 = normalize_strategy_v2(strategy)

        ctx = build_context(stock_id, today)

        if ctx.price_df is None or len(ctx.price_df) < MIN_PRICE_ROWS:
            result["action"] = "ERROR"
            result["risk_notes"].append("價格資料不足（可能是 token 無效或新股）")
            return result

        regime = get_current_regime(strategy_v2, ctx)
        result["regime"] = regime

        params = resolve_params_for_regime(strategy_v2, regime)

        factor_list = strategy_v2.get("factors", [])
        factors_result = compute_all_factors(ctx, factor_list, params)
        result["factor_details"] = factors_result

        composite = factors_result["composite"]
        signal_score = round(composite * 100, 1)

        min_score = float(params.get("min_total_score_for_buy", CONFIG["min_total_score_for_buy"]))
        if signal_score >= min_score:
            action = "BUY"
        elif signal_score >= 50:
            action = "WATCH"
        else:
            action = "SKIP"

        if ENABLE_LLM_COMMENT:
            result["llm_comment"] = _call_llm_commentator(ctx, factors_result, regime)

        # ── 價格 & 進場資訊 ──
        latest = ctx.price_df.iloc[-1]
        entry = float(latest["close"])
        stop = float(params.get("stop_loss", CONFIG["stop_loss"]))
        target = float(params.get("target_return", CONFIG["target_return"]))
        hold_days = int(params.get("hold_days", CONFIG["hold_days"]))
        rr = round(target / stop, 2) if stop > 0 else 0
        position_pct = round(min(2.0 / (stop * 100) * 100, 20.0), 1) if stop > 0 else 0

        # ── trend ──
        px = ctx.price_df
        chg_5d = (float(latest["close"]) / float(px.iloc[-6]["close"]) - 1) * 100 if len(px) >= 6 else 0.0
        chg_20d = (float(latest["close"]) / float(px.iloc[-21]["close"]) - 1) * 100 if len(px) >= 21 else 0.0
        vol_5 = float(pd.to_numeric(px["volume"].iloc[-5:], errors="coerce").mean()) if "volume" in px.columns else 0.0
        vol_20 = float(pd.to_numeric(px["volume"].iloc[-20:], errors="coerce").mean()) if "volume" in px.columns else 0.0
        vol_ratio = vol_5 / vol_20 if vol_20 > 0 else 1.0
        high_col = px["high"] if "high" in px.columns else px["close"]
        high_252 = float(pd.to_numeric(high_col.iloc[-252:], errors="coerce").max()) if len(px) >= 60 else float(pd.to_numeric(high_col, errors="coerce").max())
        pct_from_high = (entry / high_252 - 1) * 100 if high_252 > 0 else 0.0
        ma20_val = latest.get("ma20") if hasattr(latest, "get") else latest["ma20"] if "ma20" in latest.index else float("nan")
        ma60_val = latest.get("ma60") if hasattr(latest, "get") else latest["ma60"] if "ma60" in latest.index else float("nan")
        above_ma20 = bool(entry > float(ma20_val)) if pd.notna(ma20_val) else False
        above_ma60 = bool(entry > float(ma60_val)) if pd.notna(ma60_val) else False

        if factors_result["missing"]:
            result["risk_notes"].append(f"因子缺料：{factors_result['missing']}")

        result.update({
            "action": action,
            "signal_score": signal_score,
            "components": {
                # v1 相容欄位
                "fundamental_pass": None,
                "eps_min": None,
                "roe_min": None,
                "tech_score": None,
                "tech_signals": {},
                "backtest_winrate": None,
                "backtest_samples": 0,
                "volume_patterns": [],
                "volume_details": {},
                "volume_bonus": 0,
                "volume_verdict": "中性",
                # v2 欄位
                "composite": round(composite, 4),
                "used_factors": factors_result["used"],
                "missing_factors": factors_result["missing"],
            },
            "trend": {
                "chg_5d": round(chg_5d, 2),
                "chg_20d": round(chg_20d, 2),
                "vol_ratio": round(vol_ratio, 2),
                "pct_from_high": round(pct_from_high, 1),
                "above_ma20": above_ma20,
                "above_ma60": above_ma60,
            },
            "entry_price": entry,
            "stop_loss_price": round(entry * (1 - stop), 2),
            "target_price": round(entry * (1 + target), 2),
            "risk_reward_ratio": rr,
            "position_size_pct": position_pct,
            "entry_rule": (
                f"明日以開盤價進場，停損 -{stop*100:.0f}% / "
                f"停利 +{target*100:.0f}%（{regime} 市況，持有 {hold_days} 日）"
            ),
        })
        return result

    except Exception as e:
        logger.warning("evaluate_v2(%s) 失敗: %s", stock_id, e, exc_info=True)
        result["action"] = "ERROR"
        result["risk_notes"].append(f"錯誤: {str(e)[:80]}")
        return result
