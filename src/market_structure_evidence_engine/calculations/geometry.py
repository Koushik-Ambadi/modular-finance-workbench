"""Mathematical evaluation of price geometry across OHLCV bars.

Calculates exact boundaries (lower, center, upper, tolerance) for:
- Horizontal support/resistance zones (with dynamic ATR)
- Trendlines (2-point anchor interpolation/extrapolation)
- Parallel channels (baseline, opposite rail or width offset, midline)
- Linear regression channels (OLS slope, intercept, R^2, standard error bands)
- Price zones (fixed horizontal demand/supply bands)
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from ..models import (
    HorizontalStructure,
    OHLCVBar,
    ParallelChannelStructure,
    RegressionChannelStructure,
    StructureDefinition,
    StructureDirection,
    StructureType,
    TrendlineStructure,
    ZoneStructure,
)


@dataclass(frozen=True, slots=True)
class BarGeometry:
    bar_index: int
    timestamp: datetime
    lower: float
    center: float
    upper: float
    tolerance: float


def compute_structure_geometry(
    bars: Sequence[OHLCVBar],
    structure: StructureDefinition,
    atr_values: Sequence[float | None],
    zone_multiplier: float = 0.5,
) -> tuple[list[BarGeometry], dict[str, object]]:
    """Compute exact per-bar boundary levels and metadata for any structure."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    if isinstance(structure, HorizontalStructure):
        return _compute_horizontal(bars, structure, atr_values, zone_multiplier)
    elif isinstance(structure, TrendlineStructure):
        return _compute_trendline(bars, structure, atr_values, zone_multiplier)
    elif isinstance(structure, ParallelChannelStructure):
        return _compute_parallel_channel(bars, structure, atr_values)
    elif isinstance(structure, RegressionChannelStructure):
        return _compute_regression_channel(bars, structure)
    elif isinstance(structure, ZoneStructure):
        return _compute_zone(bars, structure)
    else:
        raise TypeError(f"unsupported structure definition: {type(structure)}")


def _compute_horizontal(
    bars: Sequence[OHLCVBar],
    structure: HorizontalStructure,
    atr_values: Sequence[float | None],
    zone_multiplier: float,
) -> tuple[list[BarGeometry], dict[str, object]]:
    anchor = structure.anchor_price
    results: list[BarGeometry] = []

    for i, bar in enumerate(bars):
        prior_atr = atr_values[i - 1] if i > 0 and i - 1 < len(atr_values) else None
        if prior_atr is None and atr_values:
            prior_atr = next((val for val in atr_values if val is not None), None)

        half_width = (
            zone_multiplier * prior_atr
            if prior_atr is not None and prior_atr > 0
            else anchor * 0.005
        )
        results.append(
            BarGeometry(
                bar_index=i,
                timestamp=bar.timestamp,
                lower=anchor - half_width,
                center=anchor,
                upper=anchor + half_width,
                tolerance=half_width,
            )
        )

    details: dict[str, object] = {
        "structure_type": StructureType.HORIZONTAL.value,
        "anchor_price": anchor,
        "zone_multiplier": zone_multiplier,
    }
    return results, details


def _compute_trendline(
    bars: Sequence[OHLCVBar],
    structure: TrendlineStructure,
    atr_values: Sequence[float | None],
    zone_multiplier: float,
) -> tuple[list[BarGeometry], dict[str, object]]:
    idx_a = _find_bar_index(bars, structure.point_a.timestamp, structure.point_a.bar_index)
    idx_b = _find_bar_index(bars, structure.point_b.timestamp, structure.point_b.bar_index)

    p_a = structure.point_a.price
    p_b = structure.point_b.price

    if idx_a == idx_b:
        delta_sec = (structure.point_b.timestamp - structure.point_a.timestamp).total_seconds()
        if delta_sec <= 0:
            raise ValueError("trendline anchors have identical timestamp and bar index")
        rate_sec = (p_b - p_a) / delta_sec

        def get_center(i: int) -> float:
            elapsed = (bars[i].timestamp - structure.point_a.timestamp).total_seconds()
            return p_a + rate_sec * elapsed

        slope_per_bar = rate_sec * ((bars[-1].timestamp - bars[0].timestamp).total_seconds() / max(1, len(bars) - 1))
        intercept = p_a
    else:
        slope_per_bar = (p_b - p_a) / (idx_b - idx_a)
        intercept = p_a - slope_per_bar * idx_a

        def get_center(i: int) -> float:
            return slope_per_bar * i + intercept

    results: list[BarGeometry] = []
    for i, bar in enumerate(bars):
        center = get_center(i)
        prior_atr = atr_values[i - 1] if i > 0 and i - 1 < len(atr_values) else None
        if prior_atr is None and atr_values:
            prior_atr = next((val for val in atr_values if val is not None), None)

        half_width = (
            zone_multiplier * prior_atr
            if prior_atr is not None and prior_atr > 0
            else abs(center) * 0.005
        )
        results.append(
            BarGeometry(
                bar_index=i,
                timestamp=bar.timestamp,
                lower=center - half_width,
                center=center,
                upper=center + half_width,
                tolerance=half_width,
            )
        )

    details: dict[str, object] = {
        "structure_type": StructureType.TRENDLINE.value,
        "slope_per_bar": slope_per_bar,
        "intercept": intercept,
        "anchor_a_index": idx_a,
        "anchor_b_index": idx_b,
        "point_a_price": p_a,
        "point_b_price": p_b,
    }
    return results, details


def _compute_parallel_channel(
    bars: Sequence[OHLCVBar],
    structure: ParallelChannelStructure,
    atr_values: Sequence[float | None],
) -> tuple[list[BarGeometry], dict[str, object]]:
    idx_a = _find_bar_index(bars, structure.base_point_a.timestamp, structure.base_point_a.bar_index)
    idx_b = _find_bar_index(bars, structure.base_point_b.timestamp, structure.base_point_b.bar_index)

    p_a = structure.base_point_a.price
    p_b = structure.base_point_b.price

    if idx_a == idx_b:
        delta_sec = (structure.base_point_b.timestamp - structure.base_point_a.timestamp).total_seconds()
        rate_sec = (p_b - p_a) / max(1.0, delta_sec)
        slope = rate_sec * ((bars[-1].timestamp - bars[0].timestamp).total_seconds() / max(1, len(bars) - 1))
        base_intercept = p_a
    else:
        slope = (p_b - p_a) / (idx_b - idx_a)
        base_intercept = p_a - slope * idx_a

    if structure.opposite_point is not None:
        idx_opp = _find_bar_index(bars, structure.opposite_point.timestamp, structure.opposite_point.bar_index)
        base_at_opp = slope * idx_opp + base_intercept
        offset = structure.opposite_point.price - base_at_opp
        if offset >= 0:
            lower_intercept = base_intercept
            upper_intercept = base_intercept + offset
        else:
            lower_intercept = base_intercept + offset
            upper_intercept = base_intercept
        channel_width = abs(offset)
    else:
        channel_width = structure.channel_width if structure.channel_width is not None else 1.0
        if structure.direction == StructureDirection.SUPPORT:
            lower_intercept = base_intercept
            upper_intercept = base_intercept + channel_width
        elif structure.direction == StructureDirection.RESISTANCE:
            lower_intercept = base_intercept - channel_width
            upper_intercept = base_intercept
        else:
            lower_intercept = base_intercept - channel_width / 2.0
            upper_intercept = base_intercept + channel_width / 2.0

    midline_intercept = (lower_intercept + upper_intercept) / 2.0
    half_width = channel_width / 2.0

    results: list[BarGeometry] = []
    for i, bar in enumerate(bars):
        lower = slope * i + lower_intercept
        upper = slope * i + upper_intercept
        center = slope * i + midline_intercept
        results.append(
            BarGeometry(
                bar_index=i,
                timestamp=bar.timestamp,
                lower=lower,
                center=center,
                upper=upper,
                tolerance=half_width,
            )
        )

    details: dict[str, object] = {
        "structure_type": StructureType.PARALLEL_CHANNEL.value,
        "slope_per_bar": slope,
        "channel_width": channel_width,
        "lower_intercept": lower_intercept,
        "upper_intercept": upper_intercept,
        "midline_intercept": midline_intercept,
    }
    return results, details


def _compute_regression_channel(
    bars: Sequence[OHLCVBar],
    structure: RegressionChannelStructure,
) -> tuple[list[BarGeometry], dict[str, object]]:
    total_bars = len(bars)
    if structure.fit_start_timestamp and structure.fit_end_timestamp:
        fit_indices = [
            i
            for i, b in enumerate(bars)
            if structure.fit_start_timestamp <= b.timestamp <= structure.fit_end_timestamp
        ]
        if len(fit_indices) < 2:
            fit_indices = list(range(max(0, total_bars - structure.lookback_bars), total_bars))
    else:
        start_idx = max(0, total_bars - structure.lookback_bars)
        fit_indices = list(range(start_idx, total_bars))

    k_count = len(fit_indices)
    x_vals = fit_indices
    y_vals = [bars[i].close for i in fit_indices]

    x_bar = sum(x_vals) / k_count
    y_bar = sum(y_vals) / k_count

    ss_xx = sum((x - x_bar) ** 2 for x in x_vals)
    ss_xy = sum((x - x_bar) * (y - y_bar) for x, y in zip(x_vals, y_vals))
    ss_yy = sum((y - y_bar) ** 2 for y in y_vals)

    if ss_xx <= 0:
        slope = 0.0
        intercept = y_bar
        std_error = 0.0
        r_squared = 1.0
    else:
        slope = ss_xy / ss_xx
        intercept = y_bar - slope * x_bar
        residuals = [y - (slope * x + intercept) for x, y in zip(x_vals, y_vals)]
        ssr = sum(r * r for r in residuals)
        df = max(1, k_count - 2)
        std_error = math.sqrt(ssr / df)
        r_squared = max(0.0, min(1.0, 1.0 - (ssr / ss_yy))) if ss_yy > 0 else 1.0

    band_width = structure.band_multiplier * std_error
    if band_width <= 0:
        band_width = y_bar * 0.01

    results: list[BarGeometry] = []
    for i, bar in enumerate(bars):
        center = slope * i + intercept
        results.append(
            BarGeometry(
                bar_index=i,
                timestamp=bar.timestamp,
                lower=center - band_width,
                center=center,
                upper=center + band_width,
                tolerance=band_width,
            )
        )

    details: dict[str, object] = {
        "structure_type": StructureType.REGRESSION_CHANNEL.value,
        "slope_per_bar": slope,
        "intercept": intercept,
        "r_squared": r_squared,
        "std_error": std_error,
        "band_multiplier": structure.band_multiplier,
        "fit_bar_count": k_count,
        "fit_start_index": fit_indices[0],
        "fit_end_index": fit_indices[-1],
    }
    return results, details


def _compute_zone(
    bars: Sequence[OHLCVBar],
    structure: ZoneStructure,
) -> tuple[list[BarGeometry], dict[str, object]]:
    lower = structure.price_low
    upper = structure.price_high
    center = (lower + upper) / 2.0
    half_width = (upper - lower) / 2.0

    results: list[BarGeometry] = [
        BarGeometry(
            bar_index=i,
            timestamp=bar.timestamp,
            lower=lower,
            center=center,
            upper=upper,
            tolerance=half_width,
        )
        for i, bar in enumerate(bars)
    ]

    details: dict[str, object] = {
        "structure_type": StructureType.ZONE.value,
        "price_low": lower,
        "price_high": upper,
        "zone_width": upper - lower,
        "midpoint": center,
    }
    return results, details


def _find_bar_index(
    bars: Sequence[OHLCVBar],
    target_time: datetime,
    hint_index: int | None = None,
) -> int:
    """Find closest bar index matching target timestamp."""
    if hint_index is not None and 0 <= hint_index < len(bars):
        if bars[hint_index].timestamp == target_time:
            return hint_index

    for i, bar in enumerate(bars):
        if bar.timestamp == target_time:
            return i

    # Fallback to nearest bar by absolute timestamp difference
    target_sec = target_time.timestamp()
    best_idx = 0
    min_diff = abs(bars[0].timestamp.timestamp() - target_sec)
    for i in range(1, len(bars)):
        diff = abs(bars[i].timestamp.timestamp() - target_sec)
        if diff < min_diff:
            min_diff = diff
            best_idx = i
    return best_idx
