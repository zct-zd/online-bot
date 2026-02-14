"""Realtime factor computation pipeline bridging raw data and ClickHouse storage."""
from __future__ import annotations

import logging
import math
import time
from datetime import datetime
from typing import Optional, Sequence

from data_fetcher.query_model import CHConfig

from .config import StrategyConfig
from .data_provider import MarketDataProvider
from .factor_store import FactorStore
from .factors import FactorRegistry
from .models import FactorSnapshot


class FactorPipeline:
    """Continuously computes factors and writes them into the factor store."""

    def __init__(
        self,
        provider: MarketDataProvider,
        store: FactorStore,
        factor_name: str,
        config: StrategyConfig,
        logger: logging.Logger | None = None,
    ) -> None:
        self.provider = provider
        self.store = store
        self.config = config
        self.factor = FactorRegistry.create(factor_name, config.factor)
        self.logger = logger or logging.getLogger(__name__)

    def run_once(self, symbol: str, end_time: Optional[datetime] = None) -> FactorSnapshot:
        hours = self.factor.required_hours()
        minutes = self.provider.load_minutes(symbol, end_time=end_time, hours=hours)
        hourly = self.provider.to_hourly(minutes)
        snapshot = self.factor.compute(symbol, hourly)
        self.store.write_snapshot(snapshot)
        self._log_snapshot(snapshot)
        return snapshot

    def _log_snapshot(self, snapshot: FactorSnapshot) -> None:
        self.logger.info(
            "FACTOR %s as_of=%s close=%.2f base=%.4f filter=%.3f vol_w=%.3f funding_pct=%.3f vol=%.4f",
            snapshot.symbol,
            snapshot.as_of.isoformat(),
            snapshot.close,
            snapshot.base_signal,
            snapshot.filter_weight,
            snapshot.vol_weight,
            snapshot.funding_percentile,
            snapshot.volatility,
        )

    def run_loop(
        self,
        symbols: Sequence[str],
        interval: int = 60,
    ) -> None:
        self.logger.info(
            "Factor loop started symbols=%s interval=%ss factor=%s",
            ",".join(symbols),
            interval,
            self.factor.name,
        )
        next_run = math.ceil(time.time() / interval) * interval
        while True:
            wait = next_run - time.time()
            if wait > 0:
                time.sleep(wait)
            cycle_start = time.time()
            for symbol in symbols:
                try:
                    self.run_once(symbol)
                except Exception as exc:  # pylint: disable=broad-except
                    self.logger.exception("Factor computation failed symbol=%s err=%s", symbol, exc)

            next_run = max(next_run + interval, cycle_start + interval)


def build_pipeline(
    ch_config: CHConfig,
    timezone,
    factor_name: str,
    strategy_cfg: StrategyConfig,
) -> FactorPipeline:
    provider = MarketDataProvider(ch_config, timezone)
    store = FactorStore(ch_config)
    return FactorPipeline(provider, store, factor_name, strategy_cfg)
