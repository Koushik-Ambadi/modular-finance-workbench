"""Raw OHLC candle anatomy; labels are intentionally handled elsewhere."""

from __future__ import annotations

from ..models import CandleMorphology, OHLCVBar


def candle_morphology(bar: OHLCVBar) -> CandleMorphology:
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
