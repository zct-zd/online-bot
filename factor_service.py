#!/usr/bin/env python3
"""CLI to continuously compute factors and persist them for strategy consumption."""
from __future__ import annotations

import argparse
from zoneinfo import ZoneInfo

from data_fetcher.query_model import CHConfig

from .config import ASIA_SHANGHAI, StrategyConfig
from .factor_pipeline import FactorPipeline
from .factor_store import FactorStore
from .data_provider import MarketDataProvider
from .logging_utils import setup_service_logger


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Realtime factor service")
    parser.add_argument("--symbols", default="BTCUSDT", help="Comma separated symbol list")
    parser.add_argument("--factor-name", default="cta_momentum", help="Factor identifier to run")
    parser.add_argument("--interval", type=int, default=60, help="Computation cadence in seconds")
    parser.add_argument("--timezone", default="Asia/Shanghai", help="Timezone for timestamps")
    parser.add_argument("--ch-host", default="127.0.0.1")
    parser.add_argument("--ch-port", type=int, default=9000)
    parser.add_argument("--ch-user", default="default")
    parser.add_argument("--ch-password", default="")
    parser.add_argument("--ch-database", default="default")
    parser.add_argument("--factor-table", default="cta_factor_cache", help="ClickHouse table for factor output")
    parser.add_argument("--log", default="logs/factor_service.log", help="Path to factor service log file")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    tz = ZoneInfo(args.timezone) if args.timezone else ASIA_SHANGHAI
    ch_cfg = CHConfig(
        host=args.ch_host,
        port=args.ch_port,
        user=args.ch_user,
        password=args.ch_password,
        database=args.ch_database,
    )

    cfg = StrategyConfig()
    cfg.factor_name = args.factor_name

    logger = setup_service_logger("factor_service", args.log)
    logger.info(
        "Factor service starting symbols=%s factor=%s table=%s interval=%ss",
        args.symbols,
        args.factor_name,
        args.factor_table,
        args.interval,
    )

    provider = MarketDataProvider(ch_cfg, tz)
    store = FactorStore(ch_cfg, table=args.factor_table)
    pipeline = FactorPipeline(provider, store, args.factor_name, cfg, logger=logger)

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    pipeline.run_loop(symbols, interval=args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
