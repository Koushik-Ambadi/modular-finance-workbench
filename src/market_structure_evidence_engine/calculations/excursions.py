"""De-clustered conditional excursion (MFE/MAE) distributions and first-hit race calculations."""

from __future__ import annotations

from collections.abc import Sequence
from statistics import median
from typing import Any

from ..models import OHLCVBar
from .atr import wilder_atr
from .indicators import _sma_series, rsi_series


def _quantile(sorted_vals: Sequence[float], pct: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def _summarize_distribution(
    values: Sequence[float],
    percentiles: Sequence[int],
) -> dict[str, float | None]:
    if not values:
        return {f"p{p}": None for p in percentiles}
    s = sorted(values)
    return {f"p{p}": _quantile(s, float(p)) for p in percentiles}


def _evaluate_condition_mask(
    bars: Sequence[OHLCVBar],
    condition: str | None,
    threshold: float | None,
    condition_params: dict[str, Any],
    atr_series: Sequence[float | None],
) -> tuple[list[bool], list[bool]]:
    n = len(bars)
    eligible = [False] * n
    triggered = [False] * n

    if condition is None or condition == "unconditional":
        for i in range(n):
            eligible[i] = True
            triggered[i] = True
        return eligible, triggered

    if threshold is None:
        raise ValueError(f"threshold is required for condition {condition!r}")

    if condition in ("rsi_gte", "rsi_lte"):
        rsi_period = int(condition_params.get("rsi_period", 14))
        rsi_method = str(condition_params.get("rsi_method", "wilder"))
        series = rsi_series(bars, period=rsi_period, method=rsi_method)
        for i, val in enumerate(series):
            if val is not None:
                eligible[i] = True
                triggered[i] = (val >= threshold) if condition == "rsi_gte" else (val <= threshold)
        return eligible, triggered

    if condition in ("ret_n_gte", "ret_n_lte"):
        window = int(condition_params.get("window", 5))
        if window < 1:
            raise ValueError("ret_n window must be at least 1")
        for i in range(window, n):
            prev_c = float(bars[i - window].close)
            if prev_c > 0.0:
                ret_pct = ((float(bars[i].close) / prev_c) - 1.0) * 100.0
                eligible[i] = True
                triggered[i] = (ret_pct >= threshold) if condition == "ret_n_gte" else (ret_pct <= threshold)
        return eligible, triggered

    if condition in ("dist_sma_atr_gte", "dist_sma_atr_lte"):
        sma_period = int(condition_params.get("sma_period", 20))
        closes = [float(b.close) for b in bars]
        sma_vals = _sma_series(closes, sma_period)
        for i in range(1, n):
            sma_i = sma_vals[i]
            pre_atr = atr_series[i - 1]
            if sma_i is not None and pre_atr is not None and pre_atr > 0.0:
                dist_atr = (closes[i] - sma_i) / pre_atr
                eligible[i] = True
                triggered[i] = (dist_atr >= threshold) if condition == "dist_sma_atr_gte" else (dist_atr <= threshold)
        return eligible, triggered

    if condition in ("dist_sma_pct_gte", "dist_sma_pct_lte"):
        sma_period = int(condition_params.get("sma_period", 20))
        closes = [float(b.close) for b in bars]
        sma_vals = _sma_series(closes, sma_period)
        for i in range(n):
            sma_i = sma_vals[i]
            if sma_i is not None and sma_i > 0.0:
                dist_pct = ((closes[i] / sma_i) - 1.0) * 100.0
                eligible[i] = True
                triggered[i] = (dist_pct >= threshold) if condition == "dist_sma_pct_gte" else (dist_pct <= threshold)
        return eligible, triggered

    raise ValueError(f"unsupported excursion condition: {condition!r}")


def compute_conditional_excursion_distribution(
    bars: Sequence[OHLCVBar],
    condition: str | None = None,
    threshold: float | None = None,
    condition_params: dict[str, Any] | None = None,
    min_gap_bars: int = 10,
    horizons: Sequence[int] = (5, 10, 20),
    percentiles: Sequence[int] = (25, 50, 75),
    mfe_thresholds_pct: Sequence[float] = (3.0, 5.0),
    mae_thresholds_pct: Sequence[float] = (-2.0, -3.0),
    atr_period: int = 14,
    race: dict[str, Any] | None = None,
    symbol: str | None = None,
) -> dict[str, Any]:
    """Compute de-clustered conditional MFE/MAE distributions and optional first-hit race."""
    if not bars:
        raise ValueError("bars sequence must not be empty")
    if min_gap_bars < 1:
        raise ValueError("min_gap_bars must be at least 1")
    if any(h < 1 for h in horizons):
        raise ValueError("horizons entries must be at least 1")
    if any(p < 0 or p > 100 for p in percentiles):
        raise ValueError("percentiles must be in [0, 100]")

    c_params = condition_params or {}
    atr_series = wilder_atr(bars, atr_period)
    eligible, triggered = _evaluate_condition_mask(
        bars=bars,
        condition=condition,
        threshold=threshold,
        condition_params=c_params,
        atr_series=atr_series,
    )

    eligible_count = sum(1 for flag in eligible if flag)
    raw_signal_count = sum(1 for flag in triggered if flag)

    event_indices: list[int] = []
    last_idx: int | None = None
    for i, flag in enumerate(triggered):
        if flag and (last_idx is None or (i - last_idx) >= min_gap_bars):
            event_indices.append(i)
            last_idx = i

    n = len(bars)
    horizons_out: dict[str, Any] = {}
    for h in horizons:
        mfe_pcts: list[float] = []
        mae_pcts: list[float] = []
        ret_pcts: list[float] = []
        mfe_atrs: list[float] = []
        mae_atrs: list[float] = []
        ret_atrs: list[float] = []
        censored_count = 0

        for i in event_indices:
            if i + h >= n:
                censored_count += 1
                continue
            entry_c = float(bars[i].close)
            if entry_c <= 0.0:
                censored_count += 1
                continue
            max_h = max(float(bars[j].high) for j in range(i + 1, i + h + 1))
            min_l = min(float(bars[j].low) for j in range(i + 1, i + h + 1))
            end_c = float(bars[i + h].close)

            mfe_pcts.append(((max_h / entry_c) - 1.0) * 100.0)
            mae_pcts.append(((min_l / entry_c) - 1.0) * 100.0)
            ret_pcts.append(((end_c / entry_c) - 1.0) * 100.0)

            pre_atr = atr_series[i - 1] if i > 0 else None
            if pre_atr is not None and pre_atr > 0.0:
                mfe_atrs.append((max_h - entry_c) / pre_atr)
                mae_atrs.append((min_l - entry_c) / pre_atr)
                ret_atrs.append((end_c - entry_c) / pre_atr)

        complete_count = len(mfe_pcts)
        mfe_hits = {
            str(thr): (sum(1 for v in mfe_pcts if v >= thr) / complete_count) if complete_count > 0 else None
            for thr in mfe_thresholds_pct
        }
        mae_hits = {
            str(thr): (sum(1 for v in mae_pcts if v <= thr) / complete_count) if complete_count > 0 else None
            for thr in mae_thresholds_pct
        }

        horizons_out[str(h)] = {
            "complete_count": complete_count,
            "censored_count": censored_count,
            "mfe_pct": _summarize_distribution(mfe_pcts, percentiles),
            "mae_pct": _summarize_distribution(mae_pcts, percentiles),
            "close_return_pct": _summarize_distribution(ret_pcts, percentiles),
            "mfe_atr": _summarize_distribution(mfe_atrs, percentiles),
            "mae_atr": _summarize_distribution(mae_atrs, percentiles),
            "close_return_atr": _summarize_distribution(ret_atrs, percentiles),
            "mfe_threshold_hit_rates": mfe_hits,
            "mae_threshold_hit_rates": mae_hits,
        }

    # First-hit race
    race_result: dict[str, Any] | None = None
    if race is not None:
        race_horizon = int(race.get("horizon", 20))
        target_pct = float(race.get("target_pct", 3.0))
        pullback_sma = race.get("pullback_sma", 20)
        stop_pct = race.get("stop_pct", None)
        if race_horizon < 1:
            raise ValueError("race horizon must be at least 1")

        sma_series: list[float | None] | None = None
        if pullback_sma is not None:
            closes = [float(b.close) for b in bars]
            sma_series = _sma_series(closes, int(pullback_sma))

        target_first = 0
        pullback_first = 0
        same_bar_both = 0
        neither = 0
        race_censored = 0
        bars_to_target: list[int] = []
        bars_to_pullback: list[int] = []

        for i in event_indices:
            if i + race_horizon >= n:
                race_censored += 1
                continue
            entry_c = float(bars[i].close)
            target_level = entry_c * (1.0 + target_pct / 100.0)
            stop_level = entry_c * (1.0 - abs(float(stop_pct)) / 100.0) if stop_pct is not None else None

            outcome: str | None = None
            for offset in range(1, race_horizon + 1):
                j = i + offset
                bar_j = bars[j]
                hit_t = float(bar_j.high) >= target_level
                hit_sma = (
                    sma_series is not None
                    and sma_series[j] is not None
                    and float(bar_j.low) <= float(sma_series[j])  # type: ignore[arg-type]
                )
                hit_stop = stop_level is not None and float(bar_j.low) <= stop_level
                hit_p = hit_sma or hit_stop

                if hit_t and hit_p:
                    same_bar_both += 1
                    bars_to_target.append(offset)
                    bars_to_pullback.append(offset)
                    outcome = "same_bar_both"
                    break
                if hit_t:
                    target_first += 1
                    bars_to_target.append(offset)
                    outcome = "target_first"
                    break
                if hit_p:
                    pullback_first += 1
                    bars_to_pullback.append(offset)
                    outcome = "pullback_first"
                    break
            if outcome is None:
                neither += 1

        evaluated = target_first + pullback_first + same_bar_both + neither
        race_result = {
            "horizon": race_horizon,
            "target_pct": target_pct,
            "pullback_sma": pullback_sma,
            "stop_pct": stop_pct,
            "evaluated_count": evaluated,
            "censored_count": race_censored,
            "target_first_count": target_first,
            "target_first_rate": (target_first / evaluated) if evaluated > 0 else None,
            "pullback_first_count": pullback_first,
            "pullback_first_rate": (pullback_first / evaluated) if evaluated > 0 else None,
            "same_bar_both_count": same_bar_both,
            "same_bar_both_rate": (same_bar_both / evaluated) if evaluated > 0 else None,
            "neither_count": neither,
            "neither_rate": (neither / evaluated) if evaluated > 0 else None,
            "median_bars_to_target": float(median(bars_to_target)) if bars_to_target else None,
            "median_bars_to_pullback": float(median(bars_to_pullback)) if bars_to_pullback else None,
        }

    return {
        "symbol": symbol,
        "condition": condition or "unconditional",
        "threshold": threshold,
        "min_gap_bars": min_gap_bars,
        "total_bars": n,
        "eligible_bars": eligible_count,
        "raw_signal_count": raw_signal_count,
        "base_rate_pct": (raw_signal_count / eligible_count) * 100.0 if eligible_count > 0 else None,
        "episode_count": len(event_indices),
        "event_dates": [bars[i].timestamp.date().isoformat() for i in event_indices],
        "horizons": horizons_out,
        "first_hit_race": race_result,
        "methods": ["conditional-excursion-mfe-mae-v1"],
        "limitations": [
            "Empirical conditional distributions reflect historical sample frequencies and are not forward probabilities.",
            "Trailing episodes lacking full forward horizon bars are counted in censored_count.",
        ],
    }
