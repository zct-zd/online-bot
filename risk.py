"""Risk management helpers for translating signals into tradeable targets."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from .config import RiskConfig
from .models import RiskAdjustment, RiskState


@dataclass
class RiskManager:
    config: RiskConfig

    def evaluate(self, state: RiskState) -> RiskAdjustment:
        reasons = []
        multiplier = 1.0
        halted = False

        if state.drawdown >= self.config.hard_drawdown:
            halted = True
            reasons.append("hard_drawdown")
        elif state.drawdown >= self.config.soft_drawdown:
            multiplier *= self.config.soft_drawdown_multiplier
            reasons.append("soft_drawdown")

        if state.margin_usage >= self.config.margin_halt_threshold:
            halted = True
            reasons.append("margin_halt")
        elif state.margin_usage >= self.config.margin_reduce_threshold:
            multiplier *= self.config.margin_reduce_multiplier
            reasons.append("margin_reduce")

        return RiskAdjustment(multiplier=multiplier, halted=halted, reasons=reasons)

    def clamp_leverage(self, leverage: float) -> Tuple[float, bool]:
        if leverage <= self.config.max_leverage:
            return leverage, False
        return self.config.max_leverage, True
