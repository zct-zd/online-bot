"""Factor subpackage exposing registry helpers."""
from .base import Factor, FactorRegistry, register_factor
from .momentum import CTAMomentumFactor  # noqa: F401 - ensure default registration

__all__ = [
    "Factor",
    "FactorRegistry",
    "register_factor",
]
