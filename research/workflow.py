"""
主流程：對一批股票跑完整研發流程，產出 v2 策略。

使用方式：
  python research/run_research.py --stocks 2330,2454,3711 --output strategies/research_v2.json
"""
from __future__ import annotations

import dataclasses
import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import pandas as pd

from stock_strategies.context import build_context, FactorContext
from stock_strategies.factors import compute_all_factors, list_factors
from stock_strategies.backtest_v2 import backtest_v2, BacktestV2Result
from stock_strategies.regime import regime_classify

from .agents.data_expert import DataExpert
from .agents.regime_expert import RegimeExpert
from .agents.analysts import SchoolAnalyst, SCHOOLS
from .agents.backtest_eng import BacktestEngineer
from .agents.risk_critic import RiskCritic
from .agents.chief import ChiefStrategist

logger = logging.getLogger(__name__)


# ── helpers ───────────────────────────────────────────────────────────────────


def _ctx_meta(ctx: FactorContext) -> dict:
    """Context metadata summary for DataExpert — no raw data passed."""
    def _shape(df) -> str:
        if df is None or (hasattr(df, "empty") and df.empty):
            return "empty"
        return f"{len(df)} rows"

    def _null_pct(df, col: str = "close") -> float | None:
        if df is None or (hasattr(df, "empty") and df.empty):
            return None
        if col not in df.columns:
            return None
        return round(float(df[col].isna().mean()), 3)

    return {
        "stock_id": ctx.stock_id,
        "as_of": str(ctx.as_of.date()),
        "price_rows": _shape(ctx.price_df),
        "price_close_null_pct": _null_pct(ctx.price_df),
        "inst_rows": _shape(ctx.inst),
        "revenue_rows": _shape(ctx.revenue),
        "valuation_rows": _shape(ctx.valuation),
        "margin_rows": _shape(ctx.margin),
        "shareholding_rows": _shape(ctx.shareholding),
        "missing": ctx.meta.get("missing", []),
    }


def _index_summary(ctx: FactorContext) -> dict:
    """Recent index trend summary for RegimeExpert."""
    idx = ctx.index_df
    if idx is None or (hasattr(idx, "empty") and idx.empty):
        return {"regime": "sideways", "recent_60d": []}
    regime = regime_classify(idx, ctx.as_of)
    closes = []
    if "close" in idx.columns and "date" in idx.columns:
        sub = idx[idx["date"] <= ctx.as_of].tail(60)
        closes = [round(float(v), 2) for v in sub["close"].tolist()]
    return {"regime": regime, "recent_60d_closes": closes[-5:]}  # keep payload small


def _collect_factors(analyst_outputs: list[dict]) -> list[dict]:
    """Flatten recommended_factors from all analysts into one list."""
    factors: list[dict] = []
    for out in analyst_outputs:
        for f in out.get("recommended_factors", []):
            if "name" in f and "weight" in f:
                factors.append({"name": f["name"], "weight": float(f["weight"])})
    return factors


def _serialize_backtest(result: BacktestV2Result) -> dict:
    """Convert BacktestV2Result dataclass to plain dict for JSON serialisation."""
    return dataclasses.asdict(result)


# ── main workflow ─────────────────────────────────────────────────────────────


def run_research(
    stock_ids: list[str],
    as_of: str,
    output_path: str | None = None,
) -> dict:
    """
    1. 對每檔股票建 FactorContext + 算 29 因子
    2. 跑 backtest_v2
    3. 依序呼叫各 Agent（7 流派 Analyst 可 parallel）
    4. Chief 整合 → 存 JSON
    5. 回傳 v2 策略 dict
    """
    as_of_ts = pd.Timestamp(as_of)

    # Step 1: Build contexts
    contexts: dict[str, FactorContext] = {}
    for sid in stock_ids:
        logger.info("建立 FactorContext: %s", sid)
        try:
            ctx = build_context(sid, as_of)
        except Exception:
            logger.warning("build_context(%s) 失敗，改用空 ctx", sid, exc_info=True)
            ctx = FactorContext(
                stock_id=sid, as_of=as_of_ts,
                price_df=pd.DataFrame(), index_df=pd.DataFrame(),
                inst=pd.DataFrame(), revenue=pd.DataFrame(),
                valuation=pd.DataFrame(), margin=pd.DataFrame(),
                shareholding=pd.DataFrame(), fundamentals={}, meta={},
            )
        contexts[sid] = ctx

    first_ctx = next(iter(contexts.values()))

    # Step 2: DataExpert
    logger.info("[DataExpert] 資料品質分析")
    data_meta = {sid: _ctx_meta(ctx) for sid, ctx in contexts.items()}
    data_out = DataExpert().run({"stocks": data_meta})

    # Step 3: RegimeExpert
    logger.info("[RegimeExpert] 市場結構分析")
    regime_out = RegimeExpert().run(_index_summary(first_ctx))

    # Step 4: 7 流派 Analyst（parallel）
    logger.info("[Analysts] 7 流派並行分析")
    school_inputs = {
        school: {
            "school": school,
            "factors": list_factors(school=school),
            "regime": regime_out,
            "data_quality": data_out,
        }
        for school in SCHOOLS
    }

    analyst_results: list[dict] = []
    with ThreadPoolExecutor(max_workers=7) as pool:
        future_to_school = {
            pool.submit(SchoolAnalyst(school).run, inp): school
            for school, inp in school_inputs.items()
        }
        for future in as_completed(future_to_school):
            school = future_to_school[future]
            try:
                analyst_results.append(future.result())
            except Exception:
                logger.warning("[Analyst:%s] 失敗", school, exc_info=True)
                analyst_results.append({"school": school, "recommended_factors": [], "regime_adjustment": {}})

    # Step 5: backtest_v2 (首選因子)
    logger.info("[BacktestEngineer] 回測解讀")
    factors_for_bt = _collect_factors(analyst_results) or []
    bt_results: dict[str, Any] = {}
    for sid, ctx in contexts.items():
        try:
            bt_result = backtest_v2(ctx, factors_for_bt, {})
            bt_results[sid] = _serialize_backtest(bt_result)
        except Exception:
            logger.warning("backtest_v2(%s) 失敗", sid, exc_info=True)
            bt_results[sid] = {}

    bt_eng_out = BacktestEngineer().run({"results": bt_results, "factors": factors_for_bt})

    # Step 6: RiskCritic
    logger.info("[RiskCritic] 風控審查")
    risk_out = RiskCritic().run({
        "analyst_outputs": analyst_results,
        "backtest_verdict": bt_eng_out,
        "regime": regime_out,
    })

    # Step 7: Chief — 整合輸出 v2 策略
    logger.info("[ChiefStrategist] 整合策略")
    chief_input = {
        "data_quality": data_out,
        "regime": regime_out,
        "analysts": analyst_results,
        "backtest": bt_eng_out,
        "risk": risk_out,
        "stock_ids": stock_ids,
    }
    chief_out = ChiefStrategist().run(chief_input)

    # Ensure schema_version is set
    chief_out.setdefault("schema_version", "v2")
    chief_out.setdefault("factors", [])

    # Step 8: Save output
    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(
            json.dumps(chief_out, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("已存 v2 策略 → %s", output_path)

    return chief_out
