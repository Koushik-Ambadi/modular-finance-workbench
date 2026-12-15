"""Calculation primitives for price range extrema, 52-week/ATH levels, and trend postures."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models import OHLCVBar
from .indicators import compute_atr_regime, compute_extrema_windows, compute_sma
from .liquidity import compute_volume_ratio


def compute_range_extrema_and_diagnostics(
    bars: Sequence[OHLCVBar],
    lookback_bars: int | None = None,
) -> dict[str, Any]:
    """Compute 52-week, all-time extrema, moving averages, Wilder ATR, and volume ratios.

    Uses shared indicator and liquidity primitives:
    - Extrema across trailing 252-bar window and full supplied history
    - Simple moving averages (20, 50, 200)
    - Wilder ATR (14)
    - Volume ratio strictly excluding latest bar ([-21:-1]), returning None when baseline is zero
    """
    if not bars:
        raise ValueError("bars sequence must not be empty")

    eval_bars = bars[-lookback_bars:] if lookback_bars is not None else bars
    latest = eval_bars[-1]
    close = float(latest.close)
    latest_date = latest.timestamp.date().isoformat()

    extrema = compute_extrema_windows(eval_bars, windows=(252,), include_all_time=True)
    w52 = extrema["windows"]["252"]
    ath = extrema["all_time"]

    sma_res = compute_sma(eval_bars, periods=(20, 50, 200))
    p20 = sma_res["periods"]["20"]
    p50 = sma_res["periods"]["50"]
    p200 = sma_res["periods"]["200"]

    sma_20 = round(p20["value"], 4) if p20["value"] is not None else None
    sma_50 = round(p50["value"], 4) if p50["value"] is not None else None
    sma_200 = round(p200["value"], 4) if p200["value"] is not None else None

    dist_sma_20_pct = round(p20["distance_pct"], 2) if p20["distance_pct"] is not None else None
    dist_sma_50_pct = round(p50["distance_pct"], 2) if p50["distance_pct"] is not None else None
    dist_sma_200_pct = round(p200["distance_pct"], 2) if p200["distance_pct"] is not None else None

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

    atr_info = compute_atr_regime(eval_bars, period=14, regime_window=252)
    atr_14 = round(atr_info["atr"], 4) if atr_info["atr"] is not None else None
    atr_pct = round(atr_info["atr_percent"], 2) if atr_info["atr_percent"] is not None else None

    vol_info = compute_volume_ratio(eval_bars, baseline_period=20)
    vol_baseline = vol_info["baseline_mean_volume"]
    vol_ratio = round(vol_info["volume_ratio"], 2) if vol_info["volume_ratio"] is not None else None

    limitations: list[str] = []
    if vol_ratio is None:
        limitations.append("Volume ratio is null due to zero baseline volume or insufficient prior bars.")

    return {
        "latest_close": close,
        "latest_date": latest_date,
        "total_bars_evaluated": len(eval_bars),
        "extrema_52w": {
            "high_52w": w52["high"],
            "high_52w_date": w52["high_date"],
            "distance_to_52w_high_points": round(w52["distance_to_high_points"], 4),
            "distance_to_52w_high_percent": round(w52["distance_to_high_pct"], 2)
            if w52["distance_to_high_pct"] is not None
            else None,
            "low_52w": w52["low"],
            "low_52w_date": w52["low_date"],
            "distance_to_52w_low_points": round(w52["distance_to_low_points"], 4),
            "distance_to_52w_low_percent": round(w52["distance_to_low_pct"], 2)
            if w52["distance_to_low_pct"] is not None
            else None,
        },
        "all_time_extrema": {
            "all_time_high": ath["high"],
            "all_time_high_date": ath["high_date"],
            "distance_to_ath_points": round(ath["distance_to_high_points"], 4),
            "distance_to_ath_percent": round(ath["distance_to_high_pct"], 2)
            if ath["distance_to_high_pct"] is not None
            else None,
            "all_time_low": ath["low"],
            "all_time_low_date": ath["low_date"],
            "distance_to_atl_points": round(ath["distance_to_low_points"], 4),
            "distance_to_atl_percent": round(ath["distance_to_low_pct"], 2)
            if ath["distance_to_low_pct"] is not None
            else None,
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
            "latest_volume": vol_info["latest_volume"],
            "volume_20_baseline": round(vol_baseline, 2) if vol_baseline is not None else None,
            "volume_expansion_ratio": vol_ratio,
        },
        "methods": [
            "extrema-windows-v1",
            "sma-metrics-v1",
            "atr-regime-v1",
            "volume-ratio-v2",
        ],
        "limitations": limitations,
    }
