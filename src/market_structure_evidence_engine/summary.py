"""Compact, observation-only summaries for downstream consumers."""

from __future__ import annotations

from statistics import median

from .calculations.atr import wilder_atr
from .models import AnalysisRequest, AnalysisResult, ClosePosition


def summarize(request: AnalysisRequest, result: AnalysisResult) -> dict[str, object]:
    """Produce compact aggregates; raw rows remain available from ``analyze``."""
    bars = request.warmup_bars + request.bars
    baseline = next(item for item in result.configurations if item.configuration.is_baseline)
    zones = [item for item in baseline.observations if item.zone is not None]
    episodes = baseline.episodes
    atr_series = wilder_atr(bars, request.zone_configurations[
        next(i for i, c in enumerate(request.zone_configurations) if c.is_baseline)
    ].atr_period)
    last_analysis_index = len(bars) - 1
    atr = atr_series[last_analysis_index - 1] if last_analysis_index > 0 else None
    close = request.bars[-1].close
    latest_zone = zones[-1].zone if zones else None
    gaps = [
        (right.start_timestamp - left.start_timestamp).total_seconds()
        for left, right in zip(episodes, episodes[1:])
    ]
    outside = [o for o in baseline.observations if o.close_position in (ClosePosition.ABOVE, ClosePosition.BELOW)]
    volume_window = request.bars[-21:-1]
    avg_volume = sum(b.volume for b in volume_window) / len(volume_window) if volume_window else None
    momentum_start = request.bars[-21].close if len(request.bars) >= 21 else None
    morphology = {item.timestamp: item.morphology for item in result.candle_morphology}
    event_morphology = [morphology[o.timestamp] for o in baseline.observations
                        if o.range_intersects is True and o.timestamp in morphology]
    latest_candle = morphology.get(request.bars[-1].timestamp)
    def event_median(attribute: str) -> float | None:
        values = [getattr(item, attribute) for item in event_morphology
                  if getattr(item, attribute) is not None]
        return median(values) if values else None
    return {
        "symbol": request.symbol,
        "timeframe": request.timeframe,
        "window": {"from": result.analysis_start.isoformat(), "to": result.analysis_end.isoformat()},
        "reference": {"price": close, "timestamp": result.reference_timestamp.isoformat()},
        "structure": {
            "id": request.structure.structure_id,
            "type": "horizontal_zone",
            "side": request.structure.direction.value,
            "anchor": request.structure.anchor_price,
            "zone": None if latest_zone is None else {
                "lower": latest_zone.lower, "upper": latest_zone.upper,
                "width": latest_zone.full_width,
                "width_atr": latest_zone.full_width / atr if atr else None,
                "atr": atr,
            },
        },
        "observations": {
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
                "latest_close_position": baseline.observations[-1].close_position.value if baseline.observations[-1].close_position else None,
            },
            "candles": {
                "intersecting_bar_count": len(event_morphology),
                "median_body_ratio_at_interaction": event_median("body_ratio"),
                "median_upper_wick_ratio_at_interaction": event_median("upper_wick_ratio"),
                "median_lower_wick_ratio_at_interaction": event_median("lower_wick_ratio"),
                "latest": None if latest_candle is None else {
                    "body": latest_candle.body, "range": latest_candle.range,
                    "upper_wick": latest_candle.upper_wick, "lower_wick": latest_candle.lower_wick,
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
        },
        "methods": list(result.method_versions) + ["compact-structure-summary-v1"],
        "limitations": [
            "Reaction excursions, retests, candle-at-touch aggregates, benchmark-relative performance, and empirical breakout validity are not yet implemented.",
            "Volume ratio uses up to 20 preceding analysis bars; it is an activity comparison, not liquidity.",
        ],
    }
