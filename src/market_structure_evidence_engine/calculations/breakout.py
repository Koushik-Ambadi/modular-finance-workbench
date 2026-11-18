"""Calculation primitives for breakout profile, zone readiness, and breach verification."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .atr import wilder_atr
from .geometry import compute_structure_geometry
from .reactions import evaluate_interactions_and_reactions
from ..models import (
    HorizontalStructure,
    OHLCVBar,
    StructureDirection,
)


def evaluate_breakout_profile_for_levels(
    symbol: str,
    candidate_levels: Sequence[float],
    bars: Sequence[OHLCVBar],
    zone_atr_mult: float = 0.5,
) -> dict[str, Any]:
    """Evaluate breakout readiness, consecutive closes, volume confirmation, and supply absorption.

    Parameters:
    - symbol: Instrument identifier.
    - candidate_levels: List of key horizontal price resistance/breakout levels to evaluate.
    - bars: Chronological sequence of OHLCV bars.
    - zone_atr_mult: Half-width ATR multiplier for the zone boundary (default: 0.5).

    Returns:
    Structured summary of candidate breakout levels sorted by proximity with breach confirmation status.
    """
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if not candidate_levels:
        raise ValueError("candidate_levels sequence must not be empty")

    latest_bar = bars[-1]
    latest_close = float(latest_bar.close)
    atr_series = wilder_atr(bars, period=14)
    valid_atrs = [v for v in atr_series if v is not None]
    latest_atr = valid_atrs[-1] if valid_atrs else 1.0

    evaluations: list[dict[str, Any]] = []

    for level in candidate_levels:
        target_price = float(level)
        structure = HorizontalStructure(
            structure_id=f"lvl-{int(target_price)}",
            direction=StructureDirection.RESISTANCE,
            anchor_price=target_price,
        )

        geometry_series, _ = compute_structure_geometry(
            bars, structure, atr_series, zone_multiplier=zone_atr_mult
        )
        metrics, _, _ = evaluate_interactions_and_reactions(
            bars, geometry_series, StructureDirection.RESISTANCE, atr_series
        )

        zone_upper = round(target_price + zone_atr_mult * latest_atr, 4)
        zone_lower = round(target_price - zone_atr_mult * latest_atr, 4)
        dist_pts = round(latest_close - target_price, 4)
        dist_pct = round(((latest_close - target_price) / target_price) * 100.0, 2)
        dist_atr = round((latest_close - target_price) / latest_atr, 2) if latest_atr > 0 else 0.0

        consecutive_closes_above = 0
        for b in reversed(bars):
            if float(b.close) > target_price:
                consecutive_closes_above += 1
            else:
                break

        vol_at_breach = (
            metrics.volume.median_volume_ratio_at_breach
            or metrics.volume.latest_bar_volume_ratio
            or 1.0
        )
        is_confirmed = (
            (consecutive_closes_above >= 2)
            or (consecutive_closes_above >= 1 and vol_at_breach >= 1.3 and latest_close > zone_upper)
        )

        false_breakouts = metrics.breakout.false_breakout_count
        wick_ratio = metrics.rejection.median_rejection_wick_ratio or 0.0

        if false_breakouts >= 2 or (wick_ratio > 0.45 and not is_confirmed):
            risk_level = "elevated_breach_reversals"
            risk_reason = "Historical breach reversals (false_breakout_count >= 2) or median rejection wick ratio > 0.45"
        elif vol_at_breach < 0.9 and is_confirmed:
            risk_level = "low_volume_expansion"
            risk_reason = "Confirmed close above boundary with volume_at_breach < 0.9x baseline"
        elif is_confirmed:
            risk_level = "confirmed_above_boundary"
            risk_reason = "Multiple confirmed daily closes above boundary level"
        else:
            risk_level = "boundary_containment"
            risk_reason = "Price within boundary zone without confirmed close above"

        evaluations.append({
            "target_level": target_price,
            "zone_bounds": {
                "lower": zone_lower,
                "center": target_price,
                "upper": zone_upper,
                "half_width_atr": round(zone_atr_mult * latest_atr, 4),
            },
            "position": metrics.proximity.position,
            "proximity": {
                "distance_points": dist_pts,
                "distance_percent": dist_pct,
                "distance_atr": dist_atr,
            },
            "breakout_status": {
                "is_confirmed_breakout": is_confirmed,
                "consecutive_closes_above": consecutive_closes_above,
                "consecutive_closes_below": metrics.breakout.current_consecutive_breaches if metrics.proximity.position == "below" else 0,
                "volume_expansion_at_breach": round(vol_at_breach, 2),
            },
            "interaction_profile": {
                "total_touches": metrics.interactions.touch_count,
                "touches_last_20_bars": metrics.interactions.touches_last_20_bars,
                "bars_since_last_touch": metrics.interactions.bars_since_last_touch,
                "median_rejection_wick_ratio": round(wick_ratio, 3),
                "false_breakout_count": false_breakouts,
                "favorable_bounce_ratio": metrics.reaction.favorable_bounce_ratio,
            },
            "failure_risk": {
                "risk_level": risk_level,
                "reason": risk_reason,
            },
        })

    evaluations.sort(key=lambda item: abs(item["proximity"]["distance_points"]))

    return {
        "symbol": symbol,
        "latest_close": latest_close,
        "wilder_atr_14": round(latest_atr, 4),
        "total_bars_evaluated": len(bars),
        "breakout_evaluations": evaluations,
    }
