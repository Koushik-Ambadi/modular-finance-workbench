"""Compact, observation-only summaries for downstream consumers."""

from __future__ import annotations

from statistics import median
from typing import Any

from .calculations.atr import wilder_atr
from .models import (
    AnalysisRequest,
    AnalysisResult,
    ClosePosition,
    EntryAuditResult,
    MultiStructureResult,
    StructuralDiagnostics,
    TrajectoryMetrics,
)


def _format_bar_context(diag: StructuralDiagnostics, detail_level: str) -> dict[str, object]:
    if detail_level == "compact":
        return {
            "range_positions": {str(k): v for k, v in diag.range_positions.items()},
            "sma_values": {str(k): v for k, v in diag.sma_values.items()},
            "sma_distances_percent": {str(k): v for k, v in diag.sma_distances_percent.items()},
            "trend_alignment": diag.trend_alignment,
            "momentum_percent": {str(k): v for k, v in diag.momentum_percent.items()},
            "candle": {
                "close_location": diag.intrabar_close_location,
                "lower_wick_ratio": diag.lower_wick_ratio,
                "upper_wick_ratio": diag.upper_wick_ratio,
                "body_ratio": diag.body_ratio,
            },
            "volume_ratio_vs_baseline": diag.volume_ratio_vs_baseline,
        }
    return diag.to_dict()


def _format_trajectory(t: TrajectoryMetrics, detail_level: str) -> dict[str, object]:
    if detail_level == "compact" and t.status == "insufficient_touch_history":
        return {
            "sample_count": t.sample_count,
            "status": t.status,
        }
    return {
        "sample_count": t.sample_count,
        "recent_touches_evaluated": t.recent_touches_evaluated,
        "reaction_return_delta": t.reaction_return_delta,
        "rejection_wick_delta": t.rejection_wick_delta,
        "test_gap_delta": t.test_gap_delta,
        "penetration_depth_delta": t.penetration_depth_delta,
        "status": t.status,
    }


def _build_legacy_observations(
    request: AnalysisRequest,
    result: AnalysisResult,
    atr: float | None,
    close: float,
) -> dict[str, object]:
    baseline = next(item for item in result.configurations if item.configuration.is_baseline)
    episodes = baseline.episodes
    gaps = [
        (right.start_timestamp - left.start_timestamp).total_seconds()
        for left, right in zip(episodes, episodes[1:])
    ]
    outside = [o for o in baseline.observations if o.close_position in (ClosePosition.ABOVE, ClosePosition.BELOW)]
    volume_window = request.bars[-21:-1]
    avg_volume = sum(b.volume for b in volume_window) / len(volume_window) if volume_window else None
    momentum_start = request.bars[-21].close if len(request.bars) >= 21 else None

    morphology = {item.timestamp: item.morphology for item in result.candle_morphology}
    event_morphology = [
        morphology[o.timestamp]
        for o in baseline.observations
        if o.range_intersects is True and o.timestamp in morphology
    ]
    latest_candle = morphology.get(request.bars[-1].timestamp)

    def event_median(attribute: str) -> float | None:
        values = [
            getattr(item, attribute)
            for item in event_morphology
            if getattr(item, attribute) is not None
        ]
        return median(values) if values else None

    return {
        "interactions": {
            "episode_count": len(episodes),
            "intersecting_bars": sum(e.intersecting_bar_count for e in episodes),
            "from_above": sum(e.approach_side == "from_above" for e in episodes),
            "from_below": sum(e.approach_side == "from_below" for e in episodes),
            "median_gap_seconds": median(gaps) if gaps else None,
            "last_interaction": episodes[-1].last_interaction_timestamp.isoformat() if episodes else None,
        },
        "boundary": {
            "outside_close_count": len(outside),
            "latest_close_position": baseline.observations[-1].close_position.value
            if baseline.observations[-1].close_position
            else None,
        },
        "candles": {
            "intersecting_bar_count": len(event_morphology),
            "median_body_ratio_at_interaction": event_median("body_ratio"),
            "median_upper_wick_ratio_at_interaction": event_median("upper_wick_ratio"),
            "median_lower_wick_ratio_at_interaction": event_median("lower_wick_ratio"),
            "latest": None
            if latest_candle is None
            else {
                "body": latest_candle.body,
                "range": latest_candle.range,
                "upper_wick": latest_candle.upper_wick,
                "lower_wick": latest_candle.lower_wick,
                "body_ratio": latest_candle.body_ratio,
                "upper_wick_ratio": latest_candle.upper_wick_ratio,
                "lower_wick_ratio": latest_candle.lower_wick_ratio,
                "close_location": latest_candle.close_location,
            },
        },
        "context": {
            "atr": atr,
            "atr_percent": atr / close * 100 if atr is not None and close else None,
            "return_20_bars_percent": (close / momentum_start - 1) * 100 if momentum_start else None,
            "volume": request.bars[-1].volume,
            "volume_vs_prior_20_mean": request.bars[-1].volume / avg_volume if avg_volume else None,
        },
    }


def summarize(
    request: AnalysisRequest,
    result: AnalysisResult,
    *,
    detail_level: str = "standard",
    legacy_compat: bool = False,
) -> dict[str, object]:
    """Produce compact, grouped aggregates; raw rows remain available from analyze."""
    if detail_level not in ("compact", "standard", "full"):
        raise ValueError("detail_level must be 'compact', 'standard', or 'full'")

    bars = request.warmup_bars + request.bars
    baseline = next(item for item in result.configurations if item.configuration.is_baseline)
    zones = [item for item in baseline.observations if item.zone is not None]

    baseline_idx = next(i for i, c in enumerate(request.zone_configurations) if c.is_baseline)
    atr_series = wilder_atr(bars, request.zone_configurations[baseline_idx].atr_period)
    last_analysis_index = len(bars) - 1
    atr = atr_series[last_analysis_index - 1] if last_analysis_index > 0 else None
    close = request.bars[-1].close
    latest_zone = zones[-1].zone if zones else None

    m = result.metrics
    primary_struct = result.structure
    struct_type = getattr(primary_struct, "structure_type", None)
    type_str = struct_type.value if hasattr(struct_type, "value") else "horizontal_zone"
    direction_val = getattr(primary_struct, "direction", None)
    side_str = direction_val.value if hasattr(direction_val, "value") else str(direction_val or "support")

    payload: dict[str, object] = {
        "symbol": request.symbol,
        "timeframe": request.timeframe,
        "window": {
            "from": result.analysis_start.isoformat(),
            "to": result.analysis_end.isoformat(),
        },
        "reference": {
            "price": close,
            "timestamp": result.reference_timestamp.isoformat(),
            "atr": atr,
            "atr_percent": (atr / close * 100.0) if atr is not None and close else None,
        },
        "structure": {
            "id": primary_struct.structure_id,
            "type": type_str,
            "side": side_str,
            "zone": None
            if latest_zone is None
            else {
                "lower": latest_zone.lower,
                "upper": latest_zone.upper,
                "width": latest_zone.full_width,
                "width_atr": latest_zone.full_width / atr if atr else None,
                "atr": atr,
            },
        },
    }

    if legacy_compat:
        payload["observations"] = _build_legacy_observations(request, result, atr, close)

    if m is not None:
        payload["proximity"] = {
            "reference_price": m.proximity.reference_price,
            "structure_level": m.proximity.structure_level,
            "distance": m.proximity.distance,
            "distance_percent": m.proximity.distance_percent,
            "distance_atr": m.proximity.distance_atr,
            "position": m.proximity.position,
        }
        payload["interactions_summary"] = {
            "touch_count": m.interactions.touch_count,
            "episode_count": m.interactions.episode_count,
            "touches_from_above": m.interactions.touches_from_above,
            "touches_from_below": m.interactions.touches_from_below,
            "last_touch_timestamp": m.interactions.last_touch_timestamp.isoformat()
            if m.interactions.last_touch_timestamp
            else None,
            "bars_since_last_touch": m.interactions.bars_since_last_touch,
            "touches_last_20_bars": m.interactions.touches_last_20_bars,
            "median_gap_bars": m.interactions.median_gap_bars,
        }
        fwd_reactions: dict[str, object] = {
            "horizon_3_bar_median_return_percent": m.reaction.horizon_3_bar_median_return_percent,
            "horizon_3_bar_median_atr": m.reaction.horizon_3_bar_median_atr,
            "gt_zero_reaction_ratio_3b": m.reaction.gt_zero_reaction_ratio_3b,
            "horizon_median_return_percent": {str(k): v for k, v in m.reaction.horizon_median_return_percent.items()},
            "horizon_median_atr": {str(k): v for k, v in m.reaction.horizon_median_atr.items()},
            "multi_horizon_bounce_rate": {str(k): v for k, v in m.reaction.multi_horizon_bounce_rate.items()},
        }
        if detail_level != "compact" or legacy_compat:
            fwd_reactions["horizon_1_bar_median_return_percent"] = m.reaction.horizon_1_bar_median_return_percent
            fwd_reactions["horizon_5_bar_median_return_percent"] = m.reaction.horizon_5_bar_median_return_percent
            fwd_reactions["horizon_1_bar_median_atr"] = m.reaction.horizon_1_bar_median_atr
            fwd_reactions["horizon_5_bar_median_atr"] = m.reaction.horizon_5_bar_median_atr
        if legacy_compat:
            fwd_reactions["favorable_bounce_ratio"] = m.reaction.gt_zero_reaction_ratio_3b

        payload["rejection_and_bounce"] = {
            "median_rejection_wick_ratio": m.rejection.median_rejection_wick_ratio,
            "latest_rejection_wick_ratio": m.rejection.latest_rejection_wick_ratio,
            "hold_rate": m.rejection.hold_rate,
            "rejection_rate": m.rejection.rejection_rate,
            "forward_reactions": fwd_reactions,
        }
        payload["penetration_and_break"] = {
            "wick_penetration_count": m.breakout.wick_penetration_count,
            "close_breach_count": m.breakout.close_breach_count,
            "max_consecutive_breaches": m.breakout.max_consecutive_breaches,
            "current_consecutive_breaches": m.breakout.current_consecutive_breaches,
            "false_breakout_count": m.breakout.false_breakout_count,
            "breach_follow_through_rate": m.breakout.breach_follow_through_rate,
        }
        payload["volume_and_activity"] = {
            "median_volume_ratio_at_touch": m.volume.median_volume_ratio_at_touch,
            "median_volume_ratio_at_breach": m.volume.median_volume_ratio_at_breach,
            "latest_bar_volume_ratio": m.volume.latest_bar_volume_ratio,
        }
        payload["trajectory"] = _format_trajectory(m.trajectory, detail_level)
        if m.diagnostics is not None:
            if detail_level == "compact":
                payload["bar_context"] = _format_bar_context(m.diagnostics, "compact")
            else:
                payload["structural_diagnostics"] = m.diagnostics.to_dict()

    if result.confluence:
        payload["confluence_clusters"] = [
            {
                "cluster_id": c.cluster_id,
                "min_price": c.min_price,
                "max_price": c.max_price,
                "mean_price": c.mean_price,
                "structures": list(c.structures),
                "structure_count": c.structure_count,
                "distance_from_current": c.distance_from_current,
                "distance_atr": c.distance_atr,
            }
            for c in result.confluence
        ]

    if detail_level != "compact" or legacy_compat:
        payload["methods"] = list(result.method_versions) + ["compact-structure-summary-v3"]
        payload["limitations"] = [
            "Observations are strictly descriptive facts and do not constitute trading signals or buy/sell decisions.",
            "Forward reaction excursions near the end of the OHLCV sequence are censored.",
            "Volume comparisons use a trailing 20-bar baseline and reflect activity, not full order book liquidity.",
        ]
    else:
        payload["methods"] = list(result.method_versions)
        if atr is None:
            payload["limitations"] = ["ATR is null due to insufficient bars or zero intrabar range."]

    return payload


def summarize_multi(
    result: MultiStructureResult,
    *,
    detail_level: str = "standard",
    legacy_compat: bool = False,
) -> dict[str, object]:
    """Produce a concise multi-structure summary with hoisted bar_context, confluence, and nearest levels."""
    if detail_level not in ("compact", "standard", "full"):
        raise ValueError("detail_level must be 'compact', 'standard', or 'full'")

    structures_summarized: list[dict[str, object]] = []
    for s in result.structures:
        m = s.metrics
        rej_block: dict[str, object] = {
            "median_wick_ratio": m.rejection.median_rejection_wick_ratio,
            "hold_rate": m.rejection.hold_rate,
            "rejection_rate": m.rejection.rejection_rate,
            "reaction_3_bar_percent": m.reaction.horizon_3_bar_median_return_percent,
            "reaction_3_bar_atr": m.reaction.horizon_3_bar_median_atr,
            "gt_zero_reaction_ratio_3b": m.reaction.gt_zero_reaction_ratio_3b,
            "horizon_median_return_percent": {str(k): v for k, v in m.reaction.horizon_median_return_percent.items()},
            "multi_horizon_bounce_rate": {str(k): v for k, v in m.reaction.multi_horizon_bounce_rate.items()},
        }
        if detail_level != "compact":
            rej_block["horizon_median_atr"] = {str(k): v for k, v in m.reaction.horizon_median_atr.items()}
        if legacy_compat:
            rej_block["favorable_bounce_ratio"] = m.reaction.gt_zero_reaction_ratio_3b

        struct_dict: dict[str, object] = {
            "structure_id": s.structure_id,
            "structure_type": s.structure_type,
            "direction": s.direction,
            "reference_level": s.reference_level,
            "proximity": {
                "distance": m.proximity.distance,
                "distance_percent": m.proximity.distance_percent,
                "distance_atr": m.proximity.distance_atr,
                "position": m.proximity.position,
            },
            "interactions": {
                "touch_count": m.interactions.touch_count,
                "episode_count": m.interactions.episode_count,
                "touches_from_above": m.interactions.touches_from_above,
                "touches_from_below": m.interactions.touches_from_below,
                "last_touch": m.interactions.last_touch_timestamp.isoformat() if m.interactions.last_touch_timestamp else None,
                "bars_since_last_touch": m.interactions.bars_since_last_touch,
            },
            "rejection_and_bounce": rej_block,
            "penetration_and_break": {
                "wick_penetrations": m.breakout.wick_penetration_count,
                "close_breaches": m.breakout.close_breach_count,
                "false_breakouts": m.breakout.false_breakout_count,
                "breach_follow_through_rate": m.breakout.breach_follow_through_rate,
            },
            "volume": {
                "volume_ratio_at_touch": m.volume.median_volume_ratio_at_touch,
            },
            "trajectory": _format_trajectory(m.trajectory, detail_level),
        }
        if detail_level != "compact":
            struct_dict["details"] = s.details
        if legacy_compat and m.diagnostics is not None:
            struct_dict["structural_diagnostics"] = m.diagnostics.to_dict()
        structures_summarized.append(struct_dict)

    confluence_list = [
        {
            "cluster_id": c.cluster_id,
            "min_price": c.min_price,
            "max_price": c.max_price,
            "mean_price": c.mean_price,
            "structures": list(c.structures),
            "structure_count": c.structure_count,
            "distance_from_current": c.distance_from_current,
            "distance_atr": c.distance_atr,
        }
        for c in result.confluence_clusters
    ]

    payload: dict[str, object] = {
        "symbol": result.symbol,
        "timeframe": result.timeframe,
        "window": {
            "from": result.analysis_start.isoformat(),
            "to": result.analysis_end.isoformat(),
        },
        "reference": {
            "price": result.reference_price,
            "timestamp": result.reference_timestamp.isoformat(),
            "atr": result.reference_atr,
        },
        "bar_context": _format_bar_context(result.bar_context, detail_level)
        if result.bar_context is not None
        else None,
        "structures_count": len(result.structures),
        "structures": structures_summarized,
        "confluence_clusters": confluence_list,
        "nearest_support": result.nearest_support,
        "nearest_resistance": result.nearest_resistance,
        "methods": list(result.method_versions),
    }

    if detail_level != "compact" or legacy_compat:
        payload["limitations"] = [
            "Observations are strictly descriptive facts and do not constitute trading signals or buy/sell decisions.",
            "Forward reaction excursions near the end of the OHLCV sequence are censored.",
            "Confluence clusters group structures within 0.5 ATR distance of each other at reference price.",
        ]
    elif result.reference_atr is None:
        payload["limitations"] = ["ATR is null due to insufficient bars or zero intrabar range."]

    return payload


def summarize_entry_audit(
    result: EntryAuditResult,
    *,
    detail_level: str = "standard",
) -> dict[str, object]:
    """Produce a concise dictionary representation of an entry audit."""
    if detail_level not in ("compact", "standard", "full"):
        raise ValueError("detail_level must be 'compact', 'standard', or 'full'")

    if detail_level == "compact":
        compact_diag: dict[str, Any] = dict(_format_bar_context(result.diagnostics, "compact"))
        compact_diag["threshold_exceedances"] = dict(result.diagnostics.threshold_exceedances)
        return {
            "schema_version": result.schema_version,
            "symbol": result.symbol,
            "entry_date": result.entry_date,
            "entry_price": result.entry_price,
            "reference_close": result.reference_close,
            "entry_day_range": dict(result.entry_day_range),
            "entry_efficiency_percentile": result.entry_efficiency_percentile,
            "diagnostics": compact_diag,
            "stated_reason": result.stated_reason,
            "premise_verification": dict(result.premise_verification),
        }
    return result.to_dict()
