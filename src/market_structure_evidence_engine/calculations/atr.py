"""Wilder ATR series used by the no-look-ahead zone calibration."""

from __future__ import annotations

from collections.abc import Sequence

from ..models import OHLCVBar


def wilder_atr(bars: Sequence[OHLCVBar], period: int) -> list[float | None]:
    """Return ATR aligned to bars, seeded by the first `period` true ranges.

    The first bar's true range is its high-low range because no previous close
    exists. ATR values before the seed index are `None`.
    """
    if period < 1:
        raise ValueError("period must be at least 1")

    true_ranges: list[float] = []
    previous_close: float | None = None
    for bar in bars:
        if previous_close is None:
            true_range = bar.high - bar.low
        else:
            true_range = max(
                bar.high - bar.low,
                abs(bar.high - previous_close),
                abs(bar.low - previous_close),
            )
        true_ranges.append(true_range)
        previous_close = bar.close

    atr: list[float | None] = [None] * len(bars)
    if len(true_ranges) < period:
        return atr

    seed_index = period - 1
    current_atr = sum(true_ranges[:period]) / period
    atr[seed_index] = current_atr
    for index in range(period, len(true_ranges)):
        current_atr = ((period - 1) * current_atr + true_ranges[index]) / period
        atr[index] = current_atr
    return atr
