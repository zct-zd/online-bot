"""Default CTA execution strategy."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from ..config import StrategyConfig
from ..models import ExecutionPlan, FactorSnapshot, RiskState
from ..risk import RiskManager
from .base import Strategy, register_strategy


@register_strategy("cta_risk")
class CTARiskParityStrategy(Strategy):
    """Applies leverage clamps and risk overlays to factor outputs."""

    def __init__(self, config: StrategyConfig):  # type: ignore[override]
        super().__init__(config)
        self.risk_manager = RiskManager(config.risk)

    def generate_plan(self, snapshot: FactorSnapshot, capital: float, risk_state: RiskState) -> ExecutionPlan:
        raw_notional = snapshot.base_signal * snapshot.vol_weight * capital
        raw_leverage = abs(raw_notional) / capital if capital else 0.0
        clamped_leverage, clipped = self.risk_manager.clamp_leverage(raw_leverage)
        if clipped and capital:
            raw_notional = clamped_leverage * capital * (1 if raw_notional >= 0 else -1)

        state = risk_state or RiskState()
        adjustment = self.risk_manager.evaluate(state)
        target_notional = adjustment.apply(raw_notional)
        target_leverage = abs(target_notional) / capital if capital else 0.0

        diagnostics = snapshot.to_dict()
        diagnostics.update(
            {
                "raw_notional": raw_notional,
                "raw_leverage": raw_leverage,
                "clamped_leverage": clamped_leverage,
                "clamped": clipped,
            }
        )

        plan = ExecutionPlan(
            symbol=snapshot.symbol,
            generated_at=datetime.now(self.config.timezone),
            close=snapshot.close,
            base_signal=snapshot.base_signal,
            filter_weight=snapshot.filter_weight,
            vol_weight=snapshot.vol_weight,
            target_notional=target_notional,
            target_leverage=target_leverage,
            capital=capital,
            diagnostics=diagnostics,
            risk={
                "state": asdict(state),
                "adjustment": adjustment.to_dict(),
            },
        )
        return plan
