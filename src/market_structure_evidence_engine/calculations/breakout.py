"""Calculation primitives for breakout profile, zone boundaries, and breach counts."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models import (
    HorizontalStructure,
    OHLCVBar,
    StructureDirection,
)
from .atr import wilder_atr
from .geometry import compute_structure_geometry
from .reactions import evaluate_interactions_and_reactions


def evaluate_breakout_profile_for_levels(
    symbol: str,
    candidate_levels: Sequence[float],
    bars: Sequence[OHLCVBar],
    zone_atr_mult: float = 0.5,
    atr_period: int = 14,
) -> dict[str, Any]:
    """Evaluate factual breakout counts, consecutive closes, volume ratios, and breach history.

    Strictly emits verifiable mathematical counts and ratios (PRJ-001). Does not emit
    categorical confirmation verdicts or qualitative risk labels.
    """
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if not candidate_levels:
        raise ValueError("candidate_levels sequence must not be empty")
    if atr_period < 1:
        raise ValueError("atr_period must be at least 1")

    latest_bar = bars[-1]
    latest_close = float(latest_bar.close)
    atr_series = wilder_atr(bars, period=atr_period)
    latest_atr = atr_series[-1]

    evaluations: list[dict[str, Any]] = []
    any_missing_vol = False

    for level in candidate_levels:
        target_price = float(level)
        structure = HorizontalStructure(
            structure_id=f"lvl-{target_price:g}",
            direction=StructureDirection.RESISTANCE,
            anchor_price=target_price,
        )

        geometry_series, _ = compute_structure_geometry(
            bars, structure, atr_series, zone_multiplier=zone_atr_mult
        )
        metrics, _, _ = evaluate_interactions_and_reactions(
            bars, geometry_series, StructureDirection.RESISTANCE, atr_series
        )

        last_geo = geometry_series[-1]
        zone_upper = round(last_geo.upper, 4)
        zone_lower = round(last_geo.lower, 4)
        half_width = round(last_geo.tolerance, 4)

        dist_pts = round(latest_close - target_price, 4)
        dist_pct = round(((latest_close - target_price) / target_price) * 100.0, 2) if target_price > 0 else None
        dist_atr = (
            round((latest_close - target_price) / latest_atr, 2)
            if (latest_atr is not None and latest_atr > 0.0)
            else None
        )

        consecutive_closes_above = 0
        for b in reversed(bars):
            if float(b.close) > target_price:
                consecutive_closes_above += 1
            else:
                break

        consecutive_closes_below = 0
        for b in reversed(bars):
            if float(b.close) < target_price:
                consecutive_closes_below += 1
            else:
                break

        consecutive_closes_above_zone = 0
        for b in reversed(bars):
            if float(b.close) > zone_upper:
                consecutive_closes_above_zone += 1
            else:
                break

        vol_at_breach = (
            metrics.volume.median_volume_ratio_at_breach
            if metrics.volume.median_volume_ratio_at_breach is not None
            else metrics.volume.latest_bar_volume_ratio
        )
        if vol_at_breach is None:
            any_missing_vol = True

        wick_ratio = metrics.rejection.median_rejection_wick_ratio

        evaluations.append(
            {
                "target_level": target_price,
                "zone_bounds": {
                    "lower": zone_lower,
                    "center": target_price,
                    "upper": zone_upper,
                    "half_width": half_width,
                    "half_width_atr_mult": zone_atr_mult if latest_atr is not None else None,
                },
                "position": metrics.proximity.position,
                "proximity": {
                    "distance_points": dist_pts,
                    "distance_percent": dist_pct,
                    "distance_atr": dist_atr,
                },
                "breakout_status": {
                    "consecutive_closes_above": consecutive_closes_above,
                    "consecutive_closes_above_zone_upper": consecutive_closes_above_zone,
                    "consecutive_closes_below": consecutive_closes_below,
                    "latest_close_gt_zone_upper": latest_close > zone_upper,
                    "latest_close_lt_zone_lower": latest_close < zone_lower,
                    "close_breach_count": metrics.breakout.close_breach_count,
                    "max_consecutive_breaches": metrics.breakout.max_consecutive_breaches,
                    "current_consecutive_breaches": metrics.breakout.current_consecutive_breaches,
                    "volume_expansion_at_breach": round(vol_at_breach, 2)
                    if vol_at_breach is not None
                    else None,
                },
                "interaction_profile": {
                    "total_touches": metrics.interactions.touch_count,
                    "touches_last_20_bars": metrics.interactions.touches_last_20_bars,
                    "bars_since_last_touch": metrics.interactions.bars_since_last_touch,
                    "hold_rate": metrics.rejection.hold_rate,
                    "rejection_rate": metrics.rejection.rejection_rate,
                    "median_rejection_wick_ratio": round(wick_ratio, 3)
                    if wick_ratio is not None
                    else None,
                    "wick_penetration_count": metrics.breakout.wick_penetration_count,
                    "false_breakout_count": metrics.breakout.false_breakout_count,
                    "breach_follow_through_rate": metrics.breakout.breach_follow_through_rate,
                    "gt_zero_reaction_ratio_3b": metrics.reaction.gt_zero_reaction_ratio_3b,
                },
            }
        )

    evaluations.sort(key=lambda item: abs(item["proximity"]["distance_points"]))

    limitations: list[str] = []
    if latest_atr is None:
        limitations.append("ATR is null due to insufficient bars; zone half-width uses 0.5% price fallback.")
    if any_missing_vol:
        limitations.append("Volume ratio at breach is null when baseline volume is zero or no breaches occurred.")

    return {
        "symbol": symbol,
        "latest_close": latest_close,
        "wilder_atr_14": round(latest_atr, 4) if latest_atr is not None else None,
        "total_bars_evaluated": len(bars),
        "breakout_evaluations": evaluations,
        "methods": [
            "sr-zone-atr-wilder-v1",
            "reaction-excursion-v2",
            "breakout-profile-v2",
        ],
        "limitations": limitations,
    }
