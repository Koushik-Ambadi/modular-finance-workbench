"""Raw OHLC candle anatomy, gap, range/ATR expansion, compression, and streak primitives."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models import CandleMorphology, OHLCVBar
from .atr import wilder_atr


def candle_morphology(bar: OHLCVBar) -> CandleMorphology:
    """Compute intrabar body, wick, and close-location ratios for a single bar."""
    body = abs(bar.close - bar.open)
    upper_wick = bar.high - max(bar.open, bar.close)
    lower_wick = min(bar.open, bar.close) - bar.low
    candle_range = bar.high - bar.low

    if candle_range == 0:
        return CandleMorphology(
            body=body,
            upper_wick=upper_wick,
            lower_wick=lower_wick,
            range=candle_range,
            body_ratio=None,
            upper_wick_ratio=None,
            lower_wick_ratio=None,
            close_location=None,
            undefined_reason="zero_range",
        )

    return CandleMorphology(
        body=body,
        upper_wick=upper_wick,
        lower_wick=lower_wick,
        range=candle_range,
        body_ratio=body / candle_range,
        upper_wick_ratio=upper_wick / candle_range,
        lower_wick_ratio=lower_wick / candle_range,
        close_location=(bar.close - bar.low) / candle_range,
    )


def compute_candle_anatomy(
    bars: Sequence[OHLCVBar],
    atr_period: int = 14,
) -> dict[str, Any]:
    """Compute latest candle morphology, gap_pct, gap_filled, range_atr_ratio, and wick_asymmetry."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if atr_period < 1:
        raise ValueError("atr_period must be at least 1")

    latest = bars[-1]
    morph = candle_morphology(latest)

    wick_asymmetry: float | None = None
    if morph.range > 0:
        wick_asymmetry = (morph.lower_wick - morph.upper_wick) / morph.range

    gap_pct: float | None = None
    gap_filled: bool | None = None
    true_range = latest.high - latest.low

    if len(bars) >= 2:
        prev = bars[-2]
        true_range = max(
            latest.high - latest.low,
            abs(latest.high - prev.close),
            abs(latest.low - prev.close),
        )
        if prev.close > 0:
            gap_pct = ((latest.open - prev.close) / prev.close) * 100.0
        if latest.open > prev.close:
            gap_filled = latest.low <= prev.close
        elif latest.open < prev.close:
            gap_filled = latest.high >= prev.close
        else:
            gap_filled = None

    range_atr_ratio: float | None = None
    if len(bars) >= atr_period + 1:
        atr_series = wilder_atr(bars, atr_period)
        prior_atr = atr_series[-2]
        if prior_atr is not None and prior_atr > 0:
            range_atr_ratio = true_range / prior_atr

    return {
        "body": morph.body,
        "upper_wick": morph.upper_wick,
        "lower_wick": morph.lower_wick,
        "range": morph.range,
        "body_ratio": morph.body_ratio,
        "upper_wick_ratio": morph.upper_wick_ratio,
        "lower_wick_ratio": morph.lower_wick_ratio,
        "close_location": morph.close_location,
        "wick_asymmetry": wick_asymmetry,
        "gap_pct": gap_pct,
        "gap_filled": gap_filled,
        "true_range": true_range,
        "range_atr_ratio": range_atr_ratio,
        "undefined_reason": morph.undefined_reason,
    }


def compute_inside_bars(
    bars: Sequence[OHLCVBar],
    lookback: int = 20,
) -> dict[str, Any]:
    """Compute whether the latest bar is an inside bar and count inside bars in trailing lookback."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if lookback < 1:
        raise ValueError("lookback must be at least 1")

    if len(bars) < 2:
        return {
            "inside_bar_latest": None,
            "inside_bar_count": None,
            "lookback_evaluated": 0,
        }

    start_idx = max(1, len(bars) - lookback)
    inside_flags = [
        (bars[i].high <= bars[i - 1].high) and (bars[i].low >= bars[i - 1].low)
        for i in range(start_idx, len(bars))
    ]
    return {
        "inside_bar_latest": inside_flags[-1],
        "inside_bar_count": sum(1 for flag in inside_flags if flag),
        "lookback_evaluated": len(inside_flags),
    }


def compute_narrow_range(
    bars: Sequence[OHLCVBar],
    nr_windows: Sequence[int] = (4, 7),
) -> dict[str, Any]:
    """Compute Narrow Range flags (e.g. NR4, NR7) for configured bar windows."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    ranges = [b.high - b.low for b in bars]
    flags: dict[str, bool | None] = {}
    for w in nr_windows:
        if w < 1:
            raise ValueError("nr_windows entries must be at least 1")
        key = f"nr{w}"
        if len(ranges) < w:
            flags[key] = None
            continue
        sub = ranges[-w:]
        if all(r == 0.0 for r in sub):
            flags[key] = None
        else:
            flags[key] = sub[-1] == min(sub)

    result: dict[str, Any] = {"flags": flags}
    for key, val in flags.items():
        result[key] = val
    return result


def compute_price_streaks(bars: Sequence[OHLCVBar]) -> dict[str, int]:
    """Compute consecutive bar streaks ending at the latest bar."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    def _count_streak(pred_fn: Any) -> int:
        streak = 0
        for i in range(len(bars) - 1, 0, -1):
            if pred_fn(bars[i], bars[i - 1]):
                streak += 1
            else:
                break
        return streak

    return {
        "hh_hl_streak": _count_streak(
            lambda cur, prev: cur.high > prev.high and cur.low > prev.low
        ),
        "lh_ll_streak": _count_streak(
            lambda cur, prev: cur.high < prev.high and cur.low < prev.low
        ),
        "up_close_streak": _count_streak(lambda cur, prev: cur.close > prev.close),
        "down_close_streak": _count_streak(lambda cur, prev: cur.close < prev.close),
    }


def compute_candle_metrics(
    bars: Sequence[OHLCVBar],
    nr_windows: Sequence[int] = (4, 7),
    inside_lookback: int = 20,
    atr_period: int = 14,
) -> dict[str, Any]:
    """Compute combined Cat 3 candle anatomy, compression, and streak metrics."""
    anatomy = compute_candle_anatomy(bars, atr_period=atr_period)
    inside = compute_inside_bars(bars, lookback=inside_lookback)
    nr = compute_narrow_range(bars, nr_windows=nr_windows)
    streaks = compute_price_streaks(bars)
    return {
        **anatomy,
        **inside,
        "nr_flags": nr["flags"],
        **{k: v for k, v in nr["flags"].items()},
        **streaks,
    }
