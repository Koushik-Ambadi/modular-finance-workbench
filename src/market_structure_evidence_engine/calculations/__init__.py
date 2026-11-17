"""Pure mathematical calculation primitives for market structure evidence."""

from .atr import wilder_atr
from .candles import candle_morphology
from .confluence import compute_confluence
from .diagnostics import audit_trade_entry, compute_structural_diagnostics
from .geometry import BarGeometry, compute_structure_geometry
from .reactions import BarInteractionEvent, evaluate_interactions_and_reactions

__all__ = [
    "BarGeometry",
    "BarInteractionEvent",
    "audit_trade_entry",
    "candle_morphology",
    "compute_confluence",
    "compute_structural_diagnostics",
    "compute_structure_geometry",
    "evaluate_interactions_and_reactions",
    "wilder_atr",
]
