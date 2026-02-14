"""High level orchestration of factor and strategy components."""
from __future__ import annotations

import json
from typing import Optional

from .config import StrategyConfig
from .data_provider import MarketDataProvider
from .factor_store import FactorStore
from .factors import FactorRegistry
from .models import ExecutionPlan, FactorSnapshot, RiskState
from .strategies import StrategyRegistry


class StrategyEngine:
    def __init__(
        self,
        provider: MarketDataProvider,
        config: Optional[StrategyConfig] = None,
        factor_store: Optional[FactorStore] = None,
        factor_name: Optional[str] = None,
        strategy_name: Optional[str] = None,
    ) -> None:
        self.provider = provider
        self.config = config or StrategyConfig()
        self.factor_store = factor_store
        self.factor = FactorRegistry.create(factor_name or self.config.factor_name, self.config.factor)
        self.strategy = StrategyRegistry.create(strategy_name or self.config.strategy_name, self.config)

    def required_hours(self) -> int:
        return self.factor.required_hours()

    def _compute_snapshot(self, symbol: str, end_time) -> FactorSnapshot:
        hours = self.required_hours()
        minutes = self.provider.load_minutes(symbol, end_time=end_time, hours=hours)
        hourly = self.provider.to_hourly(minutes)
        snapshot = self.factor.compute(symbol, hourly)
        if not snapshot.factor:
            snapshot.factor = self.factor.name
        if self.factor_store:
            try:
                self.factor_store.write_snapshot(snapshot)
            except Exception:  # pylint: disable=broad-except
                pass
        return snapshot

    def _snapshot(self, symbol: str, end_time) -> FactorSnapshot:
        if self.factor_store:
            cached = self.factor_store.latest_snapshot(symbol, self.factor.name, as_of=end_time)
            if cached is not None:
                return cached
        return self._compute_snapshot(symbol, end_time)

    def build_plan(
        self,
        symbol: str,
        capital: float,
        end_time=None,
        risk_state: Optional[RiskState] = None,
    ) -> ExecutionPlan:
        snapshot = self._snapshot(symbol, end_time)
        state = risk_state or RiskState()
        return self.strategy.generate_plan(snapshot, capital, state)

    @staticmethod
    def to_json(plan: ExecutionPlan) -> str:
        return json.dumps(plan.to_dict(), indent=2)
