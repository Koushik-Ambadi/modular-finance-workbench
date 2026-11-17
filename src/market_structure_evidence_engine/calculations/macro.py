"""Calculation primitives for multi-year secular cycles, calendar-year extrema, and swing hierarchies."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from ..models import OHLCVBar


def analyze_macro_cycle_and_swings(
    symbol_or_index: str,
    bars: Sequence[OHLCVBar],
    period_years: int = 5,
    scale_factor: float = 1.0,
) -> dict[str, Any]:
    """Analyze multi-year secular market cycles, calendar-year extrema, and swing structure sequences.

    Parameters:
    - symbol_or_index: Instrument or sector benchmark identifier (e.g. '^CNXREALTY' or 'NIFTY').
    - bars: Chronological sequence of OHLCV bars spanning multiple years.
    - period_years: Lookback span in calendar years (default: 5).
    - scale_factor: Multiplier to scale index values to ETF or fund share values (default: 1.0).

    Returns:
    Structured multi-year macro analysis with calendar year performance, peak/trough swing points, and drawdown stats.
    """
    if not bars:
        raise ValueError("bars sequence must not be empty")

    latest_bar = bars[-1]
    latest_close = float(latest_bar.close)
    latest_date = latest_bar.timestamp.date().isoformat()
    earliest_date = bars[0].timestamp.date().isoformat()

    # Filter bars to requested period_years if series is longer
    cutoff_year = latest_bar.timestamp.year - period_years + 1
    cycle_bars = [b for b in bars if b.timestamp.year >= cutoff_year]
    if not cycle_bars:
        cycle_bars = list(bars)

    # 1. Calendar-Year Extrema Aggregation
    bars_by_year: dict[int, list[OHLCVBar]] = defaultdict(list)
    for b in cycle_bars:
        bars_by_year[b.timestamp.year].append(b)

    yearly_extrema: list[dict[str, Any]] = []
    years_sorted = sorted(bars_by_year.keys())

    for year in years_sorted:
        yr_bars = bars_by_year[year]
        high_b = max(yr_bars, key=lambda b: float(b.high))
        low_b = min(yr_bars, key=lambda b: float(b.low))
        open_val = float(yr_bars[0].open)
        close_val = float(yr_bars[-1].close)
        high_val = float(high_b.high)
        low_val = float(low_b.low)
        yr_return = round(((close_val - open_val) / open_val) * 100.0, 2) if open_val > 0 else 0.0

        entry = {
            "year": year,
            "open": open_val,
            "high": high_val,
            "high_date": high_b.timestamp.date().isoformat(),
            "low": low_val,
            "low_date": low_b.timestamp.date().isoformat(),
            "close": close_val,
            "annual_return_percent": yr_return,
            "trading_days": len(yr_bars),
        }
        if scale_factor != 1.0:
            entry["scaled"] = {
                "high": round(high_val * scale_factor, 2),
                "low": round(low_val * scale_factor, 2),
                "close": round(close_val * scale_factor, 2),
            }
        yearly_extrema.append(entry)

    # 2. Peak & Trough Swing Points across years
    peaks: list[dict[str, Any]] = []
    troughs: list[dict[str, Any]] = []
    swings: list[dict[str, Any]] = []

    for i, yr_data in enumerate(yearly_extrema):
        h = yr_data["high"]
        l = yr_data["low"]
        yr = yr_data["year"]

        # Peak classification vs previous year
        if i == 0:
            peak_label = "Initial_High"
            trough_label = "Initial_Low"
        else:
            prev_h = yearly_extrema[i - 1]["high"]
            prev_l = yearly_extrema[i - 1]["low"]
            peak_label = "HH" if h > prev_h else "LH"
            trough_label = "HL" if l > prev_l else "LL"

        peak_entry = {
            "year": yr,
            "date": yr_data["high_date"],
            "value": h,
            "scaled_value": round(h * scale_factor, 2) if scale_factor != 1.0 else h,
            "type": peak_label,
        }
        trough_entry = {
            "year": yr,
            "date": yr_data["low_date"],
            "value": l,
            "scaled_value": round(l * scale_factor, 2) if scale_factor != 1.0 else l,
            "type": trough_label,
        }

        peaks.append(peak_entry)
        troughs.append(trough_entry)
        swings.append(peak_entry)
        swings.append(trough_entry)

    # 3. Secular Peak & Trough across the entire period
    secular_peak_b = max(cycle_bars, key=lambda b: float(b.high))
    secular_trough_b = min(cycle_bars, key=lambda b: float(b.low))
    secular_peak_val = float(secular_peak_b.high)
    secular_trough_val = float(secular_trough_b.low)

    dist_from_secular_peak = (
        round(((latest_close - secular_peak_val) / secular_peak_val) * 100.0, 2)
        if secular_peak_val > 0
        else 0.0
    )
    dist_from_secular_trough = (
        round(((latest_close - secular_trough_val) / secular_trough_val) * 100.0, 2)
        if secular_trough_val > 0
        else 0.0
    )

    # 4. Maximum Drawdown Calculation in cycle
    peak_so_far = float(cycle_bars[0].high)
    max_dd = 0.0
    max_dd_peak_val = peak_so_far
    max_dd_trough_val = peak_so_far
    max_dd_peak_date = cycle_bars[0].timestamp.date().isoformat()
    max_dd_trough_date = cycle_bars[0].timestamp.date().isoformat()

    current_peak_val = peak_so_far
    current_peak_date = cycle_bars[0].timestamp.date().isoformat()

    for b in cycle_bars:
        h = float(b.high)
        l = float(b.low)
        dt = b.timestamp.date().isoformat()
        if h > current_peak_val:
            current_peak_val = h
            current_peak_date = dt
        dd = (l - current_peak_val) / current_peak_val if current_peak_val > 0 else 0.0
        if dd < max_dd:
            max_dd = dd
            max_dd_peak_val = current_peak_val
            max_dd_peak_date = current_peak_date
            max_dd_trough_val = l
            max_dd_trough_date = dt

    # 5. Secular Cycle Regime Interpretation
    if len(peaks) >= 2:
        recent_peak_type = peaks[-1]["type"]
        recent_trough_type = troughs[-1]["type"]
        if recent_peak_type == "HH" and recent_trough_type == "HL":
            regime = "secular_expansion_higher_highs"
        elif recent_peak_type == "LH" and recent_trough_type == "LL":
            regime = "cyclical_contraction_lower_lows"
        elif recent_peak_type == "LH" and recent_trough_type == "HL":
            regime = "compression_triangular_consolidation"
        else:
            regime = "broadening_volatility_expansion"
    else:
        regime = "insufficient_cycles"

    return {
        "symbol_or_index": symbol_or_index,
        "period_years": period_years,
        "earliest_date": earliest_date,
        "latest_date": latest_date,
        "latest_close": latest_close,
        "scaled_latest_close": round(latest_close * scale_factor, 2) if scale_factor != 1.0 else latest_close,
        "scale_factor": scale_factor,
        "regime": regime,
        "secular_extrema": {
            "secular_peak": secular_peak_val,
            "secular_peak_date": secular_peak_b.timestamp.date().isoformat(),
            "distance_from_secular_peak_percent": dist_from_secular_peak,
            "secular_trough": secular_trough_val,
            "secular_trough_date": secular_trough_b.timestamp.date().isoformat(),
            "distance_from_secular_trough_percent": dist_from_secular_trough,
        },
        "max_drawdown_cycle": {
            "max_drawdown_percent": round(max_dd * 100.0, 2),
            "peak_value": max_dd_peak_val,
            "peak_date": max_dd_peak_date,
            "trough_value": max_dd_trough_val,
            "trough_date": max_dd_trough_date,
        },
        "yearly_performance": yearly_extrema,
        "swing_peaks": peaks,
        "swing_troughs": troughs,
    }
