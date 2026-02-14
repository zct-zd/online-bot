"""Shared dataclasses for strategy outputs and diagnostics."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List


@dataclass
class FactorSnapshot:
    symbol: str
    as_of: datetime
    close: float
    ema_fast: float
    ema_slow: float
    signal_mom: float
    base_signal: float
    filter_weight: float
    funding_percentile: float
    funding_ma: float
    volatility: float
    vol_weight: float
    factor: str = ""

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["as_of"] = self.as_of.isoformat()
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FactorSnapshot":
        payload = dict(data)
        payload["as_of"] = datetime.fromisoformat(payload["as_of"])
        return cls(**payload)


@dataclass
class RiskState:
    drawdown: float = 0.0
    margin_usage: float = 0.0


@dataclass
class RiskAdjustment:
    multiplier: float = 1.0
    halted: bool = False
    reasons: List[str] = field(default_factory=list)

    def apply(self, value: float) -> float:
        if self.halted:
            return 0.0
        return value * self.multiplier

    def to_dict(self) -> Dict[str, Any]:
        return {"multiplier": self.multiplier, "halted": self.halted, "reasons": list(self.reasons)}


@dataclass
class ExecutionPlan:
    symbol: str
    generated_at: datetime
    close: float
    base_signal: float
    filter_weight: float
    vol_weight: float
    target_notional: float
    target_leverage: float
    capital: float
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    risk: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["generated_at"] = self.generated_at.isoformat()
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExecutionPlan":
        payload = dict(data)
        payload["generated_at"] = datetime.fromisoformat(payload["generated_at"])
        return cls(**payload)
