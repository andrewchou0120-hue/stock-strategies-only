"""
P7 後端 API 測試。
使用 FastAPI TestClient，mock 外部 IO（FinMind / Google Sheet / Anthropic）。
"""
from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api.main import app, _latest_signals, _research_jobs

client = TestClient(app)


# ── helpers ───────────────────────────────────────────────────────────────────


def _clear_stores():
    _latest_signals.clear()
    _research_jobs.clear()


# ── /api/health ───────────────────────────────────────────────────────────────


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


# ── /api/factors ──────────────────────────────────────────────────────────────


class TestFactorsEndpoint:
    def test_returns_factors_list(self):
        r = client.get("/api/factors")
        assert r.status_code == 200
        data = r.json()
        assert "factors" in data
        assert isinstance(data["factors"], list)

    def test_factors_not_empty(self):
        r = client.get("/api/factors")
        assert len(r.json()["factors"]) > 0

    def test_each_factor_has_name_school(self):
        r = client.get("/api/factors")
        for f in r.json()["factors"]:
            assert "name" in f
            assert "school" in f

    def test_filter_by_school(self):
        r = client.get("/api/factors?school=momentum")
        assert r.status_code == 200
        factors = r.json()["factors"]
        assert all(f["school"] == "momentum" for f in factors)

    def test_unknown_school_returns_empty(self):
        r = client.get("/api/factors?school=nonexistent_school")
        assert r.status_code == 200
        assert r.json()["factors"] == []


# ── /api/regime ───────────────────────────────────────────────────────────────


class TestRegimeEndpoint:
    def test_returns_regime_field(self):
        import pandas as pd
        mock_index = pd.DataFrame({
            "date": pd.bdate_range("2022-01-03", periods=200),
            "close": [15000 + i * 10 for i in range(200)],
        })
        with patch("stock_strategies.datasources.get_index_history", return_value=mock_index):
            r = client.get("/api/regime")
        assert r.status_code == 200
        data = r.json()
        assert "regime" in data
        assert data["regime"] in ("bull", "sideways", "bear")

    def test_regime_has_as_of(self):
        import pandas as pd
        mock_index = pd.DataFrame({
            "date": pd.bdate_range("2022-01-03", periods=200),
            "close": [15000 + i * 10 for i in range(200)],
        })
        with patch("stock_strategies.datasources.get_index_history", return_value=mock_index):
            r = client.get("/api/regime")
        assert "as_of" in r.json()

    def test_regime_fallback_on_error(self):
        with patch("stock_strategies.datasources.get_index_history", side_effect=Exception("no data")):
            r = client.get("/api/regime")
        assert r.status_code == 200
        assert r.json()["regime"] == "sideways"


# ── /api/signals/latest ───────────────────────────────────────────────────────


class TestSignalsLatestEndpoint:
    def setup_method(self):
        _clear_stores()

    def test_empty_before_run(self):
        r = client.get("/api/signals/latest")
        assert r.status_code == 200
        data = r.json()
        assert data["results"] == []
        assert "note" in data

    def test_returns_cached_after_populated(self):
        _latest_signals.update({"results": [{"stock_id": "2330", "action": "BUY"}], "summary": {}})
        r = client.get("/api/signals/latest")
        assert r.status_code == 200
        assert len(r.json()["results"]) == 1


# ── /api/research ─────────────────────────────────────────────────────────────


class TestResearchEndpoint:
    def setup_method(self):
        _clear_stores()

    def test_trigger_returns_job_id(self):
        r = client.post("/api/research", json={"stock_ids": ["2330"]})
        assert r.status_code == 200
        data = r.json()
        assert "job_id" in data
        assert data["status"] == "pending"

    def test_status_endpoint_found(self):
        r_post = client.post("/api/research", json={"stock_ids": ["2330"]})
        job_id = r_post.json()["job_id"]
        # Give background task a moment
        time.sleep(0.05)
        r = client.get(f"/api/research/status/{job_id}")
        assert r.status_code == 200
        assert "status" in r.json()

    def test_status_not_found(self):
        r = client.get("/api/research/status/nonexistent_job_id")
        assert r.status_code == 404

    def test_job_id_is_unique(self):
        r1 = client.post("/api/research", json={"stock_ids": ["2330"]})
        r2 = client.post("/api/research", json={"stock_ids": ["2330"]})
        assert r1.json()["job_id"] != r2.json()["job_id"]


# ── /api/performance ──────────────────────────────────────────────────────────


class TestPerformanceEndpoint:
    def test_returns_records_and_summary(self):
        with patch("stock_strategies.sheet.read_performance", return_value=[]):
            r = client.get("/api/performance")
        assert r.status_code == 200
        data = r.json()
        assert "records" in data
        assert "summary" in data

    def test_graceful_on_sheet_error(self):
        with patch("stock_strategies.sheet.read_performance", side_effect=Exception("no sheet")):
            r = client.get("/api/performance")
        assert r.status_code == 200
        data = r.json()
        assert "error" in data
        assert data["records"] == []


# ── 現有端點不受影響 ────────────────────────────────────────────────────────────


def test_existing_strategies_endpoint():
    r = client.get("/api/strategies")
    assert r.status_code == 200
    assert "strategies" in r.json()


def test_existing_market_endpoint():
    with patch("stock_strategies.market.get_market_state", return_value={"bullish": True, "note": "mock"}):
        r = client.get("/api/market")
    assert r.status_code == 200
