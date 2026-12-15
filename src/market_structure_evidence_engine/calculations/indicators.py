"""Parameterized technical, trend, momentum, volatility, and cross-asset indicators."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from typing import Any

from ..models import OHLCVBar
from .atr import wilder_atr


def _sma_series(values: Sequence[float], period: int) -> list[float | None]:
    if period < 1:
        raise ValueError("period must be at least 1")
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    running = sum(values[:period])
    out[period - 1] = running / period
    for i in range(period, len(values)):
        running += values[i] - values[i - period]
        out[i] = running / period
    return out


def _ema_series(values: Sequence[float], period: int) -> list[float | None]:
    if period < 1:
        raise ValueError("period must be at least 1")
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    k = 2.0 / (period + 1)
    ema_val = sum(values[:period]) / period
    out[period - 1] = ema_val
    for i in range(period, len(values)):
        ema_val = (values[i] - ema_val) * k + ema_val
        out[i] = ema_val
    return out


def _ema_from_nullable(values: Sequence[float | None], period: int) -> list[float | None]:
    if period < 1:
        raise ValueError("period must be at least 1")
    valid_indices = [i for i, v in enumerate(values) if v is not None]
    out: list[float | None] = [None] * len(values)
    if len(valid_indices) < period:
        return out
    first_slice = [float(values[idx]) for idx in valid_indices[:period]]
    ema_val = sum(first_slice) / period
    k = 2.0 / (period + 1)
    out[valid_indices[period - 1]] = ema_val
    for idx in valid_indices[period:]:
        ema_val = (float(values[idx]) - ema_val) * k + ema_val
        out[idx] = ema_val
    return out


def _percentile_rank(window_values: Sequence[float], current_value: float) -> float | None:
    if not window_values:
        return None
    if min(window_values) == max(window_values):
        return None
    count_le = sum(1 for v in window_values if v <= current_value)
    return (count_le / len(window_values)) * 100.0


def _crossover_age(
    fast_series: Sequence[float | None],
    slow_series: Sequence[float | None],
) -> tuple[str | None, int | None, str | None]:
    diffs: list[float | None] = [
        (f - s) if (f is not None and s is not None) else None
        for f, s in zip(fast_series, slow_series)
    ]
    latest = diffs[-1] if diffs else None
    if latest is None:
        return None, None, None

    if latest > 0:
        state = "fast_above_slow"
    elif latest < 0:
        state = "fast_below_slow"
    else:
        state = "equal"

    last_idx = len(diffs) - 1
    for idx in range(last_idx, 0, -1):
        cur = diffs[idx]
        prev = diffs[idx - 1]
        if cur is None or prev is None:
            break
        if prev <= 0.0 < cur:
            return state, last_idx - idx, "up"
        if prev >= 0.0 > cur:
            return state, last_idx - idx, "down"

    return state, None, None


def compute_price_summary(bars: Sequence[OHLCVBar]) -> dict[str, Any]:
    """Return latest bar price snapshot and 1-bar change metrics."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    latest = bars[-1]
    prev_close = float(bars[-2].close) if len(bars) >= 2 else None
    change_pts = (float(latest.close) - prev_close) if prev_close is not None else None
    change_pct = (
        (change_pts / prev_close) * 100.0
        if (change_pts is not None and prev_close is not None and prev_close > 0.0)
        else None
    )
    return {
        "latest_close": float(latest.close),
        "latest_open": float(latest.open),
        "latest_high": float(latest.high),
        "latest_low": float(latest.low),
        "latest_volume": float(latest.volume),
        "latest_timestamp": latest.timestamp.isoformat(),
        "latest_date": latest.timestamp.date().isoformat(),
        "prev_close": prev_close,
        "change_points": change_pts,
        "change_pct": change_pct,
        "bar_count": len(bars),
    }


def compute_returns(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (1, 5, 20, 60),
) -> dict[str, Any]:
    """Compute trailing close-to-close percentage returns for configured windows."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    latest_close = float(bars[-1].close)
    out: dict[str, float | None] = {}
    for w in windows:
        if w < 1:
            raise ValueError("return windows must be at least 1")
        if len(bars) >= w + 1:
            prior_close = float(bars[-w - 1].close)
            out[str(w)] = ((latest_close / prior_close) - 1.0) * 100.0 if prior_close > 0.0 else None
        else:
            out[str(w)] = None
    return {"returns_pct": out, "windows": list(windows)}


def compute_sma(
    bars: Sequence[OHLCVBar],
    periods: Sequence[int] = (20, 50, 200),
    slope_lookback: int = 5,
    atr_period: int = 14,
) -> dict[str, Any]:
    """Compute SMA values, % distance from close, slope %, and ATR extension (C-SMA)/ATR."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if slope_lookback < 1:
        raise ValueError("slope_lookback must be at least 1")

    closes = [float(b.close) for b in bars]
    latest_close = closes[-1]
    atr_series = wilder_atr(bars, atr_period)
    latest_atr = atr_series[-1]

    per_period: dict[str, dict[str, float | None]] = {}
    for p in periods:
        series = _sma_series(closes, p)
        val = series[-1]
        dist_pct = ((latest_close - val) / val) * 100.0 if (val is not None and val > 0.0) else None
        slope_pct: float | None = None
        if val is not None and len(series) > slope_lookback:
            prev_val = series[-1 - slope_lookback]
            if prev_val is not None and prev_val > 0.0:
                slope_pct = ((val - prev_val) / prev_val) * 100.0
        atr_ext = (
            (latest_close - val) / latest_atr
            if (val is not None and latest_atr is not None and latest_atr > 0.0)
            else None
        )
        per_period[str(p)] = {
            "value": val,
            "distance_pct": dist_pct,
            "slope_pct": slope_pct,
            "atr_extension": atr_ext,
        }

    return {
        "periods": per_period,
        "slope_lookback": slope_lookback,
        "atr_period": atr_period,
    }


def compute_ema(
    bars: Sequence[OHLCVBar],
    periods: Sequence[int] = (9, 21, 50, 200),
    cross_pair: Sequence[int] = (9, 21),
) -> dict[str, Any]:
    """Compute EMA values, % distance from close, and crossover age for cross_pair."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if len(cross_pair) != 2:
        raise ValueError("cross_pair must contain exactly 2 periods (fast, slow)")

    closes = [float(b.close) for b in bars]
    latest_close = closes[-1]

    series_cache: dict[int, list[float | None]] = {}
    per_period: dict[str, dict[str, float | None]] = {}
    for p in periods:
        ser = _ema_series(closes, p)
        series_cache[p] = ser
        val = ser[-1]
        dist_pct = ((latest_close - val) / val) * 100.0 if (val is not None and val > 0.0) else None
        per_period[str(p)] = {
            "value": val,
            "distance_pct": dist_pct,
        }

    fast_p, slow_p = int(cross_pair[0]), int(cross_pair[1])
    fast_ser = series_cache.get(fast_p) or _ema_series(closes, fast_p)
    slow_ser = series_cache.get(slow_p) or _ema_series(closes, slow_p)
    cross_state, cross_age, cross_dir = _crossover_age(fast_ser, slow_ser)
    fast_val = fast_ser[-1]
    slow_val = slow_ser[-1]
    spread_pct = (
        ((fast_val - slow_val) / slow_val) * 100.0
        if (fast_val is not None and slow_val is not None and slow_val > 0.0)
        else None
    )

    return {
        "periods": per_period,
        "cross_pair": [fast_p, slow_p],
        "cross_state": cross_state,
        "crossover_age_bars": cross_age,
        "cross_direction": cross_dir,
        "cross_spread_pct": spread_pct,
    }


def compute_ma_alignment(
    bars: Sequence[OHLCVBar],
    fast: int = 20,
    mid: int = 50,
    slow: int = 200,
    ma_type: str = "sma",
) -> dict[str, Any]:
    """Compute purely factual moving average ordering relations and structural sequence tag."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if ma_type not in ("sma", "ema"):
        raise ValueError("ma_type must be 'sma' or 'ema'")

    closes = [float(b.close) for b in bars]
    latest_close = closes[-1]
    fn = _sma_series if ma_type == "sma" else _ema_series

    v_fast = fn(closes, fast)[-1]
    v_mid = fn(closes, mid)[-1]
    v_slow = fn(closes, slow)[-1]

    if v_fast is not None and v_mid is not None and v_slow is not None:
        if latest_close > v_fast > v_mid > v_slow:
            alignment = "c_gt_fast_gt_mid_gt_slow"
        elif latest_close < v_fast < v_mid < v_slow:
            alignment = "c_lt_fast_lt_mid_lt_slow"
        elif latest_close > v_slow and latest_close < v_fast:
            alignment = "c_gt_slow_lt_fast"
        elif latest_close < v_slow and latest_close > v_fast:
            alignment = "c_lt_slow_gt_fast"
        else:
            alignment = "mixed"
    elif v_fast is not None and v_mid is not None:
        if latest_close > v_fast > v_mid:
            alignment = "c_gt_fast_gt_mid"
        elif latest_close < v_fast < v_mid:
            alignment = "c_lt_fast_lt_mid"
        else:
            alignment = "mixed_short"
    else:
        alignment = "insufficient_history"

    return {
        "alignment": alignment,
        "ma_type": ma_type,
        "periods": {"fast": fast, "mid": mid, "slow": slow},
        "values": {"fast": v_fast, "mid": v_mid, "slow": v_slow},
        "close_gt_fast": (latest_close > v_fast) if v_fast is not None else None,
        "close_gt_mid": (latest_close > v_mid) if v_mid is not None else None,
        "close_gt_slow": (latest_close > v_slow) if v_slow is not None else None,
        "fast_gt_mid": (v_fast > v_mid) if (v_fast is not None and v_mid is not None) else None,
        "mid_gt_slow": (v_mid > v_slow) if (v_mid is not None and v_slow is not None) else None,
    }


def rsi_series(
    bars: Sequence[OHLCVBar],
    period: int = 14,
    method: str = "wilder",
) -> list[float | None]:
    """Compute RSI series aligned to bars using Wilder RMA or SMA gain/loss averaging."""
    if period < 1:
        raise ValueError("period must be at least 1")
    if method not in ("wilder", "sma"):
        raise ValueError("method must be 'wilder' or 'sma'")

    n = len(bars)
    out: list[float | None] = [None] * n
    if n < period + 1:
        return out

    gains: list[float] = [0.0]
    losses: list[float] = [0.0]
    for i in range(1, n):
        diff = float(bars[i].close) - float(bars[i - 1].close)
        gains.append(max(0.0, diff))
        losses.append(max(0.0, -diff))

    def _to_rsi(avg_gain: float, avg_loss: float) -> float | None:
        if avg_gain == 0.0 and avg_loss == 0.0:
            return None
        if avg_loss == 0.0:
            return 100.0
        if avg_gain == 0.0:
            return 0.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    if method == "sma":
        for i in range(period, n):
            avg_g = sum(gains[i - period + 1 : i + 1]) / period
            avg_l = sum(losses[i - period + 1 : i + 1]) / period
            out[i] = _to_rsi(avg_g, avg_l)
        return out

    avg_g = sum(gains[1 : period + 1]) / period
    avg_l = sum(losses[1 : period + 1]) / period
    out[period] = _to_rsi(avg_g, avg_l)
    for i in range(period + 1, n):
        avg_g = ((period - 1) * avg_g + gains[i]) / period
        avg_l = ((period - 1) * avg_l + losses[i]) / period
        out[i] = _to_rsi(avg_g, avg_l)
    return out


def compute_rsi(
    bars: Sequence[OHLCVBar],
    period: int = 14,
    method: str = "wilder",
    divergence_lookback: int = 14,
) -> dict[str, Any]:
    """Compute RSI and factual price-vs-RSI window divergence flags."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if divergence_lookback < 4:
        raise ValueError("divergence_lookback must be at least 4")

    series = rsi_series(bars, period=period, method=method)
    latest_rsi = series[-1]
    undefined_reason: str | None = None
    if len(bars) < period + 1:
        undefined_reason = "insufficient_bars"
    elif latest_rsi is None:
        undefined_reason = "zero_price_movement"

    price_hh_rsi_lh: bool | None = None
    price_ll_rsi_hl: bool | None = None
    rsi_min: float | None = None
    rsi_max: float | None = None

    valid_tail = [v for v in series[-divergence_lookback:] if v is not None]
    if len(valid_tail) == divergence_lookback and len(bars) >= divergence_lookback:
        rsi_min = min(valid_tail)
        rsi_max = max(valid_tail)
        half = divergence_lookback // 2
        prior_bars = bars[-divergence_lookback:-half]
        recent_bars = bars[-half:]
        prior_rsi = [v for v in series[-divergence_lookback:-half] if v is not None]
        recent_rsi = [v for v in series[-half:] if v is not None]
        if prior_bars and recent_bars and prior_rsi and recent_rsi:
            price_hh_rsi_lh = (
                max(b.high for b in recent_bars) > max(b.high for b in prior_bars)
                and max(recent_rsi) < max(prior_rsi)
            )
            price_ll_rsi_hl = (
                min(b.low for b in recent_bars) < min(b.low for b in prior_bars)
                and min(recent_rsi) > min(prior_rsi)
            )

    return {
        "rsi": latest_rsi,
        "period": period,
        "method": method,
        "divergence_lookback": divergence_lookback,
        "price_higher_high_rsi_lower_high": price_hh_rsi_lh,
        "price_lower_low_rsi_higher_low": price_ll_rsi_hl,
        "rsi_min_lookback": rsi_min,
        "rsi_max_lookback": rsi_max,
        "undefined_reason": undefined_reason,
    }


def compute_atr_regime(
    bars: Sequence[OHLCVBar],
    period: int = 14,
    regime_window: int = 252,
) -> dict[str, Any]:
    """Compute Wilder ATR, ATR % of close, and trailing regime percentile rank."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if regime_window < 2:
        raise ValueError("regime_window must be at least 2")

    atr_vals = wilder_atr(bars, period)
    latest_atr = atr_vals[-1]
    latest_close = float(bars[-1].close)
    atr_pct = (latest_atr / latest_close) * 100.0 if (latest_atr is not None and latest_close > 0.0) else None

    valid_atr_pcts = [
        (a / float(b.close)) * 100.0
        for b, a in zip(bars, atr_vals)
        if a is not None and b.close > 0.0
    ]

    atr_pct_rank: float | None = None
    if (
        atr_pct is not None
        and latest_atr is not None
        and latest_atr > 0.0
        and len(valid_atr_pcts) >= regime_window
    ):
        atr_pct_rank = _percentile_rank(valid_atr_pcts[-regime_window:], atr_pct)

    return {
        "atr": latest_atr,
        "atr_percent": atr_pct,
        "atr_pct_rank": atr_pct_rank,
        "atr_pct_sample_count": len(valid_atr_pcts),
        "period": period,
        "regime_window": regime_window,
    }


def compute_realized_vol(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (20, 60),
    annualization: int = 252,
) -> dict[str, Any]:
    """Compute annualized realized log-return volatility (%) over configured windows."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if annualization < 1:
        raise ValueError("annualization must be at least 1")

    log_rets: list[float | None] = [None]
    for i in range(1, len(bars)):
        prev_c = float(bars[i - 1].close)
        cur_c = float(bars[i].close)
        if prev_c > 0.0 and cur_c > 0.0:
            log_rets.append(math.log(cur_c / prev_c))
        else:
            log_rets.append(None)

    ann_vol: dict[str, float | None] = {}
    daily_vol: dict[str, float | None] = {}
    for w in windows:
        if w < 2:
            raise ValueError("realized_vol windows must be at least 2")
        if len(bars) < w + 1:
            ann_vol[str(w)] = None
            daily_vol[str(w)] = None
            continue
        sub = log_rets[-w:]
        if any(r is None for r in sub):
            ann_vol[str(w)] = None
            daily_vol[str(w)] = None
            continue
        vals = [float(r) for r in sub if r is not None]
        mean_r = sum(vals) / len(vals)
        var_r = sum((r - mean_r) ** 2 for r in vals) / (len(vals) - 1)
        std_r = math.sqrt(var_r)
        daily_vol[str(w)] = std_r * 100.0
        ann_vol[str(w)] = std_r * math.sqrt(annualization) * 100.0

    return {
        "annualized_vol_pct": ann_vol,
        "daily_vol_pct": daily_vol,
        "annualization": annualization,
        "windows": list(windows),
    }


def compute_bollinger(
    bars: Sequence[OHLCVBar],
    period: int = 20,
    num_std: float = 2.0,
    bandwidth_window: int = 252,
) -> dict[str, Any]:
    """Compute Bollinger Bands, %B, bandwidth, and trailing bandwidth percentile."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if period < 2:
        raise ValueError("period must be at least 2")
    if num_std <= 0.0:
        raise ValueError("num_std must be positive")

    closes = [float(b.close) for b in bars]
    n = len(closes)
    bw_series: list[float] = []
    upper_latest: float | None = None
    mid_latest: float | None = None
    lower_latest: float | None = None
    pct_b_latest: float | None = None
    bw_latest: float | None = None

    for i in range(period - 1, n):
        sub = closes[i - period + 1 : i + 1]
        mid = sum(sub) / period
        var = sum((c - mid) ** 2 for c in sub) / period
        std = math.sqrt(var)
        upper = mid + num_std * std
        lower = mid - num_std * std
        bw = ((upper - lower) / mid) if mid > 0.0 else None
        if bw is not None:
            bw_series.append(bw)
        if i == n - 1:
            upper_latest = upper
            mid_latest = mid
            lower_latest = lower
            bw_latest = bw
            span = upper - lower
            pct_b_latest = ((closes[i] - lower) / span) if span > 0.0 else None

    bw_percentile: float | None = None
    if bw_latest is not None and bw_latest > 0.0 and len(bw_series) >= bandwidth_window:
        bw_percentile = _percentile_rank(bw_series[-bandwidth_window:], bw_latest)

    return {
        "upper": upper_latest,
        "mid": mid_latest,
        "lower": lower_latest,
        "pct_b": pct_b_latest,
        "bandwidth": bw_latest,
        "bandwidth_pct": (bw_latest * 100.0) if bw_latest is not None else None,
        "bandwidth_percentile": bw_percentile,
        "period": period,
        "num_std": num_std,
        "bandwidth_window": bandwidth_window,
    }


def compute_macd(
    bars: Sequence[OHLCVBar],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
    hist_slope_bars: int = 3,
) -> dict[str, Any]:
    """Compute MACD line, signal line, histogram, histogram slope, and crossover age."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if fast < 1 or slow <= fast or signal < 1 or hist_slope_bars < 1:
        raise ValueError("invalid MACD parameters")

    closes = [float(b.close) for b in bars]
    ema_fast = _ema_series(closes, fast)
    ema_slow = _ema_series(closes, slow)
    macd_line: list[float | None] = [
        (f - s) if (f is not None and s is not None) else None
        for f, s in zip(ema_fast, ema_slow)
    ]
    signal_line = _ema_from_nullable(macd_line, signal)
    histogram: list[float | None] = [
        (m - sig) if (m is not None and sig is not None) else None
        for m, sig in zip(macd_line, signal_line)
    ]

    latest_macd = macd_line[-1]
    latest_signal = signal_line[-1]
    latest_hist = histogram[-1]

    hist_slope: float | None = None
    if latest_hist is not None and len(histogram) > hist_slope_bars:
        prev_hist = histogram[-1 - hist_slope_bars]
        if prev_hist is not None:
            hist_slope = (latest_hist - prev_hist) / hist_slope_bars

    cross_state, cross_age, cross_dir = _crossover_age(macd_line, signal_line)
    mapped_state: str | None = None
    if cross_state == "fast_above_slow":
        mapped_state = "macd_above_signal"
    elif cross_state == "fast_below_slow":
        mapped_state = "macd_below_signal"
    elif cross_state == "equal":
        mapped_state = "equal"

    return {
        "macd_line": latest_macd,
        "signal_line": latest_signal,
        "histogram": latest_hist,
        "histogram_slope": hist_slope,
        "cross_state": mapped_state,
        "crossover_age_bars": cross_age,
        "cross_direction": cross_dir,
        "params": {"fast": fast, "slow": slow, "signal": signal, "hist_slope_bars": hist_slope_bars},
    }


def compute_adx(
    bars: Sequence[OHLCVBar],
    period: int = 14,
) -> dict[str, Any]:
    """Compute Wilder ADX, +DI, and -DI."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if period < 1:
        raise ValueError("period must be at least 1")

    n = len(bars)
    if n < 2 * period:
        return {
            "adx": None,
            "plus_di": None,
            "minus_di": None,
            "di_spread": None,
            "period": period,
            "unavailable_reason": "insufficient_bars",
        }

    tr_list: list[float] = [0.0]
    plus_dm_list: list[float] = [0.0]
    minus_dm_list: list[float] = [0.0]
    for i in range(1, n):
        cur = bars[i]
        prev = bars[i - 1]
        tr = max(
            cur.high - cur.low,
            abs(cur.high - prev.close),
            abs(cur.low - prev.close),
        )
        up_move = cur.high - prev.high
        down_move = prev.low - cur.low
        plus_dm = up_move if (up_move > down_move and up_move > 0.0) else 0.0
        minus_dm = down_move if (down_move > up_move and down_move > 0.0) else 0.0
        tr_list.append(tr)
        plus_dm_list.append(plus_dm)
        minus_dm_list.append(minus_dm)

    sm_tr = sum(tr_list[1 : period + 1])
    sm_plus = sum(plus_dm_list[1 : period + 1])
    sm_minus = sum(minus_dm_list[1 : period + 1])

    dx_values: list[float | None] = [None] * n
    plus_di_latest: float | None = None
    minus_di_latest: float | None = None

    def _di_and_dx(tr_s: float, p_s: float, m_s: float) -> tuple[float | None, float | None, float | None]:
        if tr_s <= 0.0:
            return None, None, None
        p_di = (p_s / tr_s) * 100.0
        m_di = (m_s / tr_s) * 100.0
        denom = p_di + m_di
        dx = (abs(p_di - m_di) / denom) * 100.0 if denom > 0.0 else 0.0
        return p_di, m_di, dx

    plus_di_latest, minus_di_latest, dx_first = _di_and_dx(sm_tr, sm_plus, sm_minus)
    dx_values[period] = dx_first

    for i in range(period + 1, n):
        sm_tr = sm_tr - (sm_tr / period) + tr_list[i]
        sm_plus = sm_plus - (sm_plus / period) + plus_dm_list[i]
        sm_minus = sm_minus - (sm_minus / period) + minus_dm_list[i]
        plus_di_latest, minus_di_latest, dx_val = _di_and_dx(sm_tr, sm_plus, sm_minus)
        dx_values[i] = dx_val

    dx_seed_slice = dx_values[period : 2 * period]
    if any(v is None for v in dx_seed_slice):
        return {
            "adx": None,
            "plus_di": plus_di_latest,
            "minus_di": minus_di_latest,
            "di_spread": (plus_di_latest - minus_di_latest)
            if (plus_di_latest is not None and minus_di_latest is not None)
            else None,
            "period": period,
            "unavailable_reason": "zero_true_range",
        }

    adx_val = sum(float(v) for v in dx_seed_slice if v is not None) / period
    for i in range(2 * period, n):
        dx_i = dx_values[i]
        if dx_i is None:
            adx_val = None  # type: ignore[assignment]
            break
        adx_val = ((period - 1) * adx_val + dx_i) / period

    if sm_tr <= 0.0:
        adx_val = None  # type: ignore[assignment]
        plus_di_latest = None
        minus_di_latest = None

    return {
        "adx": adx_val,
        "plus_di": plus_di_latest,
        "minus_di": minus_di_latest,
        "di_spread": (plus_di_latest - minus_di_latest)
        if (plus_di_latest is not None and minus_di_latest is not None)
        else None,
        "period": period,
        "unavailable_reason": "zero_true_range" if adx_val is None else None,
    }


def compute_range_percentiles(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (20, 60, 252),
    reference_price: float | None = None,
) -> dict[str, Any]:
    """Compute range position percentiles [0..100]; returns None when len(bars) < w or high == low."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    p_ref = float(reference_price) if reference_price is not None else float(bars[-1].close)
    percentiles: dict[str, float | None] = {}
    for w in windows:
        if w < 1:
            raise ValueError("range_percentiles windows must be at least 1")
        if len(bars) < w:
            percentiles[str(w)] = None
            continue
        sub = bars[-w:]
        low_w = min(b.low for b in sub)
        high_w = max(b.high for b in sub)
        span_w = high_w - low_w
        percentiles[str(w)] = ((p_ref - low_w) / span_w) * 100.0 if span_w > 0.0 else None

    return {"percentiles": percentiles, "windows": list(windows)}


def compute_extrema_windows(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (252,),
    include_all_time: bool = True,
) -> dict[str, Any]:
    """Compute window extrema (high, low, dates, distances) and optional all-time extrema."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    latest_close = float(bars[-1].close)

    def _summarize_slice(sub: Sequence[OHLCVBar]) -> dict[str, Any]:
        h_bar = max(sub, key=lambda b: float(b.high))
        l_bar = min(sub, key=lambda b: float(b.low))
        h_val = float(h_bar.high)
        l_val = float(l_bar.low)
        return {
            "high": h_val,
            "high_date": h_bar.timestamp.date().isoformat(),
            "distance_to_high_points": latest_close - h_val,
            "distance_to_high_pct": ((latest_close - h_val) / h_val) * 100.0 if h_val > 0.0 else None,
            "low": l_val,
            "low_date": l_bar.timestamp.date().isoformat(),
            "distance_to_low_points": latest_close - l_val,
            "distance_to_low_pct": ((latest_close - l_val) / l_val) * 100.0 if l_val > 0.0 else None,
            "bars_evaluated": len(sub),
        }

    window_map: dict[str, Any] = {}
    for w in windows:
        if w < 1:
            raise ValueError("extrema_windows entries must be at least 1")
        sub = bars[-w:] if len(bars) >= w else bars
        entry = _summarize_slice(sub)
        entry["window_complete"] = len(bars) >= w
        window_map[str(w)] = entry

    result: dict[str, Any] = {"windows": window_map}
    if include_all_time:
        result["all_time"] = _summarize_slice(bars)
    return result


def compute_swing_levels(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (20, 60),
) -> dict[str, Any]:
    """Compute swing high, swing low, midpoint, and span % over trailing windows."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    latest_close = float(bars[-1].close)
    out: dict[str, Any] = {}
    for w in windows:
        if w < 1:
            raise ValueError("swing_levels windows must be at least 1")
        if len(bars) < w:
            out[str(w)] = None
            continue
        sub = bars[-w:]
        h_bar = max(sub, key=lambda b: float(b.high))
        l_bar = min(sub, key=lambda b: float(b.low))
        sh = float(h_bar.high)
        sl = float(l_bar.low)
        out[str(w)] = {
            "swing_high": sh,
            "swing_high_date": h_bar.timestamp.date().isoformat(),
            "swing_low": sl,
            "swing_low_date": l_bar.timestamp.date().isoformat(),
            "midpoint": (sh + sl) / 2.0,
            "range_pct": ((sh - sl) / sl) * 100.0 if sl > 0.0 else None,
            "distance_to_high_pct": ((latest_close - sh) / sh) * 100.0 if sh > 0.0 else None,
            "distance_to_low_pct": ((latest_close - sl) / sl) * 100.0 if sl > 0.0 else None,
        }
    return {"windows": out}


def compute_time_in_band(
    bars: Sequence[OHLCVBar],
    lower: float,
    upper: float,
    window: int = 60,
) -> dict[str, Any]:
    """Compute empirical bar counts and percentages inside/above/below [lower, upper]."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if lower > upper:
        raise ValueError("lower must not exceed upper")
    if window < 1:
        raise ValueError("window must be at least 1")

    sub = bars[-min(len(bars), window) :]
    n = len(sub)
    in_close = sum(1 for b in sub if lower <= b.close <= upper)
    intersecting = sum(1 for b in sub if b.high >= lower and b.low <= upper)
    below_close = sum(1 for b in sub if b.close < lower)
    above_close = sum(1 for b in sub if b.close > upper)
    return {
        "lower": lower,
        "upper": upper,
        "window_requested": window,
        "bars_evaluated": n,
        "bars_in_band_close": in_close,
        "pct_bars_in_band_close": (in_close / n) * 100.0,
        "bars_intersecting_band": intersecting,
        "pct_bars_intersecting_band": (intersecting / n) * 100.0,
        "bars_below_band_close": below_close,
        "bars_above_band_close": above_close,
    }


def compute_compression_ratio(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (30, 60),
    atr_period: int = 14,
) -> dict[str, Any]:
    """Compute window price range width %, range-to-ATR ratio, and ATR change %."""
    if not bars:
        raise ValueError("bars sequence must not be empty")

    latest_close = float(bars[-1].close)
    atr_vals = wilder_atr(bars, atr_period)
    latest_atr = atr_vals[-1]

    out: dict[str, Any] = {}
    for w in windows:
        if w < 1:
            raise ValueError("compression_ratio windows must be at least 1")
        if len(bars) < w:
            out[str(w)] = None
            continue
        sub = bars[-w:]
        high_w = max(b.high for b in sub)
        low_w = min(b.low for b in sub)
        span = high_w - low_w
        range_width_pct = (span / latest_close) * 100.0 if latest_close > 0.0 else None
        range_to_atr = (span / latest_atr) if (latest_atr is not None and latest_atr > 0.0) else None

        atr_change_pct: float | None = None
        if len(atr_vals) > w and latest_atr is not None:
            prior_atr = atr_vals[-1 - w]
            if prior_atr is not None and prior_atr > 0.0:
                atr_change_pct = ((latest_atr - prior_atr) / prior_atr) * 100.0

        out[str(w)] = {
            "range_width_pct": range_width_pct,
            "range_to_atr": range_to_atr,
            "atr_change_pct": atr_change_pct,
        }
    return {"windows": out, "atr_period": atr_period}


def _align_close_maps(
    series_map: dict[str, Sequence[OHLCVBar]],
) -> tuple[list[date], dict[str, list[float]]]:
    date_maps: dict[str, dict[date, float]] = {}
    common_dates: set[date] | None = None
    for sym, sym_bars in series_map.items():
        dmap = {b.timestamp.date(): float(b.close) for b in sym_bars}
        date_maps[sym] = dmap
        dset = set(dmap.keys())
        common_dates = dset if common_dates is None else (common_dates & dset)

    if not common_dates:
        return [], {sym: [] for sym in series_map}

    sorted_dates = sorted(common_dates)
    aligned = {
        sym: [date_maps[sym][dt] for dt in sorted_dates]
        for sym in series_map
    }
    return sorted_dates, aligned


def compute_relative_strength(
    bars: Sequence[OHLCVBar],
    benchmark_bars: Sequence[OHLCVBar] | None,
    windows: Sequence[int] = (5, 20, 60, 252),
) -> dict[str, Any]:
    """Compute asset return, benchmark return, excess return %, and relative ratio return %."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if not benchmark_bars:
        return {
            "windows": {str(w): None for w in windows},
            "aligned_bars": 0,
            "unavailable_reason": "benchmark_bars_required",
        }

    aligned_dates, aligned = _align_close_maps({"asset": bars, "benchmark": benchmark_bars})
    a_closes = aligned["asset"]
    b_closes = aligned["benchmark"]
    n_aligned = len(aligned_dates)

    out: dict[str, Any] = {}
    for w in windows:
        if w < 1:
            raise ValueError("relative_strength windows must be at least 1")
        if n_aligned < w + 1:
            out[str(w)] = None
            continue
        a_0, a_t = a_closes[-w - 1], a_closes[-1]
        b_0, b_t = b_closes[-w - 1], b_closes[-1]
        if a_0 <= 0.0 or b_0 <= 0.0:
            out[str(w)] = None
            continue
        r_a = (a_t / a_0) - 1.0
        r_b = (b_t / b_0) - 1.0
        out[str(w)] = {
            "asset_return_pct": r_a * 100.0,
            "benchmark_return_pct": r_b * 100.0,
            "excess_return_pct": (r_a - r_b) * 100.0,
            "relative_ratio_return_pct": (((1.0 + r_a) / (1.0 + r_b)) - 1.0) * 100.0 if (1.0 + r_b) > 0.0 else None,
        }

    return {
        "windows": out,
        "aligned_bars": n_aligned,
        "unavailable_reason": None if n_aligned > 0 else "no_overlapping_dates",
    }


def compute_rolling_correlation(
    series_map: dict[str, Sequence[OHLCVBar]] | None,
    window: int = 60,
    method: str = "pearson",
) -> dict[str, Any]:
    """Compute pairwise Pearson correlation of daily close returns over trailing aligned window."""
    if window < 2:
        raise ValueError("window must be at least 2")
    if method != "pearson":
        raise ValueError("only method='pearson' is supported")
    if not series_map or len(series_map) < 2:
        return {
            "matrix": {},
            "window": window,
            "aligned_return_count": 0,
            "unavailable_reason": "at_least_two_series_required",
        }

    symbols = list(series_map.keys())
    aligned_dates, aligned = _align_close_maps(series_map)
    n_dates = len(aligned_dates)
    if n_dates < window + 1:
        return {
            "matrix": {s: {t: None for t in symbols} for s in symbols},
            "window": window,
            "aligned_return_count": max(0, n_dates - 1),
            "unavailable_reason": "insufficient_aligned_bars",
        }

    rets: dict[str, list[float]] = {}
    for sym in symbols:
        c = aligned[sym][-(window + 1) :]
        rets[sym] = [
            (c[i] / c[i - 1]) - 1.0 if c[i - 1] > 0.0 else 0.0
            for i in range(1, len(c))
        ]

    matrix: dict[str, dict[str, float | None]] = {s: {} for s in symbols}
    for i, s1 in enumerate(symbols):
        x = rets[s1]
        mean_x = sum(x) / window
        var_x = sum((v - mean_x) ** 2 for v in x)
        for j, s2 in enumerate(symbols):
            if i == j:
                matrix[s1][s2] = 1.0 if var_x > 0.0 else None
                continue
            if j < i:
                matrix[s1][s2] = matrix[s2][s1]
                continue
            y = rets[s2]
            mean_y = sum(y) / window
            var_y = sum((v - mean_y) ** 2 for v in y)
            if var_x <= 0.0 or var_y <= 0.0:
                matrix[s1][s2] = None
            else:
                cov = sum((vx - mean_x) * (vy - mean_y) for vx, vy in zip(x, y))
                matrix[s1][s2] = cov / math.sqrt(var_x * var_y)

    return {
        "matrix": matrix,
        "window": window,
        "aligned_return_count": window,
        "unavailable_reason": None,
    }
