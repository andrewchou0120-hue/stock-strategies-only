"""
CLI 入口：多 AI 專家研發 Workflow。

使用方式：
  uv run python research/run_research.py --stocks 2330,2454,3711
  uv run python research/run_research.py --stocks 2330 --as-of 2024-06-28
  uv run python research/run_research.py --stocks 2330 --dry-run
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="台股多 AI 專家選股研發 Workflow")
    parser.add_argument(
        "--stocks", required=True,
        help="逗號分隔的股票代碼，例如 2330,2454,3711",
    )
    parser.add_argument(
        "--as-of", dest="as_of", default=str(date.today()),
        help="資料截止日（YYYY-MM-DD），預設今日",
    )
    parser.add_argument(
        "--output", default=None,
        help="輸出 v2 策略 JSON 路徑，例如 strategies/research_v2.json",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="只印出結果，不存檔、不呼叫 FinMind（使用空 context）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    stock_ids = [s.strip() for s in args.stocks.split(",") if s.strip()]

    if args.dry_run:
        # 在 dry-run 模式下，mock build_context 避免 FinMind 呼叫
        import pandas as pd
        from stock_strategies.context import FactorContext
        from unittest.mock import patch

        dummy_ctx = FactorContext(
            stock_id="DUMMY", as_of=pd.Timestamp(args.as_of),
            price_df=pd.DataFrame(), index_df=pd.DataFrame(),
            inst=pd.DataFrame(), revenue=pd.DataFrame(),
            valuation=pd.DataFrame(), margin=pd.DataFrame(),
            shareholding=pd.DataFrame(), fundamentals={}, meta={},
        )
        with patch("research.workflow.build_context", return_value=dummy_ctx):
            from research.workflow import run_research
            result = run_research(stock_ids, as_of=args.as_of, output_path=args.output)
    else:
        from research.workflow import run_research
        result = run_research(stock_ids, as_of=args.as_of, output_path=args.output)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
