"""Pure mathematical calculation primitives for market structure evidence."""

from .atr import wilder_atr
from .breakout import evaluate_breakout_profile_for_levels
from .candles import candle_morphology
from .confluence import compute_confluence
from .diagnostics import audit_trade_entry, compute_structural_diagnostics
from .extrema import compute_range_extrema_and_diagnostics
from .geometry import BarGeometry, compute_structure_geometry
from .macro import analyze_macro_cycle_and_swings
from .reactions import BarInteractionEvent, evaluate_interactions_and_reactions

__all__ = [
    "BarGeometry",
    "BarInteractionEvent",
    "analyze_macro_cycle_and_swings",
    "audit_trade_entry",
    "candle_morphology",
    "compute_confluence",
    "compute_range_extrema_and_diagnostics",
    "compute_structural_diagnostics",
    "compute_structure_geometry",
    "evaluate_breakout_profile_for_levels",
    "evaluate_interactions_and_reactions",
    "wilder_atr",
]
