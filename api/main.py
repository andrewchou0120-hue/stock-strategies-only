"""FastAPI 後端

啟動：
  uv run uvicorn api.main:app --reload --port 8000

提供：
  GET    /api/health
  GET    /api/strategies              列出所有策略
  GET    /api/strategies/defaults     回傳預設參數 schema
  GET    /api/strategies/{id}         取單一策略
  POST   /api/strategies              新增 / 更新策略
  DELETE /api/strategies/{id}         刪除
  POST   /api/strategies/generate     AI 生策略 (Gemini)
  GET    /api/market                  目前大盤狀態
  GET    /api/watchlist               讀 watchlist
  POST   /api/run                     用指定策略跑一次完整評分
"""

from __future__ import annotations

import os
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from stock_strategies import loader
from stock_strategies.evaluate import evaluate
from stock_strategies.evaluate_v2 import evaluate_v2
from stock_strategies.loader import normalize_strategy_v2
from stock_strategies.market import apply_market_filter, get_market_state
from stock_strategies.sheet import read_watchlist

from api.services.ai_generator import generate_strategy_with_ai

# ── In-memory stores ──────────────────────────────────────────────────────────
_latest_signals: dict = {}          # 最新一次 /api/run 的結果快取
_research_jobs: dict[str, dict] = {}  # job_id → {status, result, error}

app = FastAPI(title="Stock Strategies API", version="1.0.0")

# CORS：dev 期間給 localhost:3000 (Next.js)
_origins_env = os.environ.get("CORS_ORIGINS", "http://localhost:3000")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins_env.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Schemas ----------


class StrategyIn(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = ""
    source: Optional[str] = "manual"
    params: dict[str, Any] = Field(default_factory=dict)


class AIGenerateIn(BaseModel):
    prompt: str = Field(..., description="使用者用自然語言描述想要的策略風格")
    name: Optional[str] = None


class RunIn(BaseModel):
    strategy_id: str
    limit: Optional[int] = Field(None, description="只跑前 N 檔（debug 用）")


# ---------- Routes ----------


@app.get("/api/health")
def health():
    return {"ok": True, "ts": int(time.time())}


@app.get("/api/strategies")
def list_strategies():
    return {"strategies": loader.list_strategies()}


@app.get("/api/strategies/defaults")
def defaults():
    return {"params": loader.param_defaults()}


@app.get("/api/strategies/{sid}")
def get_strategy(sid: str):
    s = loader.get_strategy(sid)
    if not s:
        raise HTTPException(404, f"找不到策略 {sid}")
    return s


@app.post("/api/strategies")
def save_strategy(payload: StrategyIn):
    try:
        clean = loader.save_strategy(payload.model_dump())
        return clean
    except loader.StrategyError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/strategies/{sid}")
def delete_strategy(sid: str):
    if sid in ("default", "conservative"):
        raise HTTPException(400, "預設策略不可刪除")
    ok = loader.delete_strategy(sid)
    if not ok:
        raise HTTPException(404, f"找不到策略 {sid}")
    return {"ok": True}


@app.post("/api/strategies/generate")
def generate_strategy(payload: AIGenerateIn):
    try:
        strategy = generate_strategy_with_ai(payload.prompt, name=payload.name)
        return strategy
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, f"AI 生策略失敗：{e}")


@app.get("/api/market")
def market():
    return get_market_state()


@app.get("/api/watchlist")
def watchlist():
    try:
        return {"items": read_watchlist()}
    except Exception as e:
        # 沒設定 Google Sheet 時不要整個 500
        return {"items": [], "error": str(e)}


@app.post("/api/run")
def run(payload: RunIn):
    strategy = loader.get_strategy(payload.strategy_id)
    if not strategy:
        raise HTTPException(404, f"找不到策略 {payload.strategy_id}")

    try:
        wl = read_watchlist()
    except Exception as e:
        raise HTTPException(500, f"讀取 watchlist 失敗：{e}")

    if payload.limit:
        wl = wl[: payload.limit]

    params = strategy["params"]
    market_filter_on = params.get("market_filter_enabled", True)
    if market_filter_on:
        market_state = get_market_state(int(params.get("market_filter_ma_period", 20)))
    else:
        market_state = {"bullish": True, "note": "已關閉大盤濾鏡"}

    results = []
    strategy_v2 = normalize_strategy_v2(strategy)
    use_v2 = strategy_v2.get("schema_version") == "v2" or bool(strategy_v2.get("factors"))
    for row in wl:
        sid = str(row["stock_id"])
        name = row.get("name", "")
        if use_v2:
            r = evaluate_v2(sid, name, strategy_v2)
        else:
            r = evaluate(sid, name, strategy=strategy)
        if r:
            results.append(r)
        time.sleep(0.4)

    if market_filter_on:
        downgraded = apply_market_filter(results, market_state)
    else:
        downgraded = 0

    order = {"BUY": 0, "WATCH": 1, "SKIP": 2, "ERROR": 3}
    results.sort(key=lambda x: (order.get(x.get("action"), 4), -x.get("signal_score", 0)))

    payload = {
        "strategy": {"id": strategy["id"], "name": strategy["name"]},
        "market": market_state,
        "downgraded": downgraded,
        "summary": {
            "total": len(results),
            "buy": sum(1 for r in results if r.get("action") == "BUY"),
            "watch": sum(1 for r in results if r.get("action") == "WATCH"),
            "skip": sum(1 for r in results if r.get("action") == "SKIP"),
            "error": sum(1 for r in results if r.get("action") == "ERROR"),
        },
        "results": results,
        "ts": int(time.time()),
    }
    _latest_signals.update(payload)
    return payload


# ── V2 新端點 ─────────────────────────────────────────────────────────────────


@app.get("/api/factors")
def list_factors_endpoint(school: Optional[str] = None):
    """列出所有 29 因子（含 school / description）。"""
    from stock_strategies.factors import list_factors
    return {"factors": list_factors(school=school)}


@app.get("/api/regime")
def current_regime():
    """目前大盤 regime（bull / sideways / bear）。"""
    try:
        from stock_strategies import datasources as ds
        from stock_strategies.regime import regime_classify
        import pandas as pd
        from datetime import date

        today = str(date.today())
        start = "2023-01-01"
        index_df = ds.get_index_history("TAIEX", start)
        if index_df is None or index_df.empty:
            return {"regime": "sideways", "note": "大盤資料不可用"}
        regime = regime_classify(index_df, pd.Timestamp(today))
        return {"regime": regime, "as_of": today}
    except Exception as e:
        return {"regime": "sideways", "error": str(e)}


@app.get("/api/signals/latest")
def signals_latest():
    """最新一次 /api/run 的快取結果（尚未跑過則回空）。"""
    if not _latest_signals:
        return {"results": [], "summary": {}, "note": "尚未執行過選股，請先呼叫 POST /api/run"}
    return _latest_signals


class ResearchIn(BaseModel):
    stock_ids: list[str]
    as_of: Optional[str] = None
    output_path: Optional[str] = None


def _run_research_job(job_id: str, stock_ids: list[str], as_of: str, output_path: Optional[str]) -> None:
    """背景執行 run_research，結果存入 _research_jobs。"""
    _research_jobs[job_id]["status"] = "running"
    try:
        from research.workflow import run_research
        result = run_research(stock_ids, as_of=as_of, output_path=output_path)
        _research_jobs[job_id].update({"status": "done", "result": result})
    except Exception as e:
        _research_jobs[job_id].update({"status": "failed", "error": str(e)})


@app.post("/api/research")
def trigger_research(payload: ResearchIn, background_tasks: BackgroundTasks):
    """觸發多 AI 研發 Workflow（非同步，立即回傳 job_id）。"""
    from datetime import date
    job_id = uuid.uuid4().hex[:12]
    as_of = payload.as_of or str(date.today())
    _research_jobs[job_id] = {"status": "pending", "result": None, "error": None}
    background_tasks.add_task(
        _run_research_job, job_id, payload.stock_ids, as_of, payload.output_path
    )
    return {"job_id": job_id, "status": "pending", "stock_ids": payload.stock_ids, "as_of": as_of}


@app.get("/api/research/status/{job_id}")
def research_status(job_id: str):
    """查詢研發任務進度。"""
    job = _research_jobs.get(job_id)
    if job is None:
        raise HTTPException(404, f"找不到 job_id: {job_id}")
    return {"job_id": job_id, **job}


@app.get("/api/performance")
def performance():
    """從 Google Sheet 讀取 Performance 分頁。"""
    try:
        from stock_strategies.sheet import read_performance
        from stock_strategies.performance import summary as perf_summary
        data = read_performance()
        stats = perf_summary(data) if data else {}
        return {"records": data, "summary": stats}
    except Exception as e:
        return {"records": [], "summary": {}, "error": str(e)}
