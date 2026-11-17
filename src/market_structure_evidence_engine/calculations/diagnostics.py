"""Mathematical diagnostics for structural position, momentum, and execution auditing.

Computes:
- Configurable range percentiles across user-defined windows (e.g. 20, 60, 252 bars)
- Moving average values & percentage distances across configurable periods (e.g. 20, 50, 200)
- Momentum velocity across configurable lookback periods (e.g. 5, 20, 60)
- Intrabar candle morphology (close location, lower/upper wick ratios, body ratio)
- Volume activity ratio vs trailing baseline
- Purely parametric threshold exceedance checks (without qualitative/emotive labels)
- Objective execution context comparison against journal notes
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models import (
    DiagnosticConfig,
    EntryAuditResult,
    OHLCVBar,
    StructureDirection,
    StructuralDiagnostics,
)


def compute_structural_diagnostics(
    bars: Sequence[OHLCVBar],
    structure_level: float | None = None,
    structure_direction: StructureDirection | None = None,
    atr_value: float | None = None,
    entry_price: float | None = None,
    config: DiagnosticConfig | None = None,
) -> StructuralDiagnostics:
    """Compute parametric structural position percentiles, trend alignments, and candle metrics."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    cfg = config or DiagnosticConfig()
    last_bar = bars[-1]
    p_ref = entry_price if entry_price is not None else last_bar.close
    closes = [b.close for b in bars]
    n_bars = len(closes)

    # 1. Configurable Range Percentiles
    range_positions: dict[int, float | None] = {}
    for w in cfg.range_windows:
        if n_bars >= 2:
            sub = bars[-w:]
            low_w = min(b.low for b in sub)
            high_w = max(b.high for b in sub)
            span_w = high_w - low_w
            if span_w > 0:
                pos = ((p_ref - low_w) / span_w) * 100.0
            else:
                pos = 50.0
            range_positions[w] = pos
        else:
            range_positions[w] = None

    # Standard convenience accessors (60-day and 252-day)
    range_pos_60 = range_positions.get(60)
    range_pos_252 = range_positions.get(252) if n_bars >= 60 else None

    window_60 = bars[-60:] if n_bars >= 60 else bars
    high_60 = max(b.high for b in window_60)
    low_60 = min(b.low for b in window_60)
    dist_high_60 = ((p_ref - high_60) / high_60) * 100.0 if high_60 > 0 else 0.0
    dist_low_60 = ((p_ref - low_60) / low_60) * 100.0 if low_60 > 0 else 0.0

    # 2. Configurable Moving Averages
    sma_values: dict[int, float | None] = {}
    sma_distances: dict[int, float | None] = {}
    for period in cfg.sma_periods:
        if n_bars >= period and period > 0:
            val = sum(closes[-period:]) / float(period)
            sma_values[period] = val
            dist = ((p_ref - val) / val) * 100.0 if val > 0 else 0.0
            sma_distances[period] = dist
        else:
            sma_values[period] = None
            sma_distances[period] = None

    sma_20 = sma_values.get(20)
    sma_50 = sma_values.get(50)
    sma_200 = sma_values.get(200)
    dist_sma_20 = sma_distances.get(20)
    dist_sma_50 = sma_distances.get(50)
    dist_sma_200 = sma_distances.get(200)

    # Purely descriptive moving average alignment
    if sma_20 and sma_50 and sma_200:
        if p_ref > sma_20 > sma_50 > sma_200:
            trend_alignment = "bullish_stacked"
        elif p_ref < sma_20 < sma_50 < sma_200:
            trend_alignment = "bearish_stacked"
        elif p_ref > sma_200 and p_ref < sma_20:
            trend_alignment = "pullback_above_200_sma"
        elif p_ref < sma_200 and p_ref > sma_20:
            trend_alignment = "rally_below_200_sma"
        else:
            trend_alignment = "mixed_alignment"
    elif sma_20 and sma_50:
        if p_ref > sma_20 > sma_50:
            trend_alignment = "short_term_bullish"
        elif p_ref < sma_20 < sma_50:
            trend_alignment = "short_term_bearish"
        else:
            trend_alignment = "short_term_mixed"
    else:
        trend_alignment = "insufficient_history"

    # 3. Configurable Momentum
    momentum_percent: dict[int, float | None] = {}
    for m in cfg.momentum_windows:
        if n_bars >= m + 1 and m > 0:
            prior_close = closes[-m - 1]
            mom = ((p_ref / prior_close) - 1.0) * 100.0 if prior_close > 0 else 0.0
            momentum_percent[m] = mom
        else:
            momentum_percent[m] = None

    mom_5 = momentum_percent.get(5)
    mom_20 = momentum_percent.get(20)

    # 4. Intrabar Candle Anatomy
    day_range = last_bar.high - last_bar.low
    if day_range > 0:
        close_loc = (last_bar.close - last_bar.low) / day_range
        lower_wick = (min(last_bar.open, last_bar.close) - last_bar.low) / day_range
        upper_wick = (last_bar.high - max(last_bar.open, last_bar.close)) / day_range
        body_ratio = abs(last_bar.close - last_bar.open) / day_range
    else:
        close_loc = 0.5
        lower_wick = 0.0
        upper_wick = 0.0
        body_ratio = 0.0

    if structure_direction == StructureDirection.RESISTANCE:
        rejection_wick = upper_wick
    else:
        rejection_wick = lower_wick

    # 5. Volume Context vs Configurable Baseline Period
    vol_period = cfg.volume_baseline_period
    vol_prior = [b.volume for b in bars[-vol_period - 1 : -1]]
    vol_avg = sum(vol_prior) / len(vol_prior) if vol_prior else None
    vol_ratio = (last_bar.volume / vol_avg) if (vol_avg and vol_avg > 0) else None

    # 6. Configurable Factual Threshold Checks (Parametric)
    primary_range = range_pos_60 if range_pos_60 is not None else (next(iter(range_positions.values())) if range_positions else None)
    dist_atr = (abs(p_ref - structure_level) / atr_value) if (structure_level is not None and atr_value is not None and atr_value > 0) else None

    threshold_checks: dict[str, bool] = {
        "range_above_upper_threshold": bool(primary_range is not None and primary_range >= cfg.upper_range_threshold),
        "range_below_lower_threshold": bool(primary_range is not None and primary_range <= cfg.lower_range_threshold),
        "momentum_negative_20d": bool(mom_20 is not None and mom_20 < cfg.momentum_negative_threshold),
        "rejection_wick_exceeds_threshold": bool(rejection_wick is not None and rejection_wick >= cfg.wick_defense_threshold),
        "volume_exceeds_baseline_threshold": bool(vol_ratio is not None and vol_ratio >= cfg.volume_expansion_threshold),
        "within_structure_proximity": bool(dist_atr is not None and dist_atr <= cfg.structure_proximity_atr_threshold),
    }

    return StructuralDiagnostics(
        range_positions=range_positions,
        range_position_60d_percent=range_pos_60,
        range_position_252d_percent=range_pos_252,
        distance_from_60d_high_percent=dist_high_60,
        distance_from_60d_low_percent=dist_low_60,
        sma_values=sma_values,
        sma_distances_percent=sma_distances,
        sma_20=sma_20,
        sma_50=sma_50,
        sma_200=sma_200,
        distance_sma_20_percent=dist_sma_20,
        distance_sma_50_percent=dist_sma_50,
        distance_sma_200_percent=dist_sma_200,
        trend_alignment=trend_alignment,
        momentum_percent=momentum_percent,
        momentum_5d_percent=mom_5,
        momentum_20d_percent=mom_20,
        intrabar_close_location=close_loc,
        lower_wick_ratio=lower_wick,
        upper_wick_ratio=upper_wick,
        body_ratio=body_ratio,
        rejection_wick_ratio=rejection_wick,
        volume_ratio_vs_baseline=vol_ratio,
        threshold_exceedances=threshold_checks,
    )


def audit_trade_entry(
    symbol: str,
    entry_price: float,
    entry_date: str,
    bars: Sequence[OHLCVBar],
    structure_level: float | None = None,
    structure_direction: StructureDirection = StructureDirection.SUPPORT,
    stated_reason: str | None = None,
    atr_period: int = 14,
    config: DiagnosticConfig | None = None,
) -> EntryAuditResult:
    """Execute a fully parameterized, objective diagnostic audit on a trade entry."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    from .atr import wilder_atr

    atr_series = wilder_atr(bars, atr_period)
    latest_atr = atr_series[-1]

    diag = compute_structural_diagnostics(
        bars=bars,
        structure_level=structure_level,
        structure_direction=structure_direction,
        atr_value=latest_atr,
        entry_price=entry_price,
        config=config,
    )

    last_bar = bars[-1]
    day_range = last_bar.high - last_bar.low
    eff_pct = ((entry_price - last_bar.low) / day_range) * 100.0 if day_range > 0 else 50.0

    premise_checks: dict[str, Any] = {}
    observations: list[str] = []

    # 1. Range context observation
    if diag.range_position_60d_percent is not None:
        observations.append(
            f"Range position: Entry price {entry_price:.2f} was at {diag.range_position_60d_percent:.1f}% of the 60-bar range."
        )
    if diag.range_position_252d_percent is not None:
        observations.append(
            f"52-week position: Entry was at {diag.range_position_252d_percent:.1f}% of the 252-bar range."
        )

    # 2. Momentum context observation
    if diag.momentum_20d_percent is not None and diag.momentum_5d_percent is not None:
        observations.append(
            f"Momentum: 20-bar return was {diag.momentum_20d_percent:+.1f}%; 5-bar return was {diag.momentum_5d_percent:+.1f}%."
        )

    # 3. Execution fill efficiency
    observations.append(
        f"Execution fill: Price was at {eff_pct:.1f}% of entry day range (Low: {last_bar.low:.2f}, High: {last_bar.high:.2f})."
    )

    # 4. Candle anatomy observation
    observations.append(
        f"Candle anatomy: Close location was {diag.intrabar_close_location * 100.0:.1f}%; lower wick ratio {diag.lower_wick_ratio:.2f}; upper wick ratio {diag.upper_wick_ratio:.2f}."
    )

    # 5. Volume context observation
    if diag.volume_ratio_vs_baseline is not None:
        observations.append(
            f"Volume activity: Entry bar volume was {diag.volume_ratio_vs_baseline:.2f}x trailing baseline."
        )

    # 6. Structure proximity observation
    if structure_level is not None:
        dist_level = entry_price - structure_level
        dist_atr_str = f" ({dist_level / latest_atr:+.2f} ATR)" if latest_atr else ""
        observations.append(
            f"Structure proximity: Distance to level {structure_level:.2f} was {dist_level:+.2f}{dist_atr_str}."
        )

    # 7. Trend posture observation
    sma20_str = f"{diag.distance_sma_20_percent:+.1f}%" if diag.distance_sma_20_percent is not None else "N/A"
    observations.append(
        f"Trend posture: Moving average alignment was '{diag.trend_alignment}' (vs 20 SMA: {sma20_str})."
    )

    # Stated reason factual comparison (pure data contrast)
    if stated_reason:
        reason_lower = stated_reason.lower()
        if any(w in reason_lower for w in ("low", "bottom", "undervalued", "undervaluation")):
            premise_checks["range_claim"] = {
                "stated_concept": "low",
                "factual_252d_percentile": diag.range_position_252d_percent,
                "factual_60d_percentile": diag.range_position_60d_percent,
            }
        if "support" in reason_lower:
            premise_checks["support_claim"] = {
                "stated_concept": "support",
                "rejection_wick_ratio": diag.rejection_wick_ratio,
                "intrabar_close_location": diag.intrabar_close_location,
                "distance_to_level": (entry_price - structure_level) if structure_level is not None else None,
            }
        if "exit" in reason_lower or "plan" in reason_lower:
            premise_checks["plan_claim"] = {
                "stated_concept": "exit_plan",
                "stated_note": stated_reason,
            }

    return EntryAuditResult(
        schema_version="entry-audit-v1",
        symbol=symbol,
        entry_date=entry_date,
        entry_price=entry_price,
        reference_close=last_bar.close,
        entry_day_range={"open": last_bar.open, "high": last_bar.high, "low": last_bar.low, "close": last_bar.close, "volume": last_bar.volume},
        entry_efficiency_percentile=eff_pct,
        diagnostics=diag,
        stated_reason=stated_reason,
        premise_verification=premise_checks,
        factual_observations=tuple(observations),
    )
