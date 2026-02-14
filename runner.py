#!/usr/bin/env python3
"""CLI entrypoint for generating CTA execution plans."""
from __future__ import annotations

import argparse
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from data_fetcher.query_model import CHConfig

from .config import ASIA_SHANGHAI, FactorConfig, RiskConfig, StrategyConfig
from .data_provider import MarketDataProvider
from .engine import StrategyEngine
from .factor_store import FactorStore
from .models import RiskState


def _parse_time(value: str | None, tz: ZoneInfo) -> datetime | None:
    if value is None:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate target positions for the CTA strategy")
    parser.add_argument("--symbol", default="BTCUSDT", help="Trading symbol, e.g. BTCUSDT")
    parser.add_argument("--capital", type=float, default=100000.0, help="Capital allocated in USD")
    parser.add_argument("--end-time", dest="end_time", help="ISO timestamp for the latest candle")
    parser.add_argument("--timezone", default="Asia/Shanghai", help="IANA timezone name for inputs")
    parser.add_argument("--output", default="/home/online_bot/plan", help="Optional path to write the plan JSON")
    parser.add_argument("--factor-name", default="cta_momentum", help="Factor registry name")
    parser.add_argument("--strategy-name", default="cta_risk", help="Strategy registry name")
    parser.add_argument(
        "--factor-table",
        default="cta_factor_cache",
        help="ClickHouse table to store/retrieve factor snapshots",
    )
    parser.add_argument(
        "--disable-factor-cache",
        action="store_true",
        help="Force on-the-fly factor computation without persisting results",
    )

    parser.add_argument("--fast-ema", type=int, default=21, help="Fast EMA length in hours")
    parser.add_argument("--slow-ema", type=int, default=63, help="Slow EMA length in hours")
    parser.add_argument("--vol-hours", type=int, default=20 * 24, help="Volatility lookback in hours")
    parser.add_argument("--vol-target", type=float, default=0.8, help="Target annualized volatility")
    parser.add_argument("--funding-days", type=int, default=180, help="Funding percentile lookback in days")
    parser.add_argument("--max-vol-mult", type=float, default=3.0, help="Maximum volatility multiplier")

    parser.add_argument("--max-leverage", type=float, default=3.0, help="Absolute leverage cap")
    parser.add_argument("--soft-dd", type=float, default=0.20, help="Soft drawdown threshold")
    parser.add_argument("--hard-dd", type=float, default=0.30, help="Hard drawdown threshold")
    parser.add_argument(
        "--soft-dd-mult", type=float, default=0.5, help="Multiplier applied after soft drawdown breach"
    )
    parser.add_argument(
        "--margin-reduce", type=float, default=0.80, help="Margin usage level where exposure is reduced"
    )
    parser.add_argument("--margin-halt", type=float, default=0.90, help="Margin usage level to halt trading")
    parser.add_argument(
        "--margin-mult", type=float, default=0.5, help="Multiplier applied when margin usage > reduce threshold"
    )

    parser.add_argument("--drawdown", type=float, default=0.0, help="Latest realized drawdown (0-1)")
    parser.add_argument("--margin-usage", type=float, default=0.0, help="Current margin usage (0-1)")

    parser.add_argument("--ch-host", default="127.0.0.1")
    parser.add_argument("--ch-port", type=int, default=9000)
    parser.add_argument("--ch-user", default="default")
    parser.add_argument("--ch-password", default="")
    parser.add_argument("--ch-database", default="default")
    return parser


def main() -> int:
    parser = build_arg_parser()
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
    provider = MarketDataProvider(
        CHConfig(
            host=args.ch_host,
            port=args.ch_port,
            user=args.ch_user,
            password=args.ch_password,
            database=args.ch_database,
        ),
        timezone=tz,
    )
    factor_store = None
    if not args.disable_factor_cache:
        factor_store = FactorStore(
            CHConfig(
                host=args.ch_host,
                port=args.ch_port,
                user=args.ch_user,
                password=args.ch_password,
                database=args.ch_database,
            ),
            table=args.factor_table,
        )

    engine = StrategyEngine(
        provider,
        cfg,
        factor_store=factor_store,
        factor_name=args.factor_name,
        strategy_name=args.strategy_name,
    )

    risk_state = RiskState(drawdown=args.drawdown, margin_usage=args.margin_usage)
    end_time = _parse_time(args.end_time, tz)
    plan = engine.build_plan(args.symbol.upper(), args.capital, end_time=end_time, risk_state=risk_state)
    payload = plan.to_dict()

    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(engine.to_json(plan), encoding="utf-8")

    print(engine.to_json(plan))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
