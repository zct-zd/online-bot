"""Configuration objects for the CTA factor engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from zoneinfo import ZoneInfo


ASIA_SHANGHAI = ZoneInfo("Asia/Shanghai")


@dataclass
class FactorConfig:
    fast_ema_hours: int = 21
    slow_ema_hours: int = 63
    volatility_lookback_hours: int = 20 * 24
    vol_target: float = 0.8
    max_vol_multiplier: float = 3.0
    funding_ma_hours: int = 8
    funding_percentile_days: int = 180
    annualization_hours: int = 24 * 365


@dataclass
class RiskConfig:
    max_leverage: float = 3.0
    soft_drawdown: float = 0.20
    hard_drawdown: float = 0.30
    soft_drawdown_multiplier: float = 0.5
    margin_reduce_threshold: float = 0.80
    margin_halt_threshold: float = 0.90
    margin_reduce_multiplier: float = 0.5


@dataclass
class StrategyConfig:
    factor: FactorConfig = field(default_factory=FactorConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    timezone: ZoneInfo = ASIA_SHANGHAI
    factor_name: str = "cta_momentum"
    strategy_name: str = "cta_risk"
