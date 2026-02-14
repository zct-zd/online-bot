"""Strategy interfaces and registry helpers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Type

from ..config import StrategyConfig
from ..models import ExecutionPlan, FactorSnapshot, RiskState


class Strategy(ABC):
    name: str = "strategy.base"

    def __init__(self, config: StrategyConfig):
        self.config = config

    @abstractmethod
    def generate_plan(self, snapshot: FactorSnapshot, capital: float, risk_state: RiskState) -> ExecutionPlan:
        """Convert factor snapshot into an execution plan."""


class StrategyRegistry:
    _registry: Dict[str, Type[Strategy]] = {}

    @classmethod
    def register(cls, name: str, strategy_cls: Type[Strategy]) -> None:
        key = name.lower()
        strategy_cls.name = key
        cls._registry[key] = strategy_cls

    @classmethod
    def create(cls, name: str, config: StrategyConfig) -> Strategy:
        key = name.lower()
        if key not in cls._registry:
            raise KeyError(f"Unknown strategy '{name}'. Registered strategies: {list(cls._registry)}")
        return cls._registry[key](config)

    @classmethod
    def list(cls) -> List[str]:
        return sorted(cls._registry)


def register_strategy(name: str):
    def decorator(cls: Type[Strategy]) -> Type[Strategy]:
        StrategyRegistry.register(name, cls)
        return cls

    return decorator
