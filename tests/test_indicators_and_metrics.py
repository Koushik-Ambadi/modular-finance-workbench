from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import pytest

from market_structure_evidence_engine.calculations import (
    compute_absorption_ratio,
    compute_adx,
    compute_amihud_illiquidity,
    compute_atr_regime,
    compute_avwap,
    compute_bollinger,
    compute_candle_anatomy,
    compute_candle_metrics,
    compute_ema,
    compute_inside_bars,
    compute_macd,
    compute_narrow_range,
    compute_obv_and_price_slope,
    compute_price_streaks,
    compute_range_extrema_and_diagnostics,
    compute_range_percentiles,
    compute_realized_vol,
    compute_relative_strength,
    compute_rolling_correlation,
    compute_rolling_vwap,
    compute_rsi,
    compute_sma,
    compute_turnover,
    compute_up_down_volume_ratio,
    compute_vap_poc,
    compute_volume_guards,
    compute_volume_ratio,
    compute_volume_zscore,
    describe_metrics_registry,
    evaluate_breakout_profile_for_levels,
    evaluate_interactions_and_reactions,
    execute_metric_query,
    rsi_series,
    wilder_atr,
)
from market_structure_evidence_engine.calculations.geometry import compute_structure_geometry
from market_structure_evidence_engine.models import (
    OHLCVBar,
    ParallelChannelStructure,
    StructureDirection,
    TrendlinePoint,
)


def _make_bars_from_closes(
    closes: list[float],
    *,
    spread: float = 1.0,
    volume: float = 1000.0,
    start: datetime | None = None,
) -> list[OHLCVBar]:
    base = start or datetime(2026, 1, 1, 9, 15, tzinfo=timezone.utc)
    bars: list[OHLCVBar] = []
    for i, c in enumerate(closes):
        open_p = c if spread == 0.0 else c - min(0.2, spread * 0.5)
        bars.append(
            OHLCVBar(
                timestamp=base + timedelta(days=i),
                open=open_p,
                high=c + spread,
                low=c - spread,
                close=c,
                volume=volume,
            )
        )
    return bars


def _make_bar(
    idx: int,
    o: float,
    h: float,
    l: float,
    c: float,
    v: float = 1000.0,
    start: datetime | None = None,
) -> OHLCVBar:
    base = start or datetime(2026, 1, 1, 9, 15, tzinfo=timezone.utc)
    return OHLCVBar(
        timestamp=base + timedelta(days=idx),
        open=o,
        high=h,
        low=l,
        close=c,
        volume=v,
    )


def test_rsi_wilder_14_and_custom_7_hand_verified() -> None:
    # Hand-computed closes: 20 bars with alternating +2.0 and -1.0 moves
    closes = [100.0]
    for i in range(1, 20):
        closes.append(closes[-1] + (2.0 if i % 2 == 1 else -1.0))
    bars = _make_bars_from_closes(closes)

    # Independent Wilder RSI reference calculation
    def ref_wilder_rsi(vals: list[float], period: int) -> float:
        gains = [max(0.0, vals[i] - vals[i - 1]) for i in range(1, len(vals))]
        losses = [max(0.0, vals[i - 1] - vals[i]) for i in range(1, len(vals))]
        avg_g = sum(gains[:period]) / period
        avg_l = sum(losses[:period]) / period
        for g, l in zip(gains[period:], losses[period:]):
            avg_g = ((period - 1) * avg_g + g) / period
            avg_l = ((period - 1) * avg_l + l) / period
        rs = avg_g / avg_l
        return 100.0 - (100.0 / (1.0 + rs))

    res14 = compute_rsi(bars, period=14, method="wilder")
    assert res14["rsi"] == pytest.approx(ref_wilder_rsi(closes, 14), rel=1e-12)

    res7 = compute_rsi(bars, period=7, method="wilder")
    assert res7["rsi"] == pytest.approx(ref_wilder_rsi(closes, 7), rel=1e-12)

    # Strictly rising series -> RSI == 100.0
    rising = _make_bars_from_closes([100.0 + i for i in range(16)])
    assert compute_rsi(rising, period=14)["rsi"] == 100.0

    # Short history -> None + insufficient_bars
    short = _make_bars_from_closes([100.0 + i for i in range(10)])
    short_res = compute_rsi(short, period=14)
    assert short_res["rsi"] is None
    assert short_res["undefined_reason"] == "insufficient_bars"

    # Zero movement -> None + zero_price_movement
    flat = _make_bars_from_closes([100.0] * 20, spread=0.0, volume=0.0)
    flat_res = compute_rsi(flat, period=14)
    assert flat_res["rsi"] is None
    assert flat_res["undefined_reason"] == "zero_price_movement"


def test_sma_custom_periods_slope_and_atr_extension() -> None:
    # Linear closes: c_i = 100 + i -> SMA(N) at end is mean of last N closes
    closes = [100.0 + i for i in range(60)]
    bars = _make_bars_from_closes(closes, spread=2.0)

    res = compute_sma(bars, periods=[20, 30, 50], slope_lookback=5, atr_period=14)
    atr_latest = wilder_atr(bars, 14)[-1]
    assert atr_latest is not None

    for period in (20, 30, 50):
        expected_sma = sum(closes[-period:]) / period
        prev_sma = sum(closes[-period - 5 : -5]) / period
        expected_dist = ((closes[-1] - expected_sma) / expected_sma) * 100.0
        expected_slope = ((expected_sma - prev_sma) / prev_sma) * 100.0
        expected_ext = (closes[-1] - expected_sma) / atr_latest

        entry = res["periods"][str(period)]
        assert entry["value"] == pytest.approx(expected_sma, rel=1e-12)
        assert entry["distance_pct"] == pytest.approx(expected_dist, rel=1e-12)
        assert entry["slope_pct"] == pytest.approx(expected_slope, rel=1e-12)
        assert entry["atr_extension"] == pytest.approx(expected_ext, rel=1e-12)


def test_ema_custom_periods_and_crossover_age() -> None:
    # Downtrend for 25 bars, then sharp uptrend so EMA(9) crosses above EMA(21) cleanly
    closes = [150.0 - i * 1.0 for i in range(25)] + [126.0 + i * 3.0 for i in range(15)]
    bars = _make_bars_from_closes(closes)

    def ref_ema(vals: list[float], p: int) -> list[float | None]:
        out: list[float | None] = [None] * len(vals)
        k = 2.0 / (p + 1)
        cur = sum(vals[:p]) / p
        out[p - 1] = cur
        for idx in range(p, len(vals)):
            cur = (vals[idx] - cur) * k + cur
            out[idx] = cur
        return out

    e9 = ref_ema(closes, 9)
    e21 = ref_ema(closes, 21)
    assert e9[-1] is not None and e21[-1] is not None
    assert e9[-1] > e21[-1]

    # Find exact crossover age in reference
    expected_age = None
    for idx in range(len(closes) - 1, 0, -1):
        if e9[idx] is not None and e21[idx] is not None and e9[idx - 1] is not None and e21[idx - 1] is not None:
            if e9[idx - 1] <= e21[idx - 1] and e9[idx] > e21[idx]:
                expected_age = (len(closes) - 1) - idx
                break

    res = compute_ema(bars, periods=[9, 21], cross_pair=[9, 21])
    assert res["periods"]["9"]["value"] == pytest.approx(e9[-1], rel=1e-12)
    assert res["periods"]["21"]["value"] == pytest.approx(e21[-1], rel=1e-12)
    assert res["cross_state"] == "fast_above_slow"
    assert res["cross_direction"] == "up"
    assert res["crossover_age_bars"] == expected_age
    assert expected_age is not None and expected_age >= 0


def test_bollinger_macd_adx_and_realized_vol_hand_verified() -> None:
    # 300 bars with varying amplitude wave for non-degenerate Bollinger, MACD, ADX, realized_vol
    closes = [100.0 + 0.15 * i + math.sin(i * 0.35) * 4.0 for i in range(300)]
    bars = _make_bars_from_closes(closes, spread=1.5)

    # Bollinger(20, 2.0)
    bb = compute_bollinger(bars, period=20, num_std=2.0, bandwidth_window=252)
    tail20 = closes[-20:]
    mid = sum(tail20) / 20.0
    std = math.sqrt(sum((c - mid) ** 2 for c in tail20) / 20.0)
    upper = mid + 2.0 * std
    lower = mid - 2.0 * std
    assert bb["mid"] == pytest.approx(mid, rel=1e-12)
    assert bb["upper"] == pytest.approx(upper, rel=1e-12)
    assert bb["lower"] == pytest.approx(lower, rel=1e-12)
    assert bb["pct_b"] == pytest.approx((closes[-1] - lower) / (upper - lower), rel=1e-12)
    assert bb["bandwidth"] == pytest.approx((upper - lower) / mid, rel=1e-12)
    assert bb["bandwidth_percentile"] is not None

    # Short history < 252 -> bandwidth_percentile is None
    bb_short = compute_bollinger(bars[-60:], period=20, num_std=2.0, bandwidth_window=252)
    assert bb_short["bandwidth_percentile"] is None

    # MACD(12, 26, 9)
    macd = compute_macd(bars, fast=12, slow=26, signal=9, hist_slope_bars=3)
    assert macd["macd_line"] is not None
    assert macd["signal_line"] is not None
    assert macd["histogram"] == pytest.approx(macd["macd_line"] - macd["signal_line"], rel=1e-12)
    assert macd["histogram_slope"] is not None

    # ADX(14)
    adx = compute_adx(bars, period=14)
    assert adx["adx"] is not None and 0.0 <= adx["adx"] <= 100.0
    assert adx["plus_di"] is not None and adx["minus_di"] is not None
    assert adx["di_spread"] == pytest.approx(adx["plus_di"] - adx["minus_di"], rel=1e-12)

    adx_short = compute_adx(bars[:27], period=14)
    assert adx_short["adx"] is None
    assert adx_short["unavailable_reason"] == "insufficient_bars"

    # Realized vol(20, 60)
    rv = compute_realized_vol(bars, windows=[20, 60], annualization=252)
    log_rets20 = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - 20, len(closes))]
    mean_r = sum(log_rets20) / 20.0
    std_r = math.sqrt(sum((r - mean_r) ** 2 for r in log_rets20) / 19.0)
    assert rv["daily_vol_pct"]["20"] == pytest.approx(std_r * 100.0, rel=1e-12)
    assert rv["annualized_vol_pct"]["20"] == pytest.approx(std_r * math.sqrt(252) * 100.0, rel=1e-12)


def test_rolling_correlation_and_relative_strength() -> None:
    base = datetime(2026, 1, 1, 9, 15, tzinfo=timezone.utc)
    # Construct asset A, identical-return asset B, and inverse-return asset C
    closes_a = [100.0]
    closes_b = [200.0]
    closes_c = [100.0]
    for i in range(1, 35):
        ret = 0.02 if i % 2 == 1 else -0.01
        closes_a.append(closes_a[-1] * (1.0 + ret))
        closes_b.append(closes_b[-1] * (1.0 + ret))
        closes_c.append(closes_c[-1] * (1.0 - ret))

    bars_a = _make_bars_from_closes(closes_a, start=base)
    bars_b = _make_bars_from_closes(closes_b, start=base)
    bars_c = _make_bars_from_closes(closes_c, start=base)

    corr = compute_rolling_correlation({"A": bars_a, "B": bars_b, "C": bars_c}, window=20)
    assert corr["aligned_return_count"] == 20
    assert corr["matrix"]["A"]["A"] == pytest.approx(1.0)
    assert corr["matrix"]["A"]["B"] == pytest.approx(1.0, abs=1e-9)
    assert corr["matrix"]["A"]["C"] == pytest.approx(-1.0, abs=1e-9)

    rs = compute_relative_strength(bars_a, bars_c, windows=[5, 20, 60])
    r_a20 = (closes_a[-1] / closes_a[-21]) - 1.0
    r_c20 = (closes_c[-1] / closes_c[-21]) - 1.0
    assert rs["windows"]["20"]["asset_return_pct"] == pytest.approx(r_a20 * 100.0, rel=1e-12)
    assert rs["windows"]["20"]["benchmark_return_pct"] == pytest.approx(r_c20 * 100.0, rel=1e-12)
    assert rs["windows"]["20"]["excess_return_pct"] == pytest.approx((r_a20 - r_c20) * 100.0, rel=1e-12)
    assert rs["windows"]["60"] is None


def test_candles_gap_nr4_nr7_inside_bars_and_streaks() -> None:
    # Build 20 bars: first 13 wide bars for ATR seed, then controlled sequence
    bars: list[OHLCVBar] = []
    for i in range(13):
        bars.append(_make_bar(i, 100.0, 104.0, 96.0, 101.0, 1000.0))

    # Bar 13: range=8 [98..106]
    bars.append(_make_bar(13, 100.0, 106.0, 98.0, 102.0))
    # Bar 14: inside bar of 13, HH/HL false, range=4 [100..104]
    bars.append(_make_bar(14, 101.0, 104.0, 100.0, 103.0))
    # Bar 15: HH + HL + up close, range=6 [101..107]
    bars.append(_make_bar(15, 102.0, 107.0, 101.0, 105.0))
    # Bar 16: HH + HL + up close, range=5 [102..107.5] (wait: strictly > 101 low)
    bars.append(_make_bar(16, 104.0, 107.5, 102.0, 106.0))
    # Bar 17: gap up from 106.0 -> open=108.0, low=105.5 (fills gap!), high=110.0, close=109.0 (range=4.5)
    #Wait: to test HH+HL streak = 2 and NR4/NR7, let's make bar 17 low=105.5 (> 102.0) and smallest range=2.0?
    # Let's make Bar 17 gap up & fill gap & narrowest range in last 7 bars (range = 2.5 < 4.0, 5.0, 6.0, 8.0)
    # If open=108.0, low=105.8 (<= 106.0 fills gap, > 102.0 so HL!), high=108.3 (range=2.5), close=108.1 (> 106.0 up close!)
    bars[16] = _make_bar(16, 104.0, 107.5, 102.0, 106.0)
    bars.append(_make_bar(17, 108.0, 108.3, 105.8, 108.1))

    anatomy = compute_candle_anatomy(bars, atr_period=14)
    # Gap % = (108.0 - 106.0) / 106.0 * 100
    assert anatomy["gap_pct"] == pytest.approx((2.0 / 106.0) * 100.0, rel=1e-12)
    assert anatomy["gap_filled"] is True
    # Lower wick = min(108.0, 108.1) - 105.8 = 2.2; upper wick = 108.3 - 108.1 = 0.2; range = 2.5
    assert anatomy["wick_asymmetry"] == pytest.approx((2.2 - 0.2) / 2.5, rel=1e-12)

    atr_vals = wilder_atr(bars, 14)
    prior_atr = atr_vals[-2]
    assert prior_atr is not None
    expected_tr = max(108.3 - 105.8, abs(108.3 - 106.0), abs(105.8 - 106.0))
    assert anatomy["range_atr_ratio"] == pytest.approx(expected_tr / prior_atr, rel=1e-12)

    inside = compute_inside_bars(bars, lookback=10)
    assert inside["inside_bar_latest"] is False
    assert inside["inside_bar_count"] >= 1  # Bar 14 is inside Bar 13

    nr = compute_narrow_range(bars, nr_windows=(4, 7))
    assert nr["nr4"] is True
    assert nr["nr7"] is True

    streaks = compute_price_streaks(bars)
    # Bars 15, 16, 17 all have higher high & higher low than prior: 15>14 (107>104, 101>100), 16>15 (107.5>107, 102>101), 17>16 (108.3>107.5, 105.8>102)
    assert streaks["hh_hl_streak"] == 3
    assert streaks["up_close_streak"] >= 3
    assert streaks["down_close_streak"] == 0

    combined = compute_candle_metrics(bars, nr_windows=(4, 7), inside_lookback=10, atr_period=14)
    assert combined["nr7"] is True
    assert combined["hh_hl_streak"] == 3


def test_liquidity_metrics_exclude_latest_volume_and_math_exactness() -> None:
    # 25 bars: first 24 have vol=1000..1000 alternating with 2000; latest bar has HUGE volume 50000
    bars: list[OHLCVBar] = []
    for i in range(24):
        c = 100.0 + (i * 0.5)
        v = 1000.0 if i % 2 == 0 else 2000.0
        bars.append(_make_bar(i, c - 0.5, c + 1.0, c - 1.0, c, v))
    # Latest bar index 24: close up, volume = 50000
    bars.append(_make_bar(24, 111.5, 113.0, 111.0, 112.5, 50000.0))

    # volume_ratio MUST exclude latest bar: prior 20 bars are indices 4..23 -> ten 1000s, ten 2000s -> mean = 1500
    vr = compute_volume_ratio(bars, baseline_period=20)
    assert vr["baseline_mean_volume"] == pytest.approx(1500.0, rel=1e-12)
    assert vr["volume_ratio"] == pytest.approx(50000.0 / 1500.0, rel=1e-12)

    vz = compute_volume_zscore(bars, window=20)
    prior20 = [float(b.volume) for b in bars[-21:-1]]
    mean_v = sum(prior20) / 20.0
    std_v = math.sqrt(sum((v - mean_v) ** 2 for v in prior20) / 19.0)
    assert vz["volume_zscore"] == pytest.approx((50000.0 - mean_v) / std_v, rel=1e-12)

    turn = compute_turnover(bars, window=20)
    assert turn["latest_turnover"] == pytest.approx(112.5 * 50000.0, rel=1e-12)
    assert turn["median_turnover"] is not None

    # All bars up-close -> down_vol = 0 -> up_down_volume_ratio returns None + zero_down_volume
    ud = compute_up_down_volume_ratio(bars, window=20)
    assert ud["up_down_volume_ratio"] is None
    assert ud["unavailable_reason"] == "zero_down_volume"

    # With one down bar
    bars_mixed = list(bars)
    bars_mixed[20] = _make_bar(20, 110.0, 111.0, 108.0, 108.5, 2500.0)
    ud_mixed = compute_up_down_volume_ratio(bars_mixed, window=20)
    assert ud_mixed["up_down_volume_ratio"] is not None
    assert ud_mixed["down_volume"] == pytest.approx(2500.0)

    obv = compute_obv_and_price_slope(bars, window=20)
    assert obv["obv_slope"] > 0.0
    assert obv["price_slope"] > 0.0

    rvwap = compute_rolling_vwap(bars, window=20, atr_period=14)
    assert rvwap["rolling_vwap"] is not None
    assert rvwap["distance_atr"] is not None

    av = compute_avwap(bars, anchor_date=bars[10].timestamp.date().isoformat(), atr_period=14)
    assert av["bars_anchored"] == 15
    assert av["avwap"] is not None

    vap = compute_vap_poc(bars, window=20, bins=10)
    assert vap["poc_price"] is not None
    assert vap["value_area_low"] <= vap["poc_price"] <= vap["value_area_high"]
    assert len(vap["hvn_levels"]) >= 1

    amihud = compute_amihud_illiquidity(bars, window=20)
    assert amihud["amihud_raw"] is not None and amihud["amihud_raw"] > 0.0
    assert amihud["amihud_per_million"] == pytest.approx(amihud["amihud_raw"] * 1_000_000.0, rel=1e-12)

    abs_ratio = compute_absorption_ratio(bars, baseline_period=20, atr_period=14)
    assert abs_ratio["absorption_ratio"] == pytest.approx(
        abs_ratio["volume_ratio"] / abs_ratio["range_atr_ratio"], rel=1e-12
    )


def test_reactions_new_metrics_and_two_way_inside_fix() -> None:
    # Construct a parallel channel with lower=95, upper=105 (width=10) and bars inside touching lower & upper
    bars: list[OHLCVBar] = []
    for i in range(30):
        if i == 18:
            # Touch ONLY lower rail (low=95.0, high=99.0, close=97.0) -> support bounce!
            bars.append(_make_bar(i, 96.0, 99.0, 95.0, 97.0, 1500.0))
        elif i == 21:
            # Price went UP to 100.0 (+3.09% from 97.0)
            bars.append(_make_bar(i, 99.0, 101.0, 98.5, 100.0, 1200.0))
        elif i == 24:
            # Touch ONLY upper rail (low=101.0, high=105.0, close=103.0) -> resistance bounce (price drops next)!
            bars.append(_make_bar(i, 104.0, 105.0, 101.0, 103.0, 1500.0))
        elif i == 27:
            # Price dropped to 100.0 (-2.91% from 103.0 -> +2.91% resistance directional reaction!)
            bars.append(_make_bar(i, 101.0, 102.0, 99.5, 100.0, 1200.0))
        else:
            # Safely inside mid-channel [98..102], not touching 95 or 105
            bars.append(_make_bar(i, 99.5, 101.0, 99.0, 100.0, 1000.0))

    chan = ParallelChannelStructure(
        structure_id="ch-two-way",
        base_point_a=TrendlinePoint(bars[0].timestamp, 100.0, bar_index=0),
        base_point_b=TrendlinePoint(bars[10].timestamp, 100.0, bar_index=10),
        channel_width=10.0,
        direction=StructureDirection.TWO_WAY,
    )
    atr_series = wilder_atr(bars, 14)
    geo_series, _ = compute_structure_geometry(bars, chan, atr_series)
    metrics, _, events = evaluate_interactions_and_reactions(
        bars,
        geo_series,
        StructureDirection.TWO_WAY,
        atr_series,
        reaction_horizons=(1, 3, 5, 10, 20),
        wick_threshold=0.35,
        min_atr_mult=0.5,
    )

    ev_lower = next(e for e in events if e.bar_index == 18)
    ev_upper = next(e for e in events if e.bar_index == 24)
    assert ev_lower.approach_side == "inside"
    assert ev_upper.approach_side == "inside"
    # Lower rail touch followed by higher close at i=21 -> POSITIVE 3-bar directional return!
    assert ev_lower.return_3_bar is not None and ev_lower.return_3_bar > 0.0
    # Upper rail touch followed by lower close at i=27 -> POSITIVE 3-bar directional return!
    assert ev_upper.return_3_bar is not None and ev_upper.return_3_bar > 0.0

    assert metrics.rejection.rejection_rate is not None
    assert 0.0 <= metrics.rejection.rejection_rate <= 1.0
    assert 3 in metrics.reaction.multi_horizon_bounce_rate
    assert metrics.reaction.gt_zero_reaction_ratio_3b == pytest.approx(1.0)


def test_bo_zero_volume_nav_and_short_bar_guards() -> None:
    # Mutual Fund (.BO) NAV series: high == low == close == open, volume == 0.0
    nav_closes = [50.0 + i * 0.2 for i in range(40)]
    nav_bars = [
        _make_bar(i, c, c, c, c, 0.0)
        for i, c in enumerate(nav_closes)
    ]

    guards = compute_volume_guards(nav_bars, symbol="0P0000XV5C.BO", window=20)
    assert guards["has_volume_data"] is False
    assert guards["is_nav_instrument"] is True
    assert guards["zero_volume_bar_count"] == 40

    # Zero-volume must NEVER fabricate 1.0
    vr = compute_volume_ratio(nav_bars, baseline_period=20)
    assert vr["volume_ratio"] is None
    assert vr["unavailable_reason"] == "zero_baseline_volume"

    assert compute_volume_zscore(nav_bars)["volume_zscore"] is None
    assert compute_turnover(nav_bars)["latest_turnover"] is None
    assert compute_up_down_volume_ratio(nav_bars)["up_down_volume_ratio"] is None
    assert compute_obv_and_price_slope(nav_bars)["obv_slope"] is None
    assert compute_rolling_vwap(nav_bars)["rolling_vwap"] is None
    assert compute_avwap(nav_bars)["avwap"] is None
    assert compute_vap_poc(nav_bars, window=20)["poc_price"] is None
    assert compute_amihud_illiquidity(nav_bars)["amihud_raw"] is None
    assert compute_absorption_ratio(nav_bars)["absorption_ratio"] is None

    # Flat range high == low must NEVER fabricate 50.0 in range_percentiles
    flat_nav = [_make_bar(i, 50.0, 50.0, 50.0, 50.0, 0.0) for i in range(300)]
    rp_flat = compute_range_percentiles(flat_nav, windows=[20, 60, 252])
    assert rp_flat["percentiles"]["20"] is None
    assert rp_flat["percentiles"]["60"] is None
    assert rp_flat["percentiles"]["252"] is None

    # Short bar history (len = 40 < 252) -> 252-bar percentiles MUST be None
    short_bars = _make_bars_from_closes([100.0 + i for i in range(40)], spread=1.0, volume=1000.0)
    rp_short = compute_range_percentiles(short_bars, windows=[20, 60, 252])
    assert rp_short["percentiles"]["20"] is not None
    assert rp_short["percentiles"]["60"] is None
    assert rp_short["percentiles"]["252"] is None

    atr_short = compute_atr_regime(short_bars, period=14, regime_window=252)
    assert atr_short["atr"] is not None
    assert atr_short["atr_pct_rank"] is None

    # Legacy wrappers must also obey zero-vol / zero-ATR null guards and PRJ-001
    ext_res = compute_range_extrema_and_diagnostics(nav_bars)
    assert ext_res["volume"]["volume_expansion_ratio"] is None
    assert ext_res["limitations"]

    bo_res = evaluate_breakout_profile_for_levels("0P0000XV5C.BO", [55.0], nav_bars[:1])
    ev0 = bo_res["breakout_evaluations"][0]
    assert "failure_risk" not in ev0
    assert "is_confirmed_breakout" not in ev0
    assert ev0["proximity"]["distance_atr"] is None
    assert ev0["breakout_status"]["volume_expansion_at_breach"] is None


def test_registry_discovery_and_query_execution() -> None:
    reg = describe_metrics_registry()
    assert "groups" in reg and "metrics" in reg
    assert "sma" in reg["metrics"]
    assert "rsi" in reg["metrics"]

    bars = _make_bars_from_closes([100.0 + i * 0.5 for i in range(60)], spread=1.0, volume=0.0)
    q = execute_metric_query(
        bars,
        groups=["price_trend"],
        metrics=["rsi"],
        params={"sma": {"periods": [20, 30]}, "rsi": {"period": 7}},
        detail_level="compact",
        symbol="0P0000XV5C.BO",
    )
    assert "sma" in q["metrics"]
    assert set(q["metrics"]["sma"]["periods"].keys()) == {"20", "30"}
    assert "rsi" in q["metrics"]
    assert q["metrics"]["rsi"]["period"] == 7
    assert q["limitations"]  # zero-vol limitation emitted
