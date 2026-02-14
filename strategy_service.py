#!/usr/bin/env python3
"""Realtime strategy loop that mirrors the data/factor services."""
from __future__ import annotations

import argparse
import logging
import math
import time
from typing import Sequence
from zoneinfo import ZoneInfo

from data_fetcher.query_model import CHConfig

from .config import ASIA_SHANGHAI, FactorConfig, RiskConfig, StrategyConfig
from .data_provider import MarketDataProvider
from .engine import StrategyEngine
from .factor_store import FactorStore
from .logging_utils import setup_service_logger
from .models import RiskState


class StrategyService:
    """Continuously generates execution plans and logs key stats."""

    def __init__(self, engine: StrategyEngine, logger: logging.Logger) -> None:
        self.engine = engine
        self.logger = logger

    def run_once(self, symbol: str, capital: float, risk_state: RiskState) -> None:
        plan = self.engine.build_plan(symbol, capital, risk_state=risk_state)
        self._log_plan(plan)

    def run_loop(self, symbols: Sequence[str], capital: float, interval: int, risk_state: RiskState) -> None:
        self.logger.info(
            "Strategy loop started symbols=%s strategy=%s factor=%s interval=%ss capital=%.2f",
            ",".join(symbols),
            self.engine.strategy.name,
            self.engine.factor.name,
            interval,
            capital,
        )
        next_run = math.ceil(time.time() / interval) * interval
        while True:
            wait = next_run - time.time()
            if wait > 0:
                time.sleep(wait)
            cycle_start = time.time()
            for symbol in symbols:
                try:
                    self.run_once(symbol, capital, risk_state)
                except Exception as exc:  # pylint: disable=broad-except
                    self.logger.exception("Execution plan failed symbol=%s err=%s", symbol, exc)

            next_run = max(next_run + interval, cycle_start + interval)

    def _log_plan(self, plan) -> None:
        adjustment = plan.risk.get("adjustment", {}) if isinstance(plan.risk, dict) else {}
        self.logger.info(
            "PLAN %s gen_at=%s close=%.2f target_notional=%.2f leverage=%.3f base=%.4f filter=%.3f vol=%.3f risk_mult=%.2f halted=%s",
            plan.symbol,
            plan.generated_at.isoformat(),
            plan.close,
            plan.target_notional,
            plan.target_leverage,
            plan.base_signal,
            plan.filter_weight,
            plan.vol_weight,
            adjustment.get("multiplier", 1.0),
            adjustment.get("halted", False),
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Realtime strategy service")
    parser.add_argument("--symbols", default="BTCUSDT", help="Comma separated symbol list")
    parser.add_argument("--capital", type=float, default=100000.0, help="Capital allocated in USD")
    parser.add_argument("--factor-name", default="cta_momentum", help="Factor registry name")
    parser.add_argument("--strategy-name", default="cta_risk", help="Strategy registry name")
    parser.add_argument("--interval", type=int, default=60, help="Plan refresh cadence in seconds")
    parser.add_argument("--timezone", default="Asia/Shanghai", help="Timezone for timestamps")
    parser.add_argument("--factor-table", default="cta_factor_cache", help="ClickHouse factor cache table")
    parser.add_argument("--disable-factor-cache", action="store_true", help="Compute factors on the fly")
    parser.add_argument("--log", default="logs/strategy_service.log", help="Path to strategy log file")

    parser.add_argument("--fast-ema", type=int, default=21, help="Fast EMA length in hours")
    parser.add_argument("--slow-ema", type=int, default=63, help="Slow EMA length in hours")
    parser.add_argument("--vol-hours", type=int, default=20 * 24, help="Volatility lookback in hours")
    parser.add_argument("--vol-target", type=float, default=0.8, help="Target annualized volatility")
    parser.add_argument("--funding-days", type=int, default=180, help="Funding percentile lookback days")
    parser.add_argument("--max-vol-mult", type=float, default=3.0, help="Maximum volatility multiplier")

    parser.add_argument("--max-leverage", type=float, default=3.0, help="Absolute leverage cap")
    parser.add_argument("--soft-dd", type=float, default=0.20, help="Soft drawdown threshold")
    parser.add_argument("--hard-dd", type=float, default=0.30, help="Hard drawdown threshold")
    parser.add_argument("--soft-dd-mult", type=float, default=0.5, help="Multiplier once soft drawdown breaches")
    parser.add_argument("--margin-reduce", type=float, default=0.80, help="Margin usage level to reduce exposure")
    parser.add_argument("--margin-halt", type=float, default=0.90, help="Margin usage halt threshold")
    parser.add_argument("--margin-mult", type=float, default=0.5, help="Multiplier when margin reduce triggers")

    parser.add_argument("--drawdown", type=float, default=0.0, help="Latest realized drawdown (0-1)")
    parser.add_argument("--margin-usage", type=float, default=0.0, help="Current margin usage (0-1)")

    parser.add_argument("--ch-host", default="127.0.0.1")
    parser.add_argument("--ch-port", type=int, default=9000)
    parser.add_argument("--ch-user", default="default")
    parser.add_argument("--ch-password", default="")
    parser.add_argument("--ch-database", default="default")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    tz = ZoneInfo(args.timezone) if args.timezone else ASIA_SHANGHAI

    factor_cfg = FactorConfig(
        fast_ema_hours=args.fast_ema,
        slow_ema_hours=args.slow_ema,
        volatility_lookback_hours=args.vol_hours,
        vol_target=args.vol_target,
        funding_percentile_days=args.funding_days,
        max_vol_multiplier=args.max_vol_mult,
    )
    risk_cfg = RiskConfig(
        max_leverage=args.max_leverage,
        soft_drawdown=args.soft_dd,
        hard_drawdown=args.hard_dd,
        soft_drawdown_multiplier=args.soft_dd_mult,
        margin_reduce_threshold=args.margin_reduce,
        margin_halt_threshold=args.margin_halt,
        margin_reduce_multiplier=args.margin_mult,
    )
    cfg = StrategyConfig(factor=factor_cfg, risk=risk_cfg, timezone=tz)
    cfg.factor_name = args.factor_name
    cfg.strategy_name = args.strategy_name

    ch_cfg = CHConfig(
        host=args.ch_host,
        port=args.ch_port,
        user=args.ch_user,
        password=args.ch_password,
        database=args.ch_database,
    )
    provider = MarketDataProvider(ch_cfg, tz)

    factor_store = None
    if not args.disable_factor_cache:
        factor_store = FactorStore(ch_cfg, table=args.factor_table)

    engine = StrategyEngine(
        provider,
        cfg,
        factor_store=factor_store,
        factor_name=args.factor_name,
        strategy_name=args.strategy_name,
    )

    logger = setup_service_logger("strategy_service", args.log)
    logger.info(
        "Strategy service starting symbols=%s capital=%.2f cache=%s table=%s",
        args.symbols,
        args.capital,
        "disabled" if args.disable_factor_cache else "enabled",
        args.factor_table,
    )

    service = StrategyService(engine, logger)
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    risk_state = RiskState(drawdown=args.drawdown, margin_usage=args.margin_usage)
    service.run_loop(symbols, args.capital, args.interval, risk_state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
