"""Base classes and registry utilities for factor components."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Type

import pandas as pd

from ..models import FactorSnapshot


class Factor(ABC):
    """Abstract factor that transforms market data into feature snapshots."""

    #: Registry key; subclasses can override or rely on decorator assignment.
    name: str = "factor.base"

    def __init__(self, config: Any):
        self.config = config

    @abstractmethod
    def required_hours(self) -> int:
        """Return the minimum lookback window (in hours) required for computation."""

    @abstractmethod
    def compute(self, symbol: str, hourly_frame: pd.DataFrame) -> FactorSnapshot:
        """Produce a snapshot for the provided hourly dataframe."""


class FactorRegistry:
    """Simple registry that maps factor names to their implementations."""

    _registry: Dict[str, Type[Factor]] = {}

    @classmethod
    def register(cls, name: str, factor_cls: Type[Factor]) -> None:
        key = name.lower()
        factor_cls.name = key
        cls._registry[key] = factor_cls

    @classmethod
    def create(cls, name: str, config: Any) -> Factor:
        key = name.lower()
        if key not in cls._registry:
            raise KeyError(f"Unknown factor '{name}'. Registered factors: {list(cls._registry)}")
        return cls._registry[key](config)

    @classmethod
    def list(cls) -> List[str]:
        return sorted(cls._registry)


def register_factor(name: str):
    """Decorator for registering factor classes."""

    def decorator(cls: Type[Factor]) -> Type[Factor]:
        FactorRegistry.register(name, cls)
        return cls

    return decorator