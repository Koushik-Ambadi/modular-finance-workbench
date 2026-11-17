"""Empirical reaction, rejection, penetration, and trajectory calculations.

Measures price behavior around supplied structures over time:
- Rejection wicks (defense ratio)
- Forward reaction velocity / excursions (1, 3, 5, 10 bars in % and ATR units)
- Close breaches, wick probes, false breakouts, and hold rates
- Activity/volume ratios relative to trailing 20-bar SMA baseline
- Objective strengthening vs weakening trajectory deltas (recent vs historical)
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import median

from ..models import (
    BreakoutMetrics,
    InteractionEpisode,
    InteractionMetrics,
    OHLCVBar,
    ProximityMetrics,
    ReactionMetrics,
    RejectionMetrics,
    StructureDirection,
    StructureMetrics,
    TrajectoryMetrics,
    VolumeMetrics,
)
from .geometry import BarGeometry


@dataclass(frozen=True, slots=True)
class BarInteractionEvent:
    bar_index: int
    timestamp: datetime
    approach_side: str | None
    rejection_wick_ratio: float
    penetration_depth: float
    closed_beyond: bool
    wick_penetration: bool
    volume_ratio: float | None
    return_1_bar: float | None
    return_3_bar: float | None
    return_5_bar: float | None
    atr_return_1_bar: float | None
    atr_return_3_bar: float | None
    atr_return_5_bar: float | None


def evaluate_interactions_and_reactions(
    bars: Sequence[OHLCVBar],
    geometry_series: Sequence[BarGeometry],
    direction: StructureDirection,
    atr_values: Sequence[float | None],
    configuration_id: str = "default",
) -> tuple[StructureMetrics, list[InteractionEpisode], list[BarInteractionEvent]]:
    """Evaluate all interaction, rejection, and forward-excursion metrics."""
    total_bars = len(bars)
    if total_bars == 0 or len(geometry_series) != total_bars:
        raise ValueError("bars and geometry_series must have equal non-zero length")

    # 1. Precalculate trailing 20-bar volume baselines
    vol_baselines: list[float | None] = []
    for i in range(total_bars):
        if i == 0:
            vol_baselines.append(None)
        else:
            lookback = max(0, i - 20)
            prior_volumes = [b.volume for b in bars[lookback:i]]
            vol_baselines.append(sum(prior_volumes) / len(prior_volumes) if prior_volumes else None)

    # 2. Iterate bars and record interaction events
    touch_events: list[BarInteractionEvent] = []
    intersects_flags: list[bool] = []
    breach_flags: list[bool] = []
    approach_sides: list[str | None] = []

    for i, bar in enumerate(bars):
        geo = geometry_series[i]
        intersects = (bar.high >= geo.lower) and (bar.low <= geo.upper)
        intersects_flags.append(intersects)

        # Approach side
        if i == 0:
            app_side = None
        else:
            prev_close = bars[i - 1].close
            if prev_close > geo.upper:
                app_side = "from_above"
            elif prev_close < geo.lower:
                app_side = "from_below"
            else:
                app_side = "inside"
        approach_sides.append(app_side)

        # Breach condition
        if direction == StructureDirection.SUPPORT:
            closed_beyond = bar.close < geo.lower
            wick_probe = (bar.low < geo.lower) and (not closed_beyond)
            depth = max(0.0, geo.upper - bar.low)
        elif direction == StructureDirection.RESISTANCE:
            closed_beyond = bar.close > geo.upper
            wick_probe = (bar.high > geo.upper) and (not closed_beyond)
            depth = max(0.0, bar.high - geo.lower)
        else:  # TWO_WAY
            closed_beyond = (bar.close < geo.lower) or (bar.close > geo.upper)
            wick_probe = ((bar.low < geo.lower) or (bar.high > geo.upper)) and (not closed_beyond)
            depth = max(0.0, geo.upper - bar.low, bar.high - geo.lower)

        breach_flags.append(closed_beyond)

        if not intersects:
            continue

        # Rejection wick ratio
        bar_range = bar.high - bar.low
        if bar_range > 0:
            if direction == StructureDirection.SUPPORT:
                lower_wick = min(bar.open, bar.close) - bar.low
                rejection_ratio = max(0.0, lower_wick / bar_range)
            elif direction == StructureDirection.RESISTANCE:
                upper_wick = bar.high - max(bar.open, bar.close)
                rejection_ratio = max(0.0, upper_wick / bar_range)
            else:
                dist_lower = abs(bar.close - geo.lower)
                dist_upper = abs(bar.close - geo.upper)
                if dist_lower <= dist_upper:
                    lower_wick = min(bar.open, bar.close) - bar.low
                    rejection_ratio = max(0.0, lower_wick / bar_range)
                else:
                    upper_wick = bar.high - max(bar.open, bar.close)
                    rejection_ratio = max(0.0, upper_wick / bar_range)
        else:
            rejection_ratio = 0.0

        # Volume ratio vs trailing 20 SMA
        v_base = vol_baselines[i]
        vol_ratio = (bar.volume / v_base) if (v_base and v_base > 0) else None

        # Pre-event ATR for forward normalization
        pre_atr = atr_values[i - 1] if i > 0 and i - 1 < len(atr_values) else None
        if pre_atr is None and atr_values:
            pre_atr = next((v for v in atr_values if v is not None), None)

        # Forward reaction returns at 1, 3, 5 bars
        def calc_forward_return(h: int) -> tuple[float | None, float | None]:
            if i + h >= total_bars:
                return None, None
            future_close = bars[i + h].close
            delta_price = future_close - bar.close
            raw_return = (delta_price / bar.close) * 100.0

            if direction == StructureDirection.SUPPORT:
                dir_return = raw_return
                dir_delta = delta_price
            elif direction == StructureDirection.RESISTANCE:
                dir_return = -raw_return
                dir_delta = -delta_price
            else:
                if app_side == "from_above":
                    dir_return = raw_return
                    dir_delta = delta_price
                else:
                    dir_return = -raw_return
                    dir_delta = -delta_price

            atr_norm = (dir_delta / pre_atr) if (pre_atr and pre_atr > 0) else None
            return dir_return, atr_norm

        ret_1, atr_1 = calc_forward_return(1)
        ret_3, atr_3 = calc_forward_return(3)
        ret_5, atr_5 = calc_forward_return(5)

        touch_events.append(
            BarInteractionEvent(
                bar_index=i,
                timestamp=bar.timestamp,
                approach_side=app_side,
                rejection_wick_ratio=rejection_ratio,
                penetration_depth=depth,
                closed_beyond=closed_beyond,
                wick_penetration=wick_probe,
                volume_ratio=vol_ratio,
                return_1_bar=ret_1,
                return_3_bar=ret_3,
                return_5_bar=ret_5,
                atr_return_1_bar=atr_1,
                atr_return_3_bar=atr_3,
                atr_return_5_bar=atr_5,
            )
        )

    # 3. Group episodes
    episodes = _build_episodes(bars, intersects_flags, approach_sides, configuration_id)

    # 4. False breakout detection (breach that recovers within 1-3 bars)
    false_breakouts = 0
    for i in range(total_bars):
        if breach_flags[i]:
            recovered = False
            for look_ahead in (1, 2, 3):
                if i + look_ahead < total_bars and not breach_flags[i + look_ahead]:
                    recovered = True
                    break
            if recovered:
                false_breakouts += 1

    # 5. Consecutive breach runs
    max_consecutive = 0
    current_run = 0
    for b in breach_flags:
        if b:
            current_run += 1
            if current_run > max_consecutive:
                max_consecutive = current_run
        else:
            current_run = 0

    latest_consecutive = 0
    for b in reversed(breach_flags):
        if b:
            latest_consecutive += 1
        else:
            break

    # 6. Interaction Metrics
    touch_count = len(touch_events)
    touches_above = sum(1 for e in touch_events if e.approach_side == "from_above")
    touches_below = sum(1 for e in touch_events if e.approach_side == "from_below")
    last_touch_ts = touch_events[-1].timestamp if touch_events else None
    bars_since_last = (total_bars - 1 - touch_events[-1].bar_index) if touch_events else None

    cutoff_20 = max(0, total_bars - 20)
    touches_20 = sum(1 for e in touch_events if e.bar_index >= cutoff_20)

    gaps = [
        (touch_events[k].bar_index - touch_events[k - 1].bar_index)
        for k in range(1, len(touch_events))
    ]
    median_gap = float(median(gaps)) if gaps else None

    # 7. Rejection Metrics
    wick_ratios = [e.rejection_wick_ratio for e in touch_events]
    median_wick = float(median(wick_ratios)) if wick_ratios else None
    latest_wick = wick_ratios[-1] if wick_ratios else None
    close_breach_count = sum(1 for e in touch_events if e.closed_beyond)
    wick_probe_count = sum(1 for e in touch_events if e.wick_penetration)
    hold_rate = (
        (touch_count - close_breach_count) / touch_count
        if touch_count > 0
        else None
    )

    # 8. Reaction Metrics
    r1 = [e.return_1_bar for e in touch_events if e.return_1_bar is not None]
    r3 = [e.return_3_bar for e in touch_events if e.return_3_bar is not None]
    r5 = [e.return_5_bar for e in touch_events if e.return_5_bar is not None]
    a1 = [e.atr_return_1_bar for e in touch_events if e.atr_return_1_bar is not None]
    a3 = [e.atr_return_3_bar for e in touch_events if e.atr_return_3_bar is not None]
    a5 = [e.atr_return_5_bar for e in touch_events if e.atr_return_5_bar is not None]

    med_r1 = float(median(r1)) if r1 else None
    med_r3 = float(median(r3)) if r3 else None
    med_r5 = float(median(r5)) if r5 else None
    med_a1 = float(median(a1)) if a1 else None
    med_a3 = float(median(a3)) if a3 else None
    med_a5 = float(median(a5)) if a5 else None

    favorable_bounces = sum(1 for ret in r3 if ret > 0)
    fav_ratio = (favorable_bounces / len(r3)) if r3 else None

    # 9. Volume Metrics
    touch_vols = [e.volume_ratio for e in touch_events if e.volume_ratio is not None]
    breach_vols = [e.volume_ratio for e in touch_events if e.closed_beyond and e.volume_ratio is not None]
    med_vol_touch = float(median(touch_vols)) if touch_vols else None
    med_vol_breach = float(median(breach_vols)) if breach_vols else None
    latest_vol_ratio = (bars[-1].volume / vol_baselines[-1]) if (vol_baselines[-1] and vol_baselines[-1] > 0) else None

    # 10. Trajectory Strengthening vs Weakening Deltas
    if touch_count >= 3:
        k_recent = min(3, max(1, touch_count // 2))
        recent_group = touch_events[-k_recent:]
        hist_group = touch_events[:-k_recent]

        recent_r3 = [e.return_3_bar for e in recent_group if e.return_3_bar is not None]
        hist_r3 = [e.return_3_bar for e in hist_group if e.return_3_bar is not None]
        if recent_r3 and hist_r3:
            ret_delta = float(median(recent_r3) - median(hist_r3))
        else:
            recent_r1 = [e.return_1_bar for e in recent_group if e.return_1_bar is not None]
            hist_r1 = [e.return_1_bar for e in hist_group if e.return_1_bar is not None]
            ret_delta = float(median(recent_r1) - median(hist_r1)) if recent_r1 and hist_r1 else None

        recent_wicks = [e.rejection_wick_ratio for e in recent_group]
        hist_wicks = [e.rejection_wick_ratio for e in hist_group]
        wick_delta = float(median(recent_wicks) - median(hist_wicks)) if recent_wicks and hist_wicks else None

        recent_depths = [e.penetration_depth for e in recent_group]
        hist_depths = [e.penetration_depth for e in hist_group]
        depth_delta = float(median(recent_depths) - median(hist_depths)) if recent_depths and hist_depths else None

        if len(touch_events) >= 4:
            recent_gaps = [
                (touch_events[idx].bar_index - touch_events[idx - 1].bar_index)
                for idx in range(touch_count - k_recent, touch_count)
                if idx > 0
            ]
            hist_gaps = [
                (touch_events[idx].bar_index - touch_events[idx - 1].bar_index)
                for idx in range(1, touch_count - k_recent)
            ]
            gap_delta = float(median(recent_gaps) - median(hist_gaps)) if recent_gaps and hist_gaps else None
        else:
            gap_delta = None

        trajectory = TrajectoryMetrics(
            sample_count=touch_count,
            recent_touches_evaluated=k_recent,
            reaction_return_delta=ret_delta,
            rejection_wick_delta=wick_delta,
            test_gap_delta=gap_delta,
            penetration_depth_delta=depth_delta,
            status="active_trajectory",
        )
    else:
        trajectory = TrajectoryMetrics(
            sample_count=touch_count,
            recent_touches_evaluated=0,
            reaction_return_delta=None,
            rejection_wick_delta=None,
            test_gap_delta=None,
            penetration_depth_delta=None,
            status="insufficient_touch_history",
        )

    # 11. Proximity at reference (latest) bar
    last_bar = bars[-1]
    last_geo = geometry_series[-1]
    last_atr = atr_values[-1] if atr_values and atr_values[-1] is not None else None
    dist = last_bar.close - last_geo.center
    dist_pct = (dist / last_bar.close) * 100.0 if last_bar.close else 0.0
    dist_atr = (dist / last_atr) if (last_atr and last_atr > 0) else None

    if last_bar.close > last_geo.upper:
        pos = "above"
    elif last_bar.close < last_geo.lower:
        pos = "below"
    else:
        pos = "inside"

    proximity = ProximityMetrics(
        reference_price=last_bar.close,
        structure_level=last_geo.center,
        distance=dist,
        distance_percent=dist_pct,
        distance_atr=dist_atr,
        position=pos,
    )

    metrics = StructureMetrics(
        proximity=proximity,
        interactions=InteractionMetrics(
            touch_count=touch_count,
            episode_count=len(episodes),
            touches_from_above=touches_above,
            touches_from_below=touches_below,
            last_touch_timestamp=last_touch_ts,
            bars_since_last_touch=bars_since_last,
            touches_last_20_bars=touches_20,
            median_gap_bars=median_gap,
        ),
        rejection=RejectionMetrics(
            median_rejection_wick_ratio=median_wick,
            latest_rejection_wick_ratio=latest_wick,
            hold_rate=hold_rate,
        ),
        reaction=ReactionMetrics(
            horizon_1_bar_median_return_percent=med_r1,
            horizon_3_bar_median_return_percent=med_r3,
            horizon_5_bar_median_return_percent=med_r5,
            horizon_1_bar_median_atr=med_a1,
            horizon_3_bar_median_atr=med_a3,
            horizon_5_bar_median_atr=med_a5,
            favorable_bounce_ratio=fav_ratio,
        ),
        breakout=BreakoutMetrics(
            wick_penetration_count=wick_probe_count,
            close_breach_count=close_breach_count,
            max_consecutive_breaches=max_consecutive,
            current_consecutive_breaches=latest_consecutive,
            false_breakout_count=false_breakouts,
        ),
        volume=VolumeMetrics(
            median_volume_ratio_at_touch=med_vol_touch,
            median_volume_ratio_at_breach=med_vol_breach,
            latest_bar_volume_ratio=latest_vol_ratio,
        ),
        trajectory=trajectory,
    )

    return metrics, episodes, touch_events


def _build_episodes(
    bars: Sequence[OHLCVBar],
    intersects_flags: list[bool],
    approach_sides: list[str | None],
    configuration_id: str,
) -> list[InteractionEpisode]:
    episodes: list[InteractionEpisode] = []
    start: datetime | None = None
    last_interaction: datetime | None = None
    exit_timestamp: datetime | None = None
    count = 0
    app_side: str | None = None

    def close_episode() -> None:
        nonlocal start, last_interaction, exit_timestamp, count, app_side
        if start is None or last_interaction is None:
            return
        episodes.append(
            InteractionEpisode(
                episode_id=f"{configuration_id}-episode-{len(episodes) + 1:04d}",
                start_timestamp=start,
                last_interaction_timestamp=last_interaction,
                exit_timestamp=exit_timestamp,
                intersecting_bar_count=count,
                starts_at_available_boundary=False,
                approach_side=app_side,
            )
        )
        start = None
        last_interaction = None
        exit_timestamp = None
        count = 0
        app_side = None

    for i, bar in enumerate(bars):
        if intersects_flags[i]:
            if start is None:
                start = bar.timestamp
                app_side = approach_sides[i]
            last_interaction = bar.timestamp
            count += 1
        elif start is not None:
            exit_timestamp = bar.timestamp
            close_episode()

    if start is not None:
        close_episode()

    return episodes
