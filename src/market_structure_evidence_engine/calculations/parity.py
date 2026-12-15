"""Cross-market commodity landed parity, GSR, ETF parity, FX cushion, and peak-sync drawdown math."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date
from statistics import median
from typing import Any

from ..models import OHLCVBar


def _bar_date_map(bars: Sequence[OHLCVBar]) -> dict[date, OHLCVBar]:
    return {b.timestamp.date(): b for b in bars}


def _drawdown_window_stats(
    dates: Sequence[date],
    closes: Sequence[float],
    highs: Sequence[float],
    gold_peak_date: date | None,
) -> dict[str, Any]:
    if not dates:
        return {
            "window_bars": 0,
            "own_peak_high": None,
            "own_peak_date": None,
            "own_peak_drawdown_pct": None,
            "peak_synchronized_drawdown_pct": None,
        }
    latest_c = closes[-1]
    peak_idx = max(range(len(highs)), key=lambda i: highs[i])
    own_peak = highs[peak_idx]
    own_peak_date = dates[peak_idx].isoformat()
    own_dd = ((latest_c - own_peak) / own_peak) * 100.0 if own_peak > 0.0 else None

    sync_dd: float | None = None
    if gold_peak_date is not None and gold_peak_date in dates:
        sync_idx = dates.index(gold_peak_date)
        ref_val = closes[sync_idx]
        if ref_val > 0.0:
            sync_dd = ((latest_c - ref_val) / ref_val) * 100.0

    return {
        "window_bars": len(dates),
        "own_peak_high": own_peak,
        "own_peak_date": own_peak_date,
        "own_peak_drawdown_pct": own_dd,
        "peak_synchronized_drawdown_pct": sync_dd,
    }


def evaluate_cross_market_commodity_parity(
    gold_bars: Sequence[OHLCVBar],
    fx_bars: Sequence[OHLCVBar],
    silver_bars: Sequence[OHLCVBar] | None = None,
    etf_bars_map: dict[str, Sequence[OHLCVBar]] | None = None,
    unit_grams_per_etf: dict[str, float] | None = None,
    troy_oz_grams: float = 31.1034768,
    customs_duty_pct: float = 0.06,
    gst_pct: float = 0.03,
    lookback_bars: int = 252,
    truncated_window_bars: int = 63,
    gsr_window_bars: int = 252,
) -> dict[str, Any]:
    """Compute landed INR commodity parity, GSR, ETF parity spread, FX cushion, and peak-sync drawdowns."""
    if not gold_bars or not fx_bars:
        raise ValueError("gold_bars and fx_bars must not be empty")
    if troy_oz_grams <= 0.0:
        raise ValueError("troy_oz_grams must be positive")
    if lookback_bars < 1 or truncated_window_bars < 1 or gsr_window_bars < 1:
        raise ValueError("window bar counts must be at least 1")

    gold_map = _bar_date_map(gold_bars)
    fx_map = _bar_date_map(fx_bars)
    common_dates = sorted(set(gold_map.keys()) & set(fx_map.keys()))
    if not common_dates:
        raise ValueError("gold_bars and fx_bars share no overlapping dates")

    full_dates = common_dates[-min(len(common_dates), lookback_bars) :]
    duty_gst_mult = (1.0 + customs_duty_pct) * (1.0 + gst_pct)

    gold_closes: list[float] = []
    gold_highs: list[float] = []
    fx_closes: list[float] = []
    landed_10g_closes: list[float] = []
    landed_10g_highs: list[float] = []

    for dt in full_dates:
        gb = gold_map[dt]
        fb = fx_map[dt]
        g_c = float(gb.close)
        g_h = float(gb.high)
        fx_c = float(fb.close)
        gold_closes.append(g_c)
        gold_highs.append(g_h)
        fx_closes.append(fx_c)
        landed_10g_closes.append((g_c / troy_oz_grams) * 10.0 * fx_c * duty_gst_mult)
        landed_10g_highs.append((g_h / troy_oz_grams) * 10.0 * float(fb.high) * duty_gst_mult)

    latest_date = full_dates[-1]
    latest_gold = gold_closes[-1]
    latest_fx = fx_closes[-1]
    latest_landed_10g = landed_10g_closes[-1]
    latest_landed_1g = latest_landed_10g / 10.0

    # Gold peak & FX cushion
    gold_peak_idx = max(range(len(gold_highs)), key=lambda i: gold_highs[i])
    gold_peak_date = full_dates[gold_peak_idx]
    fx_at_gold_peak = fx_closes[gold_peak_idx]
    fx_cushion_pct = ((latest_fx / fx_at_gold_peak) - 1.0) * 100.0 if fx_at_gold_peak > 0.0 else None

    # GSR
    gsr_block: dict[str, Any] | None = None
    silver_map = _bar_date_map(silver_bars) if silver_bars else None
    if silver_map is not None:
        gsr_dates = sorted(set(gold_map.keys()) & set(silver_map.keys()))
        gsr_slice_dates = gsr_dates[-min(len(gsr_dates), gsr_window_bars) :]
        gsr_vals = [
            float(gold_map[dt].close) / float(silver_map[dt].close)
            for dt in gsr_slice_dates
            if float(silver_map[dt].close) > 0.0
        ]
        if gsr_vals:
            cur_gsr = gsr_vals[-1]
            gsr_pct_rank = (
                (sum(1 for v in gsr_vals if v <= cur_gsr) / len(gsr_vals)) * 100.0
                if min(gsr_vals) != max(gsr_vals)
                else None
            )
            gsr_block = {
                "current_gsr": cur_gsr,
                "min_gsr": min(gsr_vals),
                "max_gsr": max(gsr_vals),
                "mean_gsr": sum(gsr_vals) / len(gsr_vals),
                "median_gsr": float(median(gsr_vals)),
                "gsr_percentile_rank": gsr_pct_rank,
                "window_bars": len(gsr_vals),
            }

    # ETF parity & unit ratios
    etf_parity: dict[str, Any] = {}
    etf_pair_ratios: dict[str, Any] = {}
    grams_map = unit_grams_per_etf or {}
    if etf_bars_map:
        etf_maps = {sym: _bar_date_map(b_seq) for sym, b_seq in etf_bars_map.items()}
        for sym, emap in etf_maps.items():
            if not emap:
                continue
            sym_dates = sorted(set(full_dates) & set(emap.keys()))
            if not sym_dates:
                continue
            dt_last = sym_dates[-1]
            etf_close = float(emap[dt_last].close)
            ref_landed_1g = (float(gold_map[dt_last].close) / troy_oz_grams) * float(fx_map[dt_last].close) * duty_gst_mult
            grams = grams_map.get(sym)
            fair_val = (ref_landed_1g * grams) if (grams is not None and grams > 0.0) else None
            prem_disc = ((etf_close - fair_val) / fair_val) * 100.0 if (fair_val is not None and fair_val > 0.0) else None
            etf_parity[sym] = {
                "latest_date": dt_last.isoformat(),
                "latest_close": etf_close,
                "unit_grams": grams,
                "implied_fair_value_inr": fair_val,
                "premium_discount_pct": prem_disc,
            }

        etf_syms = list(etf_maps.keys())
        for i in range(len(etf_syms)):
            for j in range(i + 1, len(etf_syms)):
                s1, s2 = etf_syms[i], etf_syms[j]
                pair_dates = sorted(set(etf_maps[s1].keys()) & set(etf_maps[s2].keys()))[-lookback_bars:]
                ratios = [
                    float(etf_maps[s1][dt].close) / float(etf_maps[s2][dt].close)
                    for dt in pair_dates
                    if float(etf_maps[s2][dt].close) > 0.0
                ]
                if ratios:
                    mean_r = sum(ratios) / len(ratios)
                    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in ratios) / (len(ratios) - 1)) if len(ratios) >= 2 else 0.0
                    cur_r = ratios[-1]
                    etf_pair_ratios[f"{s1}/{s2}"] = {
                        "current_ratio": cur_r,
                        "mean_ratio": mean_r,
                        "std_ratio": std_r,
                        "zscore": ((cur_r - mean_r) / std_r) if std_r > 0.0 else None,
                        "window_bars": len(ratios),
                    }

    # Drawdown comparison: full lookback vs truncated window
    trunc_n = min(len(full_dates), truncated_window_bars)
    drawdowns: dict[str, Any] = {}

    def _build_dd_entry(
        dates_seq: Sequence[date],
        closes_seq: Sequence[float],
        highs_seq: Sequence[float],
    ) -> dict[str, Any]:
        full_stats = _drawdown_window_stats(dates_seq, closes_seq, highs_seq, gold_peak_date)
        trunc_stats = _drawdown_window_stats(
            dates_seq[-trunc_n:], closes_seq[-trunc_n:], highs_seq[-trunc_n:], gold_peak_date
        )
        full_dd = full_stats["own_peak_drawdown_pct"]
        trunc_dd = trunc_stats["own_peak_drawdown_pct"]
        gap = (full_dd - trunc_dd) if (full_dd is not None and trunc_dd is not None) else None
        return {
            "full_window": full_stats,
            "truncated_window": trunc_stats,
            "truncation_gap_pct": gap,
        }

    drawdowns["gold_usd"] = _build_dd_entry(full_dates, gold_closes, gold_highs)
    drawdowns["landed_inr_10g"] = _build_dd_entry(full_dates, landed_10g_closes, landed_10g_highs)

    if silver_map is not None:
        s_dates = [dt for dt in full_dates if dt in silver_map]
        if s_dates:
            drawdowns["silver_usd"] = _build_dd_entry(
                s_dates,
                [float(silver_map[dt].close) for dt in s_dates],
                [float(silver_map[dt].high) for dt in s_dates],
            )

    if etf_bars_map:
        for sym, b_seq in etf_bars_map.items():
            emap = _bar_date_map(b_seq)
            e_dates = [dt for dt in full_dates if dt in emap]
            if e_dates:
                drawdowns[sym] = _build_dd_entry(
                    e_dates,
                    [float(emap[dt].close) for dt in e_dates],
                    [float(emap[dt].high) for dt in e_dates],
                )

    return {
        "as_of_date": latest_date.isoformat(),
        "aligned_bars": len(full_dates),
        "landed_parity": {
            "gold_usd_oz": latest_gold,
            "usdinr": latest_fx,
            "troy_oz_grams": troy_oz_grams,
            "customs_duty_pct": customs_duty_pct,
            "gst_pct": gst_pct,
            "duty_gst_multiplier": duty_gst_mult,
            "landed_inr_per_gram": latest_landed_1g,
            "landed_inr_per_10g": latest_landed_10g,
        },
        "gsr": gsr_block,
        "etf_parity": etf_parity,
        "etf_unit_ratios": etf_pair_ratios,
        "fx_cushion": {
            "fx_at_latest": latest_fx,
            "fx_at_gold_peak": fx_at_gold_peak,
            "gold_peak_date": gold_peak_date.isoformat(),
            "fx_cushion_pct": fx_cushion_pct,
        },
        "drawdowns": drawdowns,
        "methods": ["cross-market-commodity-parity-v1"],
        "limitations": [
            "Landed parity applies uniform customs duty and GST multipliers without MCX/spot basis or refining charges.",
            "ETF premium/discount requires caller-supplied unit_grams_per_etf for physical gram parity.",
        ],
    }
