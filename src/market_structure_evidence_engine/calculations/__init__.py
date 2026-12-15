"""Pure mathematical calculation primitives for market structure evidence."""

from .atr import wilder_atr
from .breakout import evaluate_breakout_profile_for_levels
from .candles import (
    candle_morphology,
    compute_candle_anatomy,
    compute_candle_metrics,
    compute_inside_bars,
    compute_narrow_range,
    compute_price_streaks,
)
from .confluence import compute_confluence
from .diagnostics import audit_trade_entry, compute_structural_diagnostics
from .excursions import compute_conditional_excursion_distribution
from .extrema import compute_range_extrema_and_diagnostics
from .geometry import BarGeometry, compute_structure_geometry
from .indicators import (
    compute_adx,
    compute_atr_regime,
    compute_bollinger,
    compute_compression_ratio,
    compute_ema,
    compute_extrema_windows,
    compute_ma_alignment,
    compute_macd,
    compute_price_summary,
    compute_range_percentiles,
    compute_realized_vol,
    compute_relative_strength,
    compute_returns,
    compute_rolling_correlation,
    compute_rsi,
    compute_sma,
    compute_swing_levels,
    compute_time_in_band,
    rsi_series,
)
from .liquidity import (
    compute_absorption_ratio,
    compute_amihud_illiquidity,
    compute_avwap,
    compute_obv_and_price_slope,
    compute_rolling_vwap,
    compute_turnover,
    compute_up_down_volume_ratio,
    compute_vap_poc,
    compute_volume_guards,
    compute_volume_ratio,
    compute_volume_zscore,
)
from .macro import analyze_macro_cycle_and_swings
from .parity import evaluate_cross_market_commodity_parity
from .payoff import compute_position_payoff_ladder
from .reactions import BarInteractionEvent, evaluate_interactions_and_reactions
from .registry import describe_metrics_registry, execute_metric_query

__all__ = [
    "BarGeometry",
    "BarInteractionEvent",
    "analyze_macro_cycle_and_swings",
    "audit_trade_entry",
    "candle_morphology",
    "compute_absorption_ratio",
    "compute_adx",
    "compute_amihud_illiquidity",
    "compute_atr_regime",
    "compute_avwap",
    "compute_bollinger",
    "compute_candle_anatomy",
    "compute_candle_metrics",
    "compute_compression_ratio",
    "compute_conditional_excursion_distribution",
    "compute_confluence",
    "compute_ema",
    "compute_extrema_windows",
    "compute_inside_bars",
    "compute_ma_alignment",
    "compute_macd",
    "compute_narrow_range",
    "compute_obv_and_price_slope",
    "compute_position_payoff_ladder",
    "compute_price_streaks",
    "compute_price_summary",
    "compute_range_extrema_and_diagnostics",
    "compute_range_percentiles",
    "compute_realized_vol",
    "compute_relative_strength",
    "compute_returns",
    "compute_rolling_correlation",
    "compute_rolling_vwap",
    "compute_rsi",
    "compute_sma",
    "compute_structural_diagnostics",
    "compute_structure_geometry",
    "compute_swing_levels",
    "compute_time_in_band",
    "compute_turnover",
    "compute_up_down_volume_ratio",
    "compute_vap_poc",
    "compute_volume_guards",
    "compute_volume_ratio",
    "compute_volume_zscore",
    "describe_metrics_registry",
    "evaluate_breakout_profile_for_levels",
    "evaluate_cross_market_commodity_parity",
    "evaluate_interactions_and_reactions",
    "execute_metric_query",
    "rsi_series",
    "wilder_atr",
]
