"""Activity, turnover, VWAP, volume-at-price, and zero-volume/NAV guard primitives.

All volume-derived metrics measure market activity/turnover proxies from OHLCV bars,
not order-book depth or bid-ask spreads. Zero-volume and flat-NAV series strictly
return None rather than fabricated fallback constants.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, datetime
from statistics import median
from typing import Any

from ..models import OHLCVBar
from .atr import wilder_atr


def _ols_slope(values: Sequence[float]) -> float | None:
    n = len(values)
    if n < 2:
        return None
    mean_x = (n - 1) / 2.0
    mean_y = sum(values) / n
    denom = sum((i - mean_x) ** 2 for i in range(n))
    if denom == 0.0:
        return None
    numer = sum((i - mean_x) * (val - mean_y) for i, val in enumerate(values))
    return numer / denom


def compute_volume_guards(
    bars: Sequence[OHLCVBar],
    symbol: str | None = None,
    window: int = 20,
) -> dict[str, Any]:
    """Detect zero-volume and NAV-only (flat intrabar range + zero volume) instruments."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 1:
        raise ValueError("window must be at least 1")

    recent = bars[-min(len(bars), window) :]
    zero_vol_total = sum(1 for b in bars if b.volume == 0.0)
    zero_vol_window = sum(1 for b in recent if b.volume == 0.0)
    has_volume_data = any(b.volume > 0.0 for b in recent)
    all_zero_range_recent = all(b.high == b.low for b in recent)
    is_bo_symbol = bool(symbol and symbol.strip().upper().endswith(".BO"))
    is_nav_instrument = (not has_volume_data) and (is_bo_symbol or all_zero_range_recent)

    return {
        "has_volume_data": has_volume_data,
        "is_nav_instrument": is_nav_instrument,
        "zero_volume_bar_count": zero_vol_total,
        "zero_volume_bar_count_window": zero_vol_window,
        "window": len(recent),
    }


def compute_volume_ratio(
    bars: Sequence[OHLCVBar],
    baseline_period: int = 20,
) -> dict[str, Any]:
    """Compute latest volume ratio strictly against prior bars [-baseline_period-1:-1]."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if baseline_period < 1:
        raise ValueError("baseline_period must be at least 1")

    latest_vol = float(bars[-1].volume)
    prior = [float(b.volume) for b in bars[-baseline_period - 1 : -1]]
    if not prior:
        return {
            "volume_ratio": None,
            "latest_volume": latest_vol,
            "baseline_mean_volume": None,
            "baseline_bars_used": 0,
            "unavailable_reason": "insufficient_prior_bars",
        }

    baseline_mean = sum(prior) / len(prior)
    if baseline_mean <= 0.0:
        return {
            "volume_ratio": None,
            "latest_volume": latest_vol,
            "baseline_mean_volume": 0.0,
            "baseline_bars_used": len(prior),
            "unavailable_reason": "zero_baseline_volume",
        }

    return {
        "volume_ratio": latest_vol / baseline_mean,
        "latest_volume": latest_vol,
        "baseline_mean_volume": baseline_mean,
        "baseline_bars_used": len(prior),
        "unavailable_reason": None,
    }


def compute_volume_zscore(
    bars: Sequence[OHLCVBar],
    window: int = 20,
) -> dict[str, Any]:
    """Compute sample z-score of latest volume against prior trailing window."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 2:
        raise ValueError("window must be at least 2")

    prior = [float(b.volume) for b in bars[-window - 1 : -1]]
    if len(prior) < 2:
        return {"volume_zscore": None, "window_bars_used": len(prior), "unavailable_reason": "insufficient_prior_bars"}

    mean_v = sum(prior) / len(prior)
    var_v = sum((v - mean_v) ** 2 for v in prior) / (len(prior) - 1)
    std_v = math.sqrt(var_v)
    if std_v <= 0.0 or (mean_v == 0.0 and bars[-1].volume == 0.0):
        return {"volume_zscore": None, "window_bars_used": len(prior), "unavailable_reason": "zero_volume_variance"}

    return {
        "volume_zscore": (float(bars[-1].volume) - mean_v) / std_v,
        "window_bars_used": len(prior),
        "unavailable_reason": None,
    }


def compute_turnover(
    bars: Sequence[OHLCVBar],
    window: int = 20,
) -> dict[str, Any]:
    """Compute latest traded turnover (close * volume) and trailing median turnover."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 1:
        raise ValueError("window must be at least 1")

    guards = compute_volume_guards(bars, window=window)
    if not guards["has_volume_data"]:
        return {
            "latest_turnover": None,
            "median_turnover": None,
            "window": window,
            "unavailable_reason": "no_volume_data",
        }

    latest_turnover = float(bars[-1].close) * float(bars[-1].volume)
    if len(bars) < window:
        med_turnover = None
    else:
        med_turnover = float(median(float(b.close) * float(b.volume) for b in bars[-window:]))

    return {
        "latest_turnover": latest_turnover,
        "median_turnover": med_turnover,
        "window": window,
        "unavailable_reason": None,
    }


def compute_up_down_volume_ratio(
    bars: Sequence[OHLCVBar],
    window: int = 20,
) -> dict[str, Any]:
    """Compute ratio of up-close bar volume to down-close bar volume over trailing window."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 1:
        raise ValueError("window must be at least 1")

    if len(bars) < window + 1:
        return {
            "up_down_volume_ratio": None,
            "up_volume": None,
            "down_volume": None,
            "window": window,
            "unavailable_reason": "insufficient_bars",
        }

    guards = compute_volume_guards(bars, window=window)
    if not guards["has_volume_data"]:
        return {
            "up_down_volume_ratio": None,
            "up_volume": None,
            "down_volume": None,
            "window": window,
            "unavailable_reason": "no_volume_data",
        }

    start = len(bars) - window
    up_vol = 0.0
    down_vol = 0.0
    for i in range(start, len(bars)):
        if bars[i].close > bars[i - 1].close:
            up_vol += float(bars[i].volume)
        elif bars[i].close < bars[i - 1].close:
            down_vol += float(bars[i].volume)

    ratio = (up_vol / down_vol) if down_vol > 0.0 else None
    return {
        "up_down_volume_ratio": ratio,
        "up_volume": up_vol,
        "down_volume": down_vol,
        "window": window,
        "unavailable_reason": "zero_down_volume" if down_vol <= 0.0 else None,
    }


def compute_obv_and_price_slope(
    bars: Sequence[OHLCVBar],
    window: int = 20,
) -> dict[str, Any]:
    """Compute OLS linear regression slopes of OBV and close price over trailing window."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 2:
        raise ValueError("window must be at least 2")

    if len(bars) < window:
        return {
            "obv_slope": None,
            "obv_slope_normalized": None,
            "price_slope": None,
            "price_slope_pct": None,
            "window": window,
            "unavailable_reason": "insufficient_bars",
        }

    closes = [float(b.close) for b in bars]
    price_window = closes[-window:]
    price_slope = _ols_slope(price_window)
    mean_price = sum(price_window) / len(price_window)
    price_slope_pct = (price_slope / mean_price * 100.0) if (price_slope is not None and mean_price > 0.0) else None

    guards = compute_volume_guards(bars, window=window)
    if not guards["has_volume_data"]:
        return {
            "obv_slope": None,
            "obv_slope_normalized": None,
            "price_slope": price_slope,
            "price_slope_pct": price_slope_pct,
            "window": window,
            "unavailable_reason": "no_volume_data",
        }

    obv_series: list[float] = [0.0]
    for i in range(1, len(bars)):
        prev_obv = obv_series[-1]
        if bars[i].close > bars[i - 1].close:
            obv_series.append(prev_obv + float(bars[i].volume))
        elif bars[i].close < bars[i - 1].close:
            obv_series.append(prev_obv - float(bars[i].volume))
        else:
            obv_series.append(prev_obv)

    obv_window = obv_series[-window:]
    obv_slope = _ols_slope(obv_window)
    mean_vol = sum(float(b.volume) for b in bars[-window:]) / window
    obv_slope_norm = (obv_slope / mean_vol) if (obv_slope is not None and mean_vol > 0.0) else None

    return {
        "obv_slope": obv_slope,
        "obv_slope_normalized": obv_slope_norm,
        "price_slope": price_slope,
        "price_slope_pct": price_slope_pct,
        "window": window,
        "unavailable_reason": None,
    }


def _compute_vwap_over_slice(
    bars_slice: Sequence[OHLCVBar],
    latest_close: float,
    latest_atr: float | None,
) -> tuple[float | None, float | None, float | None]:
    total_vol = sum(float(b.volume) for b in bars_slice)
    if total_vol <= 0.0:
        return None, None, None
    tp_vol = sum(((b.high + b.low + b.close) / 3.0) * float(b.volume) for b in bars_slice)
    vwap_val = tp_vol / total_vol
    dist_pct = ((latest_close - vwap_val) / vwap_val * 100.0) if vwap_val > 0.0 else None
    dist_atr = ((latest_close - vwap_val) / latest_atr) if (latest_atr is not None and latest_atr > 0.0) else None
    return vwap_val, dist_pct, dist_atr


def compute_rolling_vwap(
    bars: Sequence[OHLCVBar],
    window: int = 20,
    atr_period: int = 14,
) -> dict[str, Any]:
    """Compute rolling Volume-Weighted Average Price and distances in % and ATR."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 1:
        raise ValueError("window must be at least 1")

    if len(bars) < window:
        return {
            "rolling_vwap": None,
            "distance_pct": None,
            "distance_atr": None,
            "window": window,
            "unavailable_reason": "insufficient_bars",
        }

    atr_series = wilder_atr(bars, atr_period)
    latest_atr = atr_series[-1]
    vwap_val, dist_pct, dist_atr = _compute_vwap_over_slice(bars[-window:], float(bars[-1].close), latest_atr)
    return {
        "rolling_vwap": vwap_val,
        "distance_pct": dist_pct,
        "distance_atr": dist_atr,
        "window": window,
        "unavailable_reason": "no_volume_data" if vwap_val is None else None,
    }


def compute_avwap(
    bars: Sequence[OHLCVBar],
    anchor_date: str | date | datetime | None = None,
    atr_period: int = 14,
) -> dict[str, Any]:
    """Compute Anchored VWAP from anchor_date (or earliest bar if None) plus ATR distance."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    anchor_idx = 0
    if anchor_date is not None:
        if isinstance(anchor_date, datetime):
            target_date = anchor_date.date()
            found = next((i for i, b in enumerate(bars) if b.timestamp >= anchor_date), None)
            if found is None:
                found = next((i for i, b in enumerate(bars) if b.timestamp.date() >= target_date), None)
        elif isinstance(anchor_date, date):
            found = next((i for i, b in enumerate(bars) if b.timestamp.date() >= anchor_date), None)
        else:
            parsed = datetime.fromisoformat(str(anchor_date).replace("Z", "+00:00"))
            target_date = parsed.date()
            found = next((i for i, b in enumerate(bars) if b.timestamp.date() >= target_date), None)

        if found is None:
            return {
                "avwap": None,
                "anchor_date_used": None,
                "bars_anchored": 0,
                "distance_pct": None,
                "distance_atr": None,
                "unavailable_reason": "anchor_date_after_latest_bar",
            }
        anchor_idx = found

    atr_series = wilder_atr(bars, atr_period)
    latest_atr = atr_series[-1]
    anchored_slice = bars[anchor_idx:]
    vwap_val, dist_pct, dist_atr = _compute_vwap_over_slice(
        anchored_slice, float(bars[-1].close), latest_atr
    )
    return {
        "avwap": vwap_val,
        "anchor_date_used": anchored_slice[0].timestamp.date().isoformat(),
        "bars_anchored": len(anchored_slice),
        "distance_pct": dist_pct,
        "distance_atr": dist_atr,
        "unavailable_reason": "no_volume_data" if vwap_val is None else None,
    }


def compute_vap_poc(
    bars: Sequence[OHLCVBar],
    window: int = 60,
    bins: int = 20,
) -> dict[str, Any]:
    """Compute Volume-at-Price Point of Control (POC), HVN, LVN, and 70% value area."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 1 or bins < 2:
        raise ValueError("window must be >= 1 and bins must be >= 2")

    if len(bars) < window:
        return {
            "poc_price": None,
            "hvn_levels": [],
            "lvn_levels": [],
            "value_area_low": None,
            "value_area_high": None,
            "window": window,
            "bins": bins,
            "unavailable_reason": "insufficient_bars",
        }

    sub = bars[-window:]
    low_w = min(b.low for b in sub)
    high_w = max(b.high for b in sub)
    total_vol = sum(float(b.volume) for b in sub)
    if high_w <= low_w or total_vol <= 0.0:
        return {
            "poc_price": None,
            "hvn_levels": [],
            "lvn_levels": [],
            "value_area_low": None,
            "value_area_high": None,
            "window": window,
            "bins": bins,
            "unavailable_reason": "zero_range_or_zero_volume",
        }

    step = (high_w - low_w) / bins
    bin_volumes = [0.0] * bins
    bin_mids = [low_w + (idx + 0.5) * step for idx in range(bins)]

    for b in sub:
        tp = (b.high + b.low + b.close) / 3.0
        idx = min(bins - 1, max(0, int((tp - low_w) / step)))
        bin_volumes[idx] += float(b.volume)

    max_vol = max(bin_volumes)
    poc_idx = bin_volumes.index(max_vol)
    poc_price = bin_mids[poc_idx]

    hvn_levels = [bin_mids[i] for i, v in enumerate(bin_volumes) if v >= 0.7 * max_vol]
    lvn_levels = [
        bin_mids[i]
        for i, v in enumerate(bin_volumes)
        if 0.0 < v <= 0.3 * max_vol
    ]

    # 70% value area expanding outward from POC bin
    target_va_vol = 0.70 * total_vol
    va_vol = bin_volumes[poc_idx]
    lo_idx = poc_idx
    hi_idx = poc_idx
    while va_vol < target_va_vol and (lo_idx > 0 or hi_idx < bins - 1):
        left_vol = bin_volumes[lo_idx - 1] if lo_idx > 0 else -1.0
        right_vol = bin_volumes[hi_idx + 1] if hi_idx < bins - 1 else -1.0
        if right_vol >= left_vol and hi_idx < bins - 1:
            hi_idx += 1
            va_vol += bin_volumes[hi_idx]
        elif lo_idx > 0:
            lo_idx -= 1
            va_vol += bin_volumes[lo_idx]
        else:
            break

    return {
        "poc_price": poc_price,
        "hvn_levels": hvn_levels,
        "lvn_levels": lvn_levels,
        "value_area_low": low_w + lo_idx * step,
        "value_area_high": low_w + (hi_idx + 1) * step,
        "window": window,
        "bins": bins,
        "unavailable_reason": None,
    }


def compute_amihud_illiquidity(
    bars: Sequence[OHLCVBar],
    window: int = 20,
) -> dict[str, Any]:
    """Compute Amihud illiquidity ratio: mean(|return_i| / turnover_i) over trailing window."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if window < 1:
        raise ValueError("window must be at least 1")

    if len(bars) < window + 1:
        return {
            "amihud_raw": None,
            "amihud_per_million": None,
            "window": window,
            "unavailable_reason": "insufficient_bars",
        }

    ratios: list[float] = []
    start = len(bars) - window
    for i in range(start, len(bars)):
        prev_c = float(bars[i - 1].close)
        cur_c = float(bars[i].close)
        turnover = cur_c * float(bars[i].volume)
        if prev_c > 0.0 and turnover > 0.0:
            abs_ret = abs((cur_c / prev_c) - 1.0)
            ratios.append(abs_ret / turnover)

    if not ratios or len(ratios) < window:
        return {
            "amihud_raw": None,
            "amihud_per_million": None,
            "window": window,
            "unavailable_reason": "zero_turnover_bars_in_window",
        }

    mean_ratio = sum(ratios) / len(ratios)
    return {
        "amihud_raw": mean_ratio,
        "amihud_per_million": mean_ratio * 1_000_000.0,
        "window": window,
        "unavailable_reason": None,
    }


def compute_absorption_ratio(
    bars: Sequence[OHLCVBar],
    baseline_period: int = 20,
    atr_period: int = 14,
) -> dict[str, Any]:
    """Compute volume-to-range absorption proxy: volume_ratio / (TR_t / ATR_{t-1})."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    vol_info = compute_volume_ratio(bars, baseline_period=baseline_period)
    vol_ratio = vol_info["volume_ratio"]

    range_atr_ratio: float | None = None
    if len(bars) >= atr_period + 1:
        atr_series = wilder_atr(bars, atr_period)
        prior_atr = atr_series[-2]
        latest = bars[-1]
        prev = bars[-2]
        true_range = max(
            latest.high - latest.low,
            abs(latest.high - prev.close),
            abs(latest.low - prev.close),
        )
        if prior_atr is not None and prior_atr > 0.0:
            range_atr_ratio = true_range / prior_atr

    absorption: float | None = None
    reason: str | None = vol_info["unavailable_reason"]
    if vol_ratio is not None and range_atr_ratio is not None and range_atr_ratio > 0.0:
        absorption = vol_ratio / range_atr_ratio
        reason = None
    elif reason is None:
        reason = "zero_range_or_missing_atr"

    return {
        "absorption_ratio": absorption,
        "volume_ratio": vol_ratio,
        "range_atr_ratio": range_atr_ratio,
        "unavailable_reason": reason,
    }
