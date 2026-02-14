"""Default CTA momentum factor implementation."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..config import FactorConfig
from ..models import FactorSnapshot
from .base import Factor, register_factor


def _require_length(series: pd.Series, min_points: int, name: str) -> None:
    if len(series.dropna()) < min_points:
        raise ValueError(f"Not enough data points for {name}: required {min_points}, got {len(series.dropna())}")


def _funding_weight(percentile: float) -> float:
    if percentile <= 0.05 or percentile >= 0.95:
        return 0.0
    if 0.05 < percentile < 0.20:
        return max(0.0, (percentile - 0.05) / 0.15)
    if 0.80 < percentile < 0.95:
        return max(0.0, (0.95 - percentile) / 0.15)
    return 1.0


@register_factor("cta_momentum")
class CTAMomentumFactor(Factor):
    """Recreates the historical CTA momentum factor as a pluggable component."""

    def __init__(self, config: FactorConfig):  # type: ignore[override]
        super().__init__(config)

    def required_hours(self) -> int:
        cfg: FactorConfig = self.config
        return max(
            cfg.slow_ema_hours * 3,
            cfg.volatility_lookback_hours + 24,
            cfg.funding_percentile_days * 24,
        )

    def compute(self, symbol: str, hourly_frame: pd.DataFrame) -> FactorSnapshot:
        cfg: FactorConfig = self.config

        closes = hourly_frame["close"].dropna()
        _require_length(closes, cfg.slow_ema_hours + 5, "EMA")

        ema_fast = closes.ewm(span=cfg.fast_ema_hours, adjust=False).mean()
        ema_slow = closes.ewm(span=cfg.slow_ema_hours, adjust=False).mean()
        signal_mom = (ema_fast / ema_slow) - 1.0
        latest_signal_mom = float(signal_mom.iloc[-1])

        funding = hourly_frame["funding_rate"].dropna()
        _require_length(funding, cfg.funding_ma_hours + 5, "funding MA")
        fr_ma = funding.rolling(cfg.funding_ma_hours).mean().dropna()
        latest_funding_ma = float(fr_ma.iloc[-1])
        percentile = float(np.mean(fr_ma <= latest_funding_ma))
        filter_weight = _funding_weight(percentile)

        base_signal = math.tanh(latest_signal_mom) * filter_weight

        returns = np.log(closes / closes.shift(1)).dropna()
        _require_length(returns, cfg.volatility_lookback_hours + 5, "volatility")
        rolling_vol = returns.rolling(cfg.volatility_lookback_hours).std().dropna()
        latest_vol = float(rolling_vol.iloc[-1]) * math.sqrt(cfg.annualization_hours)
        vol_weight = min(cfg.vol_target / max(latest_vol, 1e-9), cfg.max_vol_multiplier)

        snapshot = FactorSnapshot(
            symbol=symbol,
            as_of=closes.index[-1].to_pydatetime(),
            close=float(closes.iloc[-1]),
            ema_fast=float(ema_fast.iloc[-1]),
            ema_slow=float(ema_slow.iloc[-1]),
            signal_mom=latest_signal_mom,
            base_signal=base_signal,
            filter_weight=filter_weight,
            funding_percentile=percentile,
            funding_ma=latest_funding_ma,
            volatility=latest_vol,
            vol_weight=vol_weight,
            factor=self.name,
        )
        return snapshot
