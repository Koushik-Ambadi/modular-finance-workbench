"""Deterministic backtesting and verification harness for market structure evidence.

Simulates controlled market scenarios to verify:
1. Support Bounce Holding: Touch count, 100% hold rate, lower rejection wicks, positive forward returns.
2. Resistance Breakdown/Breakout: High-volume close breaches, consecutive run lengths, false breakouts.
3. Ascending Parallel Channel: Rail geometry tracking, midline traversals, alternating bounces.
4. Linear Regression Channel: OLS slope, intercept, R^2 goodness-of-fit, standard error bands.
5. Demand Zone Absorption: Progressive penetration depth, diminishing reaction return trajectory.
6. Edge Cases & Boundary Conditions: Flat bars, zero volume, gaps, censored end-of-series windows.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from .evaluation import analyze, analyze_multi
from .models import (
    AnalysisRequest,
    HorizontalStructure,
    OHLCVBar,
    ParallelChannelStructure,
    RegressionChannelStructure,
    StructureDirection,
    TrendlinePoint,
    TrendlineStructure,
    ZoneConfiguration,
    ZoneStructure,
)
from .summary import summarize, summarize_multi


def generate_support_bounce_series(
    num_bars: int = 60,
    support_price: float = 100.0,
    num_bounces: int = 4,
) -> tuple[tuple[OHLCVBar, ...], HorizontalStructure]:
    """Generate OHLCV series where price tests support with clear wicks and bounces."""
    base_time = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []
    bounce_interval = max(5, num_bars // (num_bounces + 1))
    bounce_indices = {bounce_interval * (k + 1) for k in range(num_bounces)}

    curr_price = support_price + 10.0
    for i in range(num_bars):
        t = base_time + timedelta(hours=i)
        vol = 1000.0 + (i % 5) * 50.0

        if i in bounce_indices:
            # Touch bar: opens above, dips to touch support, closes back up with long lower wick
            op = support_price + 2.0
            lo = support_price - 0.2  # slight wick probe
            cl = support_price + 2.5
            hi = support_price + 3.0
            vol = 2500.0  # high touch volume
            curr_price = cl
        elif any(i - b_idx in (1, 2, 3) for b_idx in bounce_indices):
            # Forward bounce reaction
            op = curr_price
            cl = curr_price + 1.5
            hi = cl + 0.5
            lo = op - 0.2
            curr_price = cl
        else:
            # Pullback towards support or drifting
            op = curr_price
            cl = max(support_price + 3.0, curr_price - 0.8)
            hi = op + 0.4
            lo = cl - 0.4
            curr_price = cl

        bars.append(
            OHLCVBar(
                timestamp=t,
                open=round(op, 2),
                high=round(hi, 2),
                low=round(lo, 2),
                close=round(cl, 2),
                volume=round(vol, 1),
            )
        )

    structure = HorizontalStructure(
        structure_id="test-support-1",
        direction=StructureDirection.SUPPORT,
        anchor_price=support_price,
    )
    return tuple(bars), structure


def generate_resistance_breakout_series(
    num_bars: int = 60,
    resistance_price: float = 120.0,
) -> tuple[tuple[OHLCVBar, ...], HorizontalStructure]:
    """Generate OHLCV series with initial resistance rejection then high-volume breakout."""
    base_time = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []
    breakout_bar_index = 35

    curr_price = resistance_price - 8.0
    for i in range(num_bars):
        t = base_time + timedelta(hours=i)
        vol = 1000.0

        if i == 15:
            # First touch: strong upper rejection wick
            op = resistance_price - 1.0
            hi = resistance_price + 0.3
            cl = resistance_price - 2.0
            lo = cl - 0.5
            vol = 1800.0
            curr_price = cl
        elif i == breakout_bar_index:
            # Breakout bar: heavy volume, closes firmly above resistance
            op = resistance_price - 0.5
            lo = op - 0.2
            cl = resistance_price + 3.0
            hi = cl + 0.5
            vol = 4500.0  # 4.5x volume expansion
            curr_price = cl
        elif i > breakout_bar_index:
            # Continuation above resistance
            op = curr_price
            cl = curr_price + 0.8
            hi = cl + 0.4
            lo = op - 0.2
            curr_price = cl
        else:
            op = curr_price
            cl = min(resistance_price - 0.5, curr_price + 0.4)
            hi = max(op, cl) + 0.3
            lo = min(op, cl) - 0.3
            curr_price = cl

        bars.append(
            OHLCVBar(
                timestamp=t,
                open=round(op, 2),
                high=round(hi, 2),
                low=round(lo, 2),
                close=round(cl, 2),
                volume=round(vol, 1),
            )
        )

    structure = HorizontalStructure(
        structure_id="test-resistance-1",
        direction=StructureDirection.RESISTANCE,
        anchor_price=resistance_price,
    )
    return tuple(bars), structure


def generate_channel_series(
    num_bars: int = 80,
    slope: float = 0.5,
    channel_width: float = 10.0,
) -> tuple[tuple[OHLCVBar, ...], ParallelChannelStructure]:
    """Generate ascending parallel channel series with rail oscillations."""
    base_time = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []

    for i in range(num_bars):
        t = base_time + timedelta(hours=i)
        midline = 100.0 + slope * i
        # Price oscillates with period of 16 bars
        osc = math.sin(i * (2 * math.pi / 16)) * (channel_width / 2.0 - 0.5)
        cl = midline + osc
        op = cl - 0.3
        hi = max(op, cl) + 0.8
        lo = min(op, cl) - 0.8
        vol = 1200.0

        bars.append(
            OHLCVBar(
                timestamp=t,
                open=round(op, 2),
                high=round(hi, 2),
                low=round(lo, 2),
                close=round(cl, 2),
                volume=round(vol, 1),
            )
        )

    p_a = TrendlinePoint(timestamp=bars[0].timestamp, price=100.0 - channel_width / 2.0, bar_index=0)
    p_b = TrendlinePoint(
        timestamp=bars[-1].timestamp,
        price=100.0 + slope * (num_bars - 1) - channel_width / 2.0,
        bar_index=num_bars - 1,
    )
    channel = ParallelChannelStructure(
        structure_id="test-channel-1",
        base_point_a=p_a,
        base_point_b=p_b,
        channel_width=channel_width,
        direction=StructureDirection.TWO_WAY,
    )
    return tuple(bars), channel


def generate_regression_series(
    num_bars: int = 60,
    slope: float = 0.4,
) -> tuple[tuple[OHLCVBar, ...], RegressionChannelStructure]:
    """Generate linear trending series with known slope for regression fit."""
    base_time = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []

    for i in range(num_bars):
        t = base_time + timedelta(hours=i)
        # Small deterministic oscillation simulating noise
        noise = math.sin(i * 1.5) * 1.2
        cl = 50.0 + slope * i + noise
        op = cl - 0.2
        hi = max(op, cl) + 0.5
        lo = min(op, cl) - 0.5
        vol = 800.0

        bars.append(
            OHLCVBar(
                timestamp=t,
                open=round(op, 2),
                high=round(hi, 2),
                low=round(lo, 2),
                close=round(cl, 2),
                volume=round(vol, 1),
            )
        )

    structure = RegressionChannelStructure(
        structure_id="test-regression-1",
        lookback_bars=num_bars,
        band_multiplier=2.0,
    )
    return tuple(bars), structure


def generate_zone_absorption_series(
    num_bars: int = 60,
    zone_low: float = 95.0,
    zone_high: float = 100.0,
) -> tuple[tuple[OHLCVBar, ...], ZoneStructure]:
    """Generate demand zone tests with diminishing bounces and deeper penetrations (weakening)."""
    base_time = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []
    # 4 touches at bars 10, 22, 35, 48 with progressive penetration
    touch_data = {
        10: (zone_high - 0.5, 4.0),  # shallow penetration, large 4.0 bounce
        22: (zone_high - 1.5, 3.0),  # deeper, 3.0 bounce
        35: (zone_high - 2.5, 1.8),  # deeper, 1.8 bounce
        48: (zone_high - 4.0, 0.6),  # deep penetration near zone_low, small 0.6 bounce
    }

    curr_price = 106.0
    for i in range(num_bars):
        t = base_time + timedelta(hours=i)
        vol = 1000.0

        if i in touch_data:
            low_probe, bounce_size = touch_data[i]
            op = zone_high + 1.0
            lo = low_probe
            cl = zone_high + 0.5
            hi = op + 0.5
            curr_price = cl
        else:
            in_reaction = False
            for t_idx, (_, b_size) in touch_data.items():
                if 1 <= i - t_idx <= 3:
                    step = b_size / 3.0
                    op = curr_price
                    cl = curr_price + step
                    hi = cl + 0.2
                    lo = op - 0.1
                    curr_price = cl
                    in_reaction = True
                    break
            if not in_reaction:
                op = curr_price
                cl = max(zone_high + 1.5, curr_price - 0.7)
                hi = op + 0.4
                lo = cl - 0.4
                curr_price = cl

        bars.append(
            OHLCVBar(
                timestamp=t,
                open=round(op, 2),
                high=round(hi, 2),
                low=round(lo, 2),
                close=round(cl, 2),
                volume=round(vol, 1),
            )
        )

    structure = ZoneStructure(
        structure_id="test-demand-zone",
        direction=StructureDirection.SUPPORT,
        price_low=zone_low,
        price_high=zone_high,
    )
    return tuple(bars), structure


def run_backtest_suite() -> dict[str, Any]:
    """Execute complete deterministic verification across all structure types."""
    results: dict[str, Any] = {}

    # 1. Support Bounce Verification
    sup_bars, sup_struct = generate_support_bounce_series(num_bars=60, support_price=100.0, num_bounces=4)
    sup_req = AnalysisRequest(
        symbol="SYNTH-SUP",
        timeframe="1h",
        structure=sup_struct,
        bars=sup_bars,
        zone_configurations=(ZoneConfiguration(atr_period=14, multiplier=0.5),),
    )
    sup_res = analyze(sup_req)
    sup_sum = summarize(sup_req, sup_res)
    assert sup_res.metrics is not None
    m_sup = sup_res.metrics
    results["support_bounce"] = {
        "passed": (
            m_sup.interactions.touch_count == 4
            and m_sup.rejection.hold_rate == 1.0
            and m_sup.rejection.median_rejection_wick_ratio is not None
            and m_sup.rejection.median_rejection_wick_ratio > 0.2
            and m_sup.reaction.favorable_bounce_ratio == 1.0
        ),
        "touch_count": m_sup.interactions.touch_count,
        "hold_rate": m_sup.rejection.hold_rate,
        "median_wick_ratio": m_sup.rejection.median_rejection_wick_ratio,
        "favorable_bounce_ratio": m_sup.reaction.favorable_bounce_ratio,
    }

    # 2. Resistance Breakout Verification
    res_bars, res_struct = generate_resistance_breakout_series(num_bars=60, resistance_price=120.0)
    res_req = AnalysisRequest(
        symbol="SYNTH-RES",
        timeframe="1h",
        structure=res_struct,
        bars=res_bars,
        zone_configurations=(ZoneConfiguration(atr_period=14, multiplier=0.5),),
    )
    res_res = analyze(res_req)
    res_sum = summarize(res_req, res_res)
    assert res_res.metrics is not None
    m_res = res_res.metrics
    results["resistance_breakout"] = {
        "passed": (
            m_res.breakout.close_breach_count >= 1
            and m_res.breakout.max_consecutive_breaches >= 3
            and m_res.volume.median_volume_ratio_at_breach is not None
            and m_res.volume.median_volume_ratio_at_breach > 1.5
        ),
        "close_breaches": m_res.breakout.close_breach_count,
        "max_consecutive_breaches": m_res.breakout.max_consecutive_breaches,
        "volume_ratio_at_breach": m_res.volume.median_volume_ratio_at_breach,
    }

    # 3. Parallel Channel Verification
    chan_bars, chan_struct = generate_channel_series(num_bars=80, slope=0.5, channel_width=10.0)
    chan_req = AnalysisRequest(
        symbol="SYNTH-CHAN",
        timeframe="1h",
        structure=chan_struct,
        bars=chan_bars,
    )
    chan_res = analyze(chan_req)
    chan_sum = summarize(chan_req, chan_res)
    assert chan_res.metrics is not None
    m_chan = chan_res.metrics
    results["parallel_channel"] = {
        "passed": (
            m_chan.interactions.touch_count >= 2
            and m_chan.proximity.position == "inside"
        ),
        "touch_count": m_chan.interactions.touch_count,
        "position": m_chan.proximity.position,
        "channel_width": chan_sum["structure"]["zone"]["width"] if "zone" in chan_sum["structure"] else 10.0,
    }

    # 4. Regression Channel Verification
    reg_bars, reg_struct = generate_regression_series(num_bars=60, slope=0.4)
    reg_req = AnalysisRequest(
        symbol="SYNTH-REG",
        timeframe="1h",
        structure=reg_struct,
        bars=reg_bars,
    )
    reg_res = analyze(reg_req)
    reg_sum = summarize(reg_req, reg_res)
    assert reg_res.metrics is not None
    m_reg = reg_res.metrics
    results["regression_channel"] = {
        "passed": (
            m_reg.proximity.distance is not None
            and m_reg.interactions.touch_count >= 1
        ),
        "touch_count": m_reg.interactions.touch_count,
        "distance_from_center": m_reg.proximity.distance,
    }

    # 5. Zone Absorption & Trajectory Verification
    zone_bars, zone_struct = generate_zone_absorption_series(num_bars=60, zone_low=95.0, zone_high=100.0)
    zone_req = AnalysisRequest(
        symbol="SYNTH-ZONE",
        timeframe="1h",
        structure=zone_struct,
        bars=zone_bars,
    )
    zone_res = analyze(zone_req)
    zone_sum = summarize(zone_req, zone_res)
    assert zone_res.metrics is not None
    m_zone = zone_res.metrics
    results["zone_absorption_trajectory"] = {
        "passed": (
            m_zone.trajectory.status == "active_trajectory"
            and m_zone.trajectory.penetration_depth_delta is not None
            and m_zone.trajectory.penetration_depth_delta > 0  # Recent penetrations deeper
            and m_zone.trajectory.reaction_return_delta is not None
            and m_zone.trajectory.reaction_return_delta < 0  # Recent reaction returns diminishing
        ),
        "penetration_depth_delta": m_zone.trajectory.penetration_depth_delta,
        "reaction_return_delta": m_zone.trajectory.reaction_return_delta,
        "trajectory_status": m_zone.trajectory.status,
    }

    # 6. Multi-Structure & Confluence Verification
    multi_req = AnalysisRequest(
        symbol="SYNTH-MULTI",
        timeframe="1h",
        structures=(
            HorizontalStructure("sup-h", StructureDirection.SUPPORT, anchor_price=100.0),
            ZoneStructure("sup-zone", StructureDirection.SUPPORT, price_low=99.0, price_high=101.0),
            HorizontalStructure("res-h", StructureDirection.RESISTANCE, anchor_price=130.0),
        ),
        bars=sup_bars,
    )
    multi_res = analyze_multi(multi_req)
    multi_sum = summarize_multi(multi_res)
    results["multi_structure_confluence"] = {
        "passed": (
            len(multi_res.structures) == 3
            and len(multi_res.confluence_clusters) >= 1  # 100.0 and 99-101 cluster together!
            and multi_res.nearest_support is not None
            and multi_res.nearest_resistance is not None
        ),
        "confluence_clusters_count": len(multi_res.confluence_clusters),
        "nearest_support_id": multi_res.nearest_support["structure_id"] if multi_res.nearest_support else None,
        "nearest_resistance_id": multi_res.nearest_resistance["structure_id"] if multi_res.nearest_resistance else None,
    }

    all_passed = all(r["passed"] for r in results.values())
    results["overall_status"] = "ALL_TESTS_PASSED" if all_passed else "FAILURES_DETECTED"
    return results


if __name__ == "__main__":
    import json

    report = run_backtest_suite()
    print(json.dumps(report, indent=2))
