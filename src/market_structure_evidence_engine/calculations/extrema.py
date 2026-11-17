"""Calculation primitives for price range extrema, 52-week/ATH levels, and trend postures."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .atr import wilder_atr
from ..models import OHLCVBar


def compute_range_extrema_and_diagnostics(
    bars: Sequence[OHLCVBar],
    lookback_bars: int | None = None,
) -> dict[str, Any]:
    """Compute 52-week, all-time extrema, moving averages, Wilder ATR, and volume ratios.

    Parameters:
    - bars: Chronological sequence of OHLCV bars.
    - lookback_bars: Optional limit for the evaluation window. If None, uses all bars.

    Returns:
    Dictionary containing objective extrema points, historical dates, and momentum metrics.
    """
    if not bars:
        raise ValueError("bars sequence must not be empty")

    eval_bars = bars[-lookback_bars:] if lookback_bars is not None else bars
    latest = eval_bars[-1]
    close = float(latest.close)
    latest_date = latest.timestamp.date().isoformat()

    # 1. All-time Extrema across all provided bars
    ath_bar = max(eval_bars, key=lambda b: float(b.high))
    atl_bar = min(eval_bars, key=lambda b: float(b.low))
    ath_val = float(ath_bar.high)
    atl_val = float(atl_bar.low)
    ath_date = ath_bar.timestamp.date().isoformat()
    atl_date = atl_bar.timestamp.date().isoformat()

    ath_dist_pts = round(close - ath_val, 4)
    ath_dist_pct = round(((close - ath_val) / ath_val) * 100.0, 2) if ath_val > 0 else 0.0
    atl_dist_pts = round(close - atl_val, 4)
    atl_dist_pct = round(((close - atl_val) / atl_val) * 100.0, 2) if atl_val > 0 else 0.0

    # 2. 52-Week Extrema (trailing 252 trading bars or full series if < 252)
    w52_bars = eval_bars[-252:] if len(eval_bars) >= 252 else eval_bars
    h52_bar = max(w52_bars, key=lambda b: float(b.high))
    l52_bar = min(w52_bars, key=lambda b: float(b.low))
    h52_val = float(h52_bar.high)
    l52_val = float(l52_bar.low)
    h52_date = h52_bar.timestamp.date().isoformat()
    l52_date = l52_bar.timestamp.date().isoformat()

    h52_dist_pts = round(close - h52_val, 4)
    h52_dist_pct = round(((close - h52_val) / h52_val) * 100.0, 2) if h52_val > 0 else 0.0
    l52_dist_pts = round(close - l52_val, 4)
    l52_dist_pct = round(((close - l52_val) / l52_val) * 100.0, 2) if l52_val > 0 else 0.0

    # 3. Simple Moving Averages (20, 50, 200)
    closes = [float(b.close) for b in eval_bars]
    sma_20 = round(sum(closes[-20:]) / 20.0, 4) if len(closes) >= 20 else None
    sma_50 = round(sum(closes[-50:]) / 50.0, 4) if len(closes) >= 50 else None
    sma_200 = round(sum(closes[-200:]) / 200.0, 4) if len(closes) >= 200 else None

    dist_sma_20_pct = (
        round(((close - sma_20) / sma_20) * 100.0, 2) if sma_20 is not None and sma_20 > 0 else None
    )
    dist_sma_50_pct = (
        round(((close - sma_50) / sma_50) * 100.0, 2) if sma_50 is not None and sma_50 > 0 else None
    )
    dist_sma_200_pct = (
        round(((close - sma_200) / sma_200) * 100.0, 2) if sma_200 is not None and sma_200 > 0 else None
    )

    # Moving Average Alignment Posture
    if sma_20 is not None and sma_50 is not None and sma_200 is not None:
        if close > sma_20 > sma_50 > sma_200:
            alignment = "bullish_stacked"
        elif close < sma_20 < sma_50 < sma_200:
            alignment = "bearish_stacked"
        elif close > sma_50 and sma_20 > sma_50:
            alignment = "bullish_structure"
        elif close < sma_50 and sma_20 < sma_50:
            alignment = "bearish_structure"
        else:
            alignment = "neutral_mixed"
    elif sma_20 is not None and sma_50 is not None:
        if close > sma_20 > sma_50:
            alignment = "bullish_stacked"
        elif close < sma_20 < sma_50:
            alignment = "bearish_stacked"
        else:
            alignment = "neutral_mixed"
    else:
        alignment = "insufficient_history"

    # 4. Wilder ATR (14-period)
    atr_series = wilder_atr(eval_bars, period=14)
    valid_atrs = [v for v in atr_series if v is not None]
    atr_14 = round(valid_atrs[-1], 4) if valid_atrs else None
    atr_pct = round((atr_14 / close) * 100.0, 2) if atr_14 is not None and close > 0 else None

    # 5. Volume Expansion Ratio vs 20-bar baseline
    volumes = [float(b.volume) for b in eval_bars]
    latest_vol = float(latest.volume)
    if len(volumes) >= 20:
        vol_baseline = sum(volumes[-20:]) / 20.0
        vol_ratio = round(latest_vol / vol_baseline, 2) if vol_baseline > 0 else 1.0
    else:
        vol_baseline = sum(volumes) / len(volumes) if volumes else 0.0
        vol_ratio = round(latest_vol / vol_baseline, 2) if vol_baseline > 0 else 1.0

    return {
        "latest_close": close,
        "latest_date": latest_date,
        "total_bars_evaluated": len(eval_bars),
        "extrema_52w": {
            "high_52w": h52_val,
            "high_52w_date": h52_date,
            "distance_to_52w_high_points": h52_dist_pts,
            "distance_to_52w_high_percent": h52_dist_pct,
            "low_52w": l52_val,
            "low_52w_date": l52_date,
            "distance_to_52w_low_points": l52_dist_pts,
            "distance_to_52w_low_percent": l52_dist_pct,
        },
        "all_time_extrema": {
            "all_time_high": ath_val,
            "all_time_high_date": ath_date,
            "distance_to_ath_points": ath_dist_pts,
            "distance_to_ath_percent": ath_dist_pct,
            "all_time_low": atl_val,
            "all_time_low_date": atl_date,
            "distance_to_atl_points": atl_dist_pts,
            "distance_to_atl_percent": atl_dist_pct,
        },
        "moving_averages": {
            "sma_20": sma_20,
            "distance_to_sma_20_percent": dist_sma_20_pct,
            "sma_50": sma_50,
            "distance_to_sma_50_percent": dist_sma_50_pct,
            "sma_200": sma_200,
            "distance_to_sma_200_percent": dist_sma_200_pct,
            "alignment": alignment,
        },
        "volatility": {
            "wilder_atr_14": atr_14,
            "atr_percent_of_close": atr_pct,
        },
        "volume": {
            "latest_volume": latest_vol,
            "volume_20_baseline": round(vol_baseline, 2),
            "volume_expansion_ratio": vol_ratio,
        },
    }
