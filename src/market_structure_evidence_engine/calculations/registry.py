"""Composable parameterized metric and group registry for pure-math market evidence."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from ..models import OHLCVBar
from .candles import (
    compute_candle_anatomy,
    compute_inside_bars,
    compute_narrow_range,
    compute_price_streaks,
)
from .indicators import (
    compute_adx,
    compute_atr_regime,
    compute_bollinger,
    compute_compression_ratio,
    compute_ema,
    compute_extrema_windows,
    compute_ma_alignment,
    compute_macd,
    compute_price_summary,
    compute_range_percentiles,
    compute_realized_vol,
    compute_relative_strength,
    compute_returns,
    compute_rolling_correlation,
    compute_rsi,
    compute_sma,
    compute_swing_levels,
    compute_time_in_band,
)
from .liquidity import (
    compute_absorption_ratio,
    compute_amihud_illiquidity,
    compute_avwap,
    compute_obv_and_price_slope,
    compute_rolling_vwap,
    compute_turnover,
    compute_up_down_volume_ratio,
    compute_vap_poc,
    compute_volume_guards,
    compute_volume_ratio,
    compute_volume_zscore,
)


@dataclass(frozen=True, slots=True)
class MetricSpec:
    metric_id: str
    group: str
    description: str
    params_schema: dict[str, dict[str, Any]]
    outputs: tuple[str, ...]
    method_version: str
    runner: Callable[..., dict[str, Any]]


DEFAULT_GROUPS: tuple[str, ...] = (
    "price_trend",
    "momentum_volatility",
    "candles_compression",
    "activity_volume",
)

GROUP_DESCRIPTIONS: dict[str, str] = {
    "price_trend": "Latest price summary, returns, SMAs, EMAs, alignment ordering, range percentiles, extrema, and swing levels.",
    "momentum_volatility": "RSI, Wilder ATR regime, realized volatility, Bollinger Bands, MACD, ADX, and range compression ratios.",
    "candles_compression": "Intrabar anatomy, gap metrics, range/ATR ratio, wick asymmetry, inside bars, NR4/NR7, and price streaks.",
    "activity_volume": "OHLCV volume activity/turnover proxies, VWAP/AVWAP, volume-at-price POC/HVN/LVN, Amihud, absorption, and NAV guards.",
    "relative_cross_asset": "Benchmark relative strength and rolling pairwise return correlation matrix.",
}


def _run_price_summary(bars: Sequence[OHLCVBar], **kwargs: Any) -> dict[str, Any]:
    return compute_price_summary(bars)


def _run_returns(bars: Sequence[OHLCVBar], windows: Sequence[int] = (1, 5, 20, 60), **kwargs: Any) -> dict[str, Any]:
    return compute_returns(bars, windows=windows)


def _run_sma(
    bars: Sequence[OHLCVBar],
    periods: Sequence[int] = (20, 50, 200),
    slope_lookback: int = 5,
    atr_period: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_sma(bars, periods=periods, slope_lookback=slope_lookback, atr_period=atr_period)


def _run_ema(
    bars: Sequence[OHLCVBar],
    periods: Sequence[int] = (9, 21, 50, 200),
    cross_pair: Sequence[int] = (9, 21),
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_ema(bars, periods=periods, cross_pair=cross_pair)


def _run_ma_alignment(
    bars: Sequence[OHLCVBar],
    fast: int = 20,
    mid: int = 50,
    slow: int = 200,
    ma_type: str = "sma",
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_ma_alignment(bars, fast=fast, mid=mid, slow=slow, ma_type=ma_type)


def _run_range_percentiles(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (20, 60, 252),
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_range_percentiles(bars, windows=windows)


def _run_extrema_windows(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (252,),
    include_all_time: bool = True,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_extrema_windows(bars, windows=windows, include_all_time=include_all_time)


def _run_swing_levels(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (20, 60),
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_swing_levels(bars, windows=windows)


def _run_time_in_band(
    bars: Sequence[OHLCVBar],
    lower: float | None = None,
    upper: float | None = None,
    window: int = 60,
    **kwargs: Any,
) -> dict[str, Any]:
    if lower is None or upper is None:
        return {
            "status": "parameters_required",
            "required": ["lower", "upper"],
        }
    return compute_time_in_band(bars, lower=float(lower), upper=float(upper), window=window)


def _run_rsi(
    bars: Sequence[OHLCVBar],
    period: int = 14,
    method: str = "wilder",
    divergence_lookback: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_rsi(bars, period=period, method=method, divergence_lookback=divergence_lookback)


def _run_atr(
    bars: Sequence[OHLCVBar],
    period: int = 14,
    regime_window: int = 252,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_atr_regime(bars, period=period, regime_window=regime_window)


def _run_realized_vol(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (20, 60),
    annualization: int = 252,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_realized_vol(bars, windows=windows, annualization=annualization)


def _run_bollinger(
    bars: Sequence[OHLCVBar],
    period: int = 20,
    num_std: float = 2.0,
    bandwidth_window: int = 252,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_bollinger(bars, period=period, num_std=num_std, bandwidth_window=bandwidth_window)


def _run_macd(
    bars: Sequence[OHLCVBar],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
    hist_slope_bars: int = 3,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_macd(bars, fast=fast, slow=slow, signal=signal, hist_slope_bars=hist_slope_bars)


def _run_adx(
    bars: Sequence[OHLCVBar],
    period: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_adx(bars, period=period)


def _run_compression_ratio(
    bars: Sequence[OHLCVBar],
    windows: Sequence[int] = (30, 60),
    atr_period: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_compression_ratio(bars, windows=windows, atr_period=atr_period)


def _run_candle_anatomy(
    bars: Sequence[OHLCVBar],
    atr_period: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_candle_anatomy(bars, atr_period=atr_period)


def _run_inside_bars(
    bars: Sequence[OHLCVBar],
    lookback: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_inside_bars(bars, lookback=lookback)


def _run_narrow_range(
    bars: Sequence[OHLCVBar],
    nr_windows: Sequence[int] = (4, 7),
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_narrow_range(bars, nr_windows=nr_windows)


def _run_price_streaks(bars: Sequence[OHLCVBar], **kwargs: Any) -> dict[str, Any]:
    return compute_price_streaks(bars)


def _run_volume_guards(
    bars: Sequence[OHLCVBar],
    symbol: str | None = None,
    window: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_volume_guards(bars, symbol=symbol, window=window)


def _run_volume_ratio(
    bars: Sequence[OHLCVBar],
    baseline_period: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_volume_ratio(bars, baseline_period=baseline_period)


def _run_volume_zscore(
    bars: Sequence[OHLCVBar],
    window: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_volume_zscore(bars, window=window)


def _run_turnover(
    bars: Sequence[OHLCVBar],
    window: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_turnover(bars, window=window)


def _run_up_down_volume_ratio(
    bars: Sequence[OHLCVBar],
    window: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_up_down_volume_ratio(bars, window=window)


def _run_obv_slope(
    bars: Sequence[OHLCVBar],
    window: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_obv_and_price_slope(bars, window=window)


def _run_rolling_vwap(
    bars: Sequence[OHLCVBar],
    window: int = 20,
    atr_period: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_rolling_vwap(bars, window=window, atr_period=atr_period)


def _run_avwap(
    bars: Sequence[OHLCVBar],
    anchor_date: str | date | datetime | None = None,
    atr_period: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_avwap(bars, anchor_date=anchor_date, atr_period=atr_period)


def _run_vap_poc(
    bars: Sequence[OHLCVBar],
    window: int = 60,
    bins: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_vap_poc(bars, window=window, bins=bins)


def _run_amihud_illiquidity(
    bars: Sequence[OHLCVBar],
    window: int = 20,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_amihud_illiquidity(bars, window=window)


def _run_absorption_ratio(
    bars: Sequence[OHLCVBar],
    baseline_period: int = 20,
    atr_period: int = 14,
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_absorption_ratio(bars, baseline_period=baseline_period, atr_period=atr_period)


def _run_relative_strength(
    bars: Sequence[OHLCVBar],
    benchmark_bars: Sequence[OHLCVBar] | None = None,
    windows: Sequence[int] = (5, 20, 60, 252),
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_relative_strength(bars, benchmark_bars=benchmark_bars, windows=windows)


def _run_rolling_correlation(
    bars: Sequence[OHLCVBar],
    series_map: dict[str, Sequence[OHLCVBar]] | None = None,
    window: int = 60,
    method: str = "pearson",
    **kwargs: Any,
) -> dict[str, Any]:
    return compute_rolling_correlation(series_map=series_map, window=window, method=method)


METRICS_REGISTRY: dict[str, MetricSpec] = {
    spec.metric_id: spec
    for spec in (
        MetricSpec(
            metric_id="price_summary",
            group="price_trend",
            description="Latest OHLCV bar snapshot, previous close, and 1-bar change points/%.",
            params_schema={},
            outputs=("latest_close", "latest_open", "latest_high", "latest_low", "latest_volume", "latest_timestamp", "prev_close", "change_points", "change_pct", "bar_count"),
            method_version="price-summary-v1",
            runner=_run_price_summary,
        ),
        MetricSpec(
            metric_id="returns",
            group="price_trend",
            description="Close-to-close percentage returns over trailing bar windows.",
            params_schema={"windows": {"type": "list[int]", "default": [1, 5, 20, 60]}},
            outputs=("returns_pct",),
            method_version="close-returns-v1",
            runner=_run_returns,
        ),
        MetricSpec(
            metric_id="sma",
            group="price_trend",
            description="Simple Moving Averages with % distance from close, slope %, and ATR extension (C-SMA)/ATR.",
            params_schema={
                "periods": {"type": "list[int]", "default": [20, 50, 200]},
                "slope_lookback": {"type": "int", "default": 5},
                "atr_period": {"type": "int", "default": 14},
            },
            outputs=("periods", "value", "distance_pct", "slope_pct", "atr_extension"),
            method_version="sma-metrics-v1",
            runner=_run_sma,
        ),
        MetricSpec(
            metric_id="ema",
            group="price_trend",
            description="Exponential Moving Averages with % distance from close and fast/slow crossover age in bars.",
            params_schema={
                "periods": {"type": "list[int]", "default": [9, 21, 50, 200]},
                "cross_pair": {"type": "list[int]", "default": [9, 21]},
            },
            outputs=("periods", "cross_state", "crossover_age_bars", "cross_direction", "cross_spread_pct"),
            method_version="ema-metrics-v1",
            runner=_run_ema,
        ),
        MetricSpec(
            metric_id="ma_alignment",
            group="price_trend",
            description="Factual ordering relations across fast, mid, and slow moving averages.",
            params_schema={
                "fast": {"type": "int", "default": 20},
                "mid": {"type": "int", "default": 50},
                "slow": {"type": "int", "default": 200},
                "ma_type": {"type": "str", "default": "sma", "enum": ["sma", "ema"]},
            },
            outputs=("alignment", "values", "close_gt_fast", "close_gt_mid", "close_gt_slow", "fast_gt_mid", "mid_gt_slow"),
            method_version="ma-alignment-v1",
            runner=_run_ma_alignment,
        ),
        MetricSpec(
            metric_id="range_percentiles",
            group="price_trend",
            description="Close position [0..100] within trailing high-low ranges; null when bars < window or high == low.",
            params_schema={"windows": {"type": "list[int]", "default": [20, 60, 252]}},
            outputs=("percentiles",),
            method_version="range-percentiles-v2",
            runner=_run_range_percentiles,
        ),
        MetricSpec(
            metric_id="extrema_windows",
            group="price_trend",
            description="High/low extrema, dates, and distances over trailing windows and optional all-time history.",
            params_schema={
                "windows": {"type": "list[int]", "default": [252]},
                "include_all_time": {"type": "bool", "default": True},
            },
            outputs=("windows", "all_time"),
            method_version="extrema-windows-v1",
            runner=_run_extrema_windows,
        ),
        MetricSpec(
            metric_id="swing_levels",
            group="price_trend",
            description="Swing highs, swing lows, midpoints, and range span % across trailing windows.",
            params_schema={"windows": {"type": "list[int]", "default": [20, 60]}},
            outputs=("windows",),
            method_version="swing-levels-v1",
            runner=_run_swing_levels,
        ),
        MetricSpec(
            metric_id="time_in_band",
            group="price_trend",
            description="Bar counts and percentages inside, intersecting, below, or above a user-specified [lower, upper] band.",
            params_schema={
                "lower": {"type": "float", "default": None, "required_when_invoked": True},
                "upper": {"type": "float", "default": None, "required_when_invoked": True},
                "window": {"type": "int", "default": 60},
            },
            outputs=("bars_in_band_close", "pct_bars_in_band_close", "bars_intersecting_band", "pct_bars_intersecting_band", "bars_below_band_close", "bars_above_band_close"),
            method_version="time-in-band-v1",
            runner=_run_time_in_band,
        ),
        MetricSpec(
            metric_id="rsi",
            group="momentum_volatility",
            description="Wilder or SMA Relative Strength Index and factual price-vs-RSI window divergence booleans.",
            params_schema={
                "period": {"type": "int", "default": 14},
                "method": {"type": "str", "default": "wilder", "enum": ["wilder", "sma"]},
                "divergence_lookback": {"type": "int", "default": 14},
            },
            outputs=("rsi", "price_higher_high_rsi_lower_high", "price_lower_low_rsi_higher_low", "rsi_min_lookback", "rsi_max_lookback"),
            method_version="rsi-v1",
            runner=_run_rsi,
        ),
        MetricSpec(
            metric_id="atr",
            group="momentum_volatility",
            description="Wilder ATR, ATR % of close, and empirical percentile rank within trailing regime window.",
            params_schema={
                "period": {"type": "int", "default": 14},
                "regime_window": {"type": "int", "default": 252},
            },
            outputs=("atr", "atr_percent", "atr_pct_rank", "atr_pct_sample_count"),
            method_version="atr-regime-v1",
            runner=_run_atr,
        ),
        MetricSpec(
            metric_id="realized_vol",
            group="momentum_volatility",
            description="Annualized and daily sample standard deviation of log returns (%).",
            params_schema={
                "windows": {"type": "list[int]", "default": [20, 60]},
                "annualization": {"type": "int", "default": 252},
            },
            outputs=("annualized_vol_pct", "daily_vol_pct"),
            method_version="realized-vol-v1",
            runner=_run_realized_vol,
        ),
        MetricSpec(
            metric_id="bollinger",
            group="momentum_volatility",
            description="Bollinger Bands (upper, mid, lower), %B, bandwidth, and trailing bandwidth percentile.",
            params_schema={
                "period": {"type": "int", "default": 20},
                "num_std": {"type": "float", "default": 2.0},
                "bandwidth_window": {"type": "int", "default": 252},
            },
            outputs=("upper", "mid", "lower", "pct_b", "bandwidth", "bandwidth_pct", "bandwidth_percentile"),
            method_version="bollinger-v1",
            runner=_run_bollinger,
        ),
        MetricSpec(
            metric_id="macd",
            group="momentum_volatility",
            description="MACD line, EMA signal line, histogram, histogram slope, and crossover age.",
            params_schema={
                "fast": {"type": "int", "default": 12},
                "slow": {"type": "int", "default": 26},
                "signal": {"type": "int", "default": 9},
                "hist_slope_bars": {"type": "int", "default": 3},
            },
            outputs=("macd_line", "signal_line", "histogram", "histogram_slope", "cross_state", "crossover_age_bars"),
            method_version="macd-v1",
            runner=_run_macd,
        ),
        MetricSpec(
            metric_id="adx",
            group="momentum_volatility",
            description="Wilder Average Directional Index (ADX), +DI, -DI, and DI spread.",
            params_schema={"period": {"type": "int", "default": 14}},
            outputs=("adx", "plus_di", "minus_di", "di_spread"),
            method_version="adx-wilder-v1",
            runner=_run_adx,
        ),
        MetricSpec(
            metric_id="compression_ratio",
            group="momentum_volatility",
            description="Window price range width %, range-to-ATR ratio, and ATR percentage change.",
            params_schema={
                "windows": {"type": "list[int]", "default": [30, 60]},
                "atr_period": {"type": "int", "default": 14},
            },
            outputs=("windows",),
            method_version="compression-ratio-v1",
            runner=_run_compression_ratio,
        ),
        MetricSpec(
            metric_id="candle_anatomy",
            group="candles_compression",
            description="Latest bar body/wick/close-location ratios, wick asymmetry, gap %, gap_filled, and TR/ATR_{t-1}.",
            params_schema={"atr_period": {"type": "int", "default": 14}},
            outputs=("body", "upper_wick", "lower_wick", "range", "body_ratio", "upper_wick_ratio", "lower_wick_ratio", "close_location", "wick_asymmetry", "gap_pct", "gap_filled", "range_atr_ratio"),
            method_version="candle-anatomy-v2",
            runner=_run_candle_anatomy,
        ),
        MetricSpec(
            metric_id="inside_bars",
            group="candles_compression",
            description="Latest inside-bar flag and inside-bar count over trailing lookback.",
            params_schema={"lookback": {"type": "int", "default": 20}},
            outputs=("inside_bar_latest", "inside_bar_count"),
            method_version="inside-bars-v1",
            runner=_run_inside_bars,
        ),
        MetricSpec(
            metric_id="narrow_range",
            group="candles_compression",
            description="Narrow Range compression flags (e.g. NR4, NR7) over trailing bar windows.",
            params_schema={"nr_windows": {"type": "list[int]", "default": [4, 7]}},
            outputs=("flags", "nr4", "nr7"),
            method_version="narrow-range-v1",
            runner=_run_narrow_range,
        ),
        MetricSpec(
            metric_id="price_streaks",
            group="candles_compression",
            description="Consecutive bar streaks ending at latest bar: HH+HL, LH+LL, up-close, down-close.",
            params_schema={},
            outputs=("hh_hl_streak", "lh_ll_streak", "up_close_streak", "down_close_streak"),
            method_version="price-streaks-v1",
            runner=_run_price_streaks,
        ),
        MetricSpec(
            metric_id="volume_guards",
            group="activity_volume",
            description="Zero-volume bar counts, volume presence flag, and .BO/flat-NAV detection.",
            params_schema={"window": {"type": "int", "default": 20}},
            outputs=("has_volume_data", "is_nav_instrument", "zero_volume_bar_count", "zero_volume_bar_count_window"),
            method_version="volume-guards-v1",
            runner=_run_volume_guards,
        ),
        MetricSpec(
            metric_id="volume_ratio",
            group="activity_volume",
            description="Latest volume divided by trailing prior mean [-baseline_period-1:-1]; null when baseline is zero.",
            params_schema={"baseline_period": {"type": "int", "default": 20}},
            outputs=("volume_ratio", "latest_volume", "baseline_mean_volume"),
            method_version="volume-ratio-v2",
            runner=_run_volume_ratio,
        ),
        MetricSpec(
            metric_id="volume_zscore",
            group="activity_volume",
            description="Sample z-score of latest volume relative to trailing prior baseline window.",
            params_schema={"window": {"type": "int", "default": 20}},
            outputs=("volume_zscore",),
            method_version="volume-zscore-v1",
            runner=_run_volume_zscore,
        ),
        MetricSpec(
            metric_id="turnover",
            group="activity_volume",
            description="Latest close*volume turnover and trailing median turnover.",
            params_schema={"window": {"type": "int", "default": 20}},
            outputs=("latest_turnover", "median_turnover"),
            method_version="turnover-v1",
            runner=_run_turnover,
        ),
        MetricSpec(
            metric_id="up_down_volume_ratio",
            group="activity_volume",
            description="Ratio of sum of volume on up-close bars to down-close bars over trailing window.",
            params_schema={"window": {"type": "int", "default": 20}},
            outputs=("up_down_volume_ratio", "up_volume", "down_volume"),
            method_version="up-down-volume-v1",
            runner=_run_up_down_volume_ratio,
        ),
        MetricSpec(
            metric_id="obv_slope",
            group="activity_volume",
            description="OLS linear regression slopes of On-Balance Volume (raw & mean-volume normalized) and close price.",
            params_schema={"window": {"type": "int", "default": 20}},
            outputs=("obv_slope", "obv_slope_normalized", "price_slope", "price_slope_pct"),
            method_version="obv-slope-v1",
            runner=_run_obv_slope,
        ),
        MetricSpec(
            metric_id="rolling_vwap",
            group="activity_volume",
            description="Rolling typical-price VWAP over trailing window with % and ATR distances.",
            params_schema={
                "window": {"type": "int", "default": 20},
                "atr_period": {"type": "int", "default": 14},
            },
            outputs=("rolling_vwap", "distance_pct", "distance_atr"),
            method_version="rolling-vwap-v1",
            runner=_run_rolling_vwap,
        ),
        MetricSpec(
            metric_id="avwap",
            group="activity_volume",
            description="Anchored VWAP from anchor_date (or earliest bar if None) with % and ATR distances.",
            params_schema={
                "anchor_date": {"type": "str | None", "default": None},
                "atr_period": {"type": "int", "default": 14},
            },
            outputs=("avwap", "anchor_date_used", "distance_pct", "distance_atr"),
            method_version="avwap-v1",
            runner=_run_avwap,
        ),
        MetricSpec(
            metric_id="vap_poc",
            group="activity_volume",
            description="Volume-at-Price Point of Control (POC), HVN levels, LVN levels, and 70% value area.",
            params_schema={
                "window": {"type": "int", "default": 60},
                "bins": {"type": "int", "default": 20},
            },
            outputs=("poc_price", "hvn_levels", "lvn_levels", "value_area_low", "value_area_high"),
            method_version="vap-poc-v1",
            runner=_run_vap_poc,
        ),
        MetricSpec(
            metric_id="amihud_illiquidity",
            group="activity_volume",
            description="Amihud activity-price-impact proxy: mean(|daily_return| / turnover) over trailing window.",
            params_schema={"window": {"type": "int", "default": 20}},
            outputs=("amihud_raw", "amihud_per_million"),
            method_version="amihud-v1",
            runner=_run_amihud_illiquidity,
        ),
        MetricSpec(
            metric_id="absorption_ratio",
            group="activity_volume",
            description="Volume expansion ratio divided by range expansion ratio (TR_t / ATR_{t-1}).",
            params_schema={
                "baseline_period": {"type": "int", "default": 20},
                "atr_period": {"type": "int", "default": 14},
            },
            outputs=("absorption_ratio", "volume_ratio", "range_atr_ratio"),
            method_version="absorption-ratio-v1",
            runner=_run_absorption_ratio,
        ),
        MetricSpec(
            metric_id="relative_strength",
            group="relative_cross_asset",
            description="Asset return vs benchmark return, excess return %, and relative ratio return % over aligned dates.",
            params_schema={"windows": {"type": "list[int]", "default": [5, 20, 60, 252]}},
            outputs=("windows", "aligned_bars"),
            method_version="relative-strength-v1",
            runner=_run_relative_strength,
        ),
        MetricSpec(
            metric_id="rolling_correlation",
            group="relative_cross_asset",
            description="Pairwise Pearson return correlation matrix over trailing aligned window.",
            params_schema={
                "window": {"type": "int", "default": 60},
                "method": {"type": "str", "default": "pearson"},
            },
            outputs=("matrix", "window", "aligned_return_count"),
            method_version="rolling-correlation-v1",
            runner=_run_rolling_correlation,
        ),
    )
}


def describe_metrics_registry(
    group: str | None = None,
    metric: str | None = None,
) -> dict[str, Any]:
    """Return discoverable metadata, parameter schemas, defaults, and output fields."""
    if group is not None and group not in GROUP_DESCRIPTIONS:
        raise ValueError(f"unknown metric group: {group!r}")
    if metric is not None and metric not in METRICS_REGISTRY:
        raise ValueError(f"unknown metric id: {metric!r}")

    selected_specs = [
        spec
        for spec in METRICS_REGISTRY.values()
        if (group is None or spec.group == group)
        and (metric is None or spec.metric_id == metric)
    ]

    groups_payload: dict[str, Any] = {}
    for g_id, desc in GROUP_DESCRIPTIONS.items():
        if group is not None and g_id != group:
            continue
        g_metrics = [s.metric_id for s in selected_specs if s.group == g_id]
        if metric is not None and not g_metrics:
            continue
        groups_payload[g_id] = {
            "description": desc,
            "metrics": g_metrics,
        }

    metrics_payload = {
        spec.metric_id: {
            "group": spec.group,
            "description": spec.description,
            "params": spec.params_schema,
            "outputs": list(spec.outputs),
            "method_version": spec.method_version,
        }
        for spec in selected_specs
    }

    return {
        "default_groups": list(DEFAULT_GROUPS),
        "groups": groups_payload,
        "metrics": metrics_payload,
    }


def _filter_bars_as_of(
    bars: Sequence[OHLCVBar],
    as_of: str | date | datetime | None,
) -> list[OHLCVBar]:
    if as_of is None:
        return list(bars)
    if isinstance(as_of, datetime):
        if as_of.tzinfo is not None:
            return [b for b in bars if b.timestamp <= as_of]
        cutoff_date = as_of.date()
        return [b for b in bars if b.timestamp.date() <= cutoff_date]
    if isinstance(as_of, date):
        return [b for b in bars if b.timestamp.date() <= as_of]
    raw = str(as_of).strip()
    if "T" in raw or " " in raw:
        parsed_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed_dt.tzinfo is not None:
            return [b for b in bars if b.timestamp <= parsed_dt]
        return [b for b in bars if b.timestamp.date() <= parsed_dt.date()]
    parsed_d = date.fromisoformat(raw[:10])
    return [b for b in bars if b.timestamp.date() <= parsed_d]


def _compact_metric_output(metric_id: str, output: dict[str, Any]) -> dict[str, Any]:
    """Strip redundant parameter echoes and verbose unavailable boilerplate in compact mode."""
    drop_keys = {"params", "windows", "atr_period", "slope_lookback", "divergence_lookback", "annualization", "bandwidth_window"}
    cleaned: dict[str, Any] = {}
    for k, v in output.items():
        if k == "unavailable_reason" and v is None:
            continue
        if k == "undefined_reason" and v is None:
            continue
        if k in drop_keys and isinstance(v, (int, float, list, dict)) and metric_id not in ("returns", "range_percentiles", "extrema_windows", "swing_levels", "compression_ratio", "relative_strength"):
            continue
        cleaned[k] = v
    return cleaned


def execute_metric_query(
    bars: Sequence[OHLCVBar],
    groups: str | Sequence[str] | None = None,
    metrics: str | Sequence[str] | None = None,
    params: dict[str, dict[str, Any]] | None = None,
    as_of: str | date | datetime | None = None,
    detail_level: str = "compact",
    benchmark_bars: Sequence[OHLCVBar] | None = None,
    symbol: str | None = None,
    series_map: dict[str, Sequence[OHLCVBar]] | None = None,
) -> dict[str, Any]:
    """Execute composable groups and/or individual metrics with per-metric parameters."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if detail_level not in ("compact", "standard", "full"):
        raise ValueError("detail_level must be 'compact', 'standard', or 'full'")

    filtered_bars = _filter_bars_as_of(bars, as_of)
    if not filtered_bars:
        raise ValueError("no bars remain on or before as_of cutoff")

    filtered_bench = _filter_bars_as_of(benchmark_bars, as_of) if benchmark_bars else None
    filtered_series_map = (
        {sym: _filter_bars_as_of(s_bars, as_of) for sym, s_bars in series_map.items()}
        if series_map
        else None
    )

    if isinstance(groups, str):
        group_list = list(GROUP_DESCRIPTIONS.keys()) if groups == "all" else [groups]
    elif groups is not None:
        group_list = list(groups)
    else:
        group_list = []

    for g in group_list:
        if g not in GROUP_DESCRIPTIONS:
            raise ValueError(f"unknown metric group: {g!r}")

    if isinstance(metrics, str):
        metric_list = [metrics]
    elif metrics is not None:
        metric_list = list(metrics)
    else:
        metric_list = []

    for m in metric_list:
        if m not in METRICS_REGISTRY:
            raise ValueError(f"unknown metric id: {m!r}")

    if not group_list and not metric_list:
        group_list = list(DEFAULT_GROUPS)
        if filtered_bench is not None or filtered_series_map is not None:
            group_list.append("relative_cross_asset")

    selected_ids: list[str] = []
    seen: set[str] = set()
    for spec in METRICS_REGISTRY.values():
        if spec.group in group_list and spec.metric_id not in seen:
            # time_in_band requires lower/upper; skip in group-only sweep unless bounds provided
            if spec.metric_id == "time_in_band" and spec.metric_id not in metric_list:
                tib_params = (params or {}).get("time_in_band", {})
                if tib_params.get("lower") is None or tib_params.get("upper") is None:
                    continue
            if spec.metric_id == "relative_strength" and spec.metric_id not in metric_list and filtered_bench is None:
                continue
            if spec.metric_id == "rolling_correlation" and spec.metric_id not in metric_list and filtered_series_map is None:
                continue
            selected_ids.append(spec.metric_id)
            seen.add(spec.metric_id)

    for m_id in metric_list:
        if m_id not in seen:
            selected_ids.append(m_id)
            seen.add(m_id)

    params_map = params or {}
    results: dict[str, Any] = {}
    methods: list[str] = []
    limitations: list[str] = []

    guards = compute_volume_guards(filtered_bars, symbol=symbol)
    if guards["is_nav_instrument"]:
        limitations.append("nav_or_zero_volume_series: volume-derived activity proxies and intrabar range ratios are null.")
    elif not guards["has_volume_data"]:
        limitations.append("zero_volume_series: volume-derived activity proxies are null.")

    for m_id in selected_ids:
        spec = METRICS_REGISTRY[m_id]
        m_params = dict(params_map.get(m_id, {}))
        raw_out = spec.runner(
            filtered_bars,
            benchmark_bars=filtered_bench,
            symbol=symbol,
            series_map=filtered_series_map,
            **m_params,
        )
        results[m_id] = _compact_metric_output(m_id, raw_out) if detail_level == "compact" else raw_out
        methods.append(spec.method_version)

    payload: dict[str, Any] = {
        "symbol": symbol,
        "as_of": filtered_bars[-1].timestamp.isoformat(),
        "bars_evaluated": len(filtered_bars),
        "detail_level": detail_level,
        "metrics": results,
    }
    if detail_level == "full":
        payload["groups_evaluated"] = group_list
        payload["methods"] = sorted(set(methods))
    if limitations or detail_level == "full":
        if not limitations:
            limitations.append("Volume ratios measure OHLCV activity/turnover proxies rather than order-book liquidity.")
        payload["limitations"] = limitations
    return payload
