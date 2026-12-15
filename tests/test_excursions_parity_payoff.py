from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from market_structure_evidence_engine.calculations import (
    compute_conditional_excursion_distribution,
    compute_position_payoff_ladder,
    evaluate_cross_market_commodity_parity,
    wilder_atr,
)
from market_structure_evidence_engine.models import OHLCVBar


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


def test_excursions_declustering_mfe_mae_atr_censoring_and_first_hit_race() -> None:
    # Build 40 bars. Trigger ret_n_gte (1-bar return >= 4.0%) at indices:
    # - 15 (spike to 105.0 from 100.0), 16 (another spike to 110.0 - clustered within min_gap_bars=10 -> skipped!)
    # - 27 (spike to 105.0 from 100.0 -> declustered!)
    # - 37 (spike near end -> censored for horizon=5 because 37 + 5 >= 40!)
    bars: list[OHLCVBar] = []
    for i in range(40):
        if i < 15:
            bars.append(_make_bar(i, 100.0, 101.0, 99.0, 100.0))
        elif i == 15:
            # +5% trigger #1 (close=105.0)
            bars.append(_make_bar(i, 100.0, 105.5, 99.5, 105.0))
        elif i == 16:
            # +4.76% clustered bar within gap -> ignored by declustering!
            bars.append(_make_bar(i, 105.0, 111.0, 104.0, 110.0))
        elif i == 17:
            # High hits 115.5 (+10% over 105.0), Low drops to 102.9 (-2% below 105.0)
            bars.append(_make_bar(i, 110.0, 115.5, 102.9, 106.0))
        elif 18 <= i <= 20:
            bars.append(_make_bar(i, 106.0, 107.0, 104.0, 106.0))
        elif 21 <= i <= 26:
            bars.append(_make_bar(i, 100.0, 101.0, 99.0, 100.0))
        elif i == 27:
            # +5% trigger #2 (close=105.0), 12 bars after idx 15 (>= min_gap_bars=10)
            bars.append(_make_bar(i, 100.0, 105.5, 99.5, 105.0))
        elif 28 <= i <= 32:
            # Price immediately pulls back below SMA20 and hits stop_pct=-3%, never reaching +5% target
            bars.append(_make_bar(i, 104.0, 104.5, 95.0, 98.0))
        elif 33 <= i <= 36:
            bars.append(_make_bar(i, 100.0, 101.0, 99.0, 100.0))
        elif i == 37:
            # +5% trigger #3 (close=105.0), only 2 bars remain (38, 39) -> censored for h=5
            bars.append(_make_bar(i, 100.0, 105.5, 99.5, 105.0))
        else:
            bars.append(_make_bar(i, 105.0, 106.0, 104.0, 105.0))

    res = compute_conditional_excursion_distribution(
        bars,
        condition="ret_n_gte",
        threshold=4.0,
        condition_params={"window": 1},
        min_gap_bars=10,
        horizons=(5,),
        percentiles=(25, 50, 75),
        mfe_thresholds_pct=(3.0, 5.0),
        mae_thresholds_pct=(-2.0, -3.0),
        atr_period=14,
        race={"horizon": 5, "target_pct": 5.0, "pullback_sma": 20, "stop_pct": 3.0},
        symbol="TEST.NS",
    )

    assert res["raw_signal_count"] == 4  # indices 15, 16, 27, 37
    assert res["episode_count"] == 3  # declustered: 15, 27, 37
    h5 = res["horizons"]["5"]
    assert h5["complete_count"] == 2  # 15 and 27
    assert h5["censored_count"] == 1  # 37

    # Episode 15: entry=105.0, max_high[16..20]=115.5 (+10.0%), min_low[16..20]=102.9 (-2.0%)
    # Episode 27: entry=105.0, max_high[28..32]=104.5 (-0.476%), min_low[28..32]=95.0 (-9.5238%)
    mfe1 = ((115.5 / 105.0) - 1.0) * 100.0
    mfe2 = ((104.5 / 105.0) - 1.0) * 100.0
    assert h5["mfe_pct"]["p50"] == pytest.approx((mfe1 + mfe2) / 2.0, rel=1e-9)

    # Pre-event ATR normalization check (strictly ATR[i-1])
    atr_vals = wilder_atr(bars, 14)
    expected_mfe_atr_1 = (115.5 - 105.0) / atr_vals[14]
    expected_mfe_atr_2 = (104.5 - 105.0) / atr_vals[26]
    assert h5["mfe_atr"]["p50"] == pytest.approx((expected_mfe_atr_1 + expected_mfe_atr_2) / 2.0, rel=1e-9)

    # First-hit race:
    # Episode 15 hits target (+5% = 110.25) on offset=1 (bar 16 high=111.0, low=104.0 > SMA20) -> target_first!
    # Episode 27 hits pullback/stop (low=95.0) on offset=1 (bar 28) -> pullback_first!
    # Episode 37 -> censored!
    race = res["first_hit_race"]
    assert race is not None
    assert race["evaluated_count"] == 2
    assert race["censored_count"] == 1
    assert race["target_first_count"] == 1
    assert race["pullback_first_count"] == 1
    assert race["target_first_rate"] == pytest.approx(0.5)
    assert race["pullback_first_rate"] == pytest.approx(0.5)
    assert race["median_bars_to_target"] == 1.0
    assert race["median_bars_to_pullback"] == 1.0


def test_parity_gsr_landed_inr_etf_premium_fx_cushion_and_peak_sync_drawdown() -> None:
    # 100 aligned trading days:
    # - Gold peaks at index 10 (high=3200, close=3150) when USDINR=80.0, then sits at close=2880 (high=2900) on day 99.
    # - On truncated window (last 30 bars, indices 70..99), gold high is only 2950 -> truncated DD understates true peak DD!
    # - Silver sits at 36.0 on day 99 -> GSR = 2880 / 36 = 80.0.
    # - USDINR rises from 80.0 at gold peak (idx 10) to 88.0 on day 99 -> FX cushion = +10.0%!
    gold_bars: list[OHLCVBar] = []
    silver_bars: list[OHLCVBar] = []
    fx_bars: list[OHLCVBar] = []
    goldbees_bars: list[OHLCVBar] = []

    duty = 0.06
    gst = 0.03
    troy_oz = 31.1034768

    for i in range(100):
        if i == 10:
            g_c, g_h = 3150.0, 3200.0
            s_c, s_h = 35.0, 36.0
            fx_c, fx_h = 80.0, 80.0
        elif i >= 70:
            g_c = 2880.0 if i == 99 else 2900.0
            g_h = 2950.0 if i == 75 else 2910.0
            s_c = 36.0 if i == 99 else 34.0
            s_h = 36.5
            fx_c, fx_h = (88.0 if i == 99 else 85.0), (88.0 if i == 99 else 85.0)
        else:
            g_c, g_h = 2800.0, 2850.0
            s_c, s_h = 32.0, 33.0
            fx_c, fx_h = 82.0, 82.0

        gold_bars.append(_make_bar(i, g_c, g_h, g_c - 10.0, g_c))
        silver_bars.append(_make_bar(i, s_c, s_h, s_c - 0.5, s_c))
        fx_bars.append(_make_bar(i, fx_c, fx_h, fx_c - 0.2, fx_c))

        # On day 99: landed_1g = (2880 / 31.1034768) * 88 * 1.06 * 1.03
        # Suppose GOLDBEES represents 0.01g per unit, and trades at +2% premium on day 99
        landed_1g = (g_c / troy_oz) * fx_c * (1.0 + duty) * (1.0 + gst)
        etf_c = (landed_1g * 0.01) * (1.02 if i == 99 else 1.00)
        goldbees_bars.append(_make_bar(i, etf_c, etf_c * 1.005, etf_c * 0.995, etf_c))

    res = evaluate_cross_market_commodity_parity(
        gold_bars=gold_bars,
        fx_bars=fx_bars,
        silver_bars=silver_bars,
        etf_bars_map={"GOLDBEES.NS": goldbees_bars},
        unit_grams_per_etf={"GOLDBEES.NS": 0.01},
        customs_duty_pct=duty,
        gst_pct=gst,
        lookback_bars=100,
        truncated_window_bars=30,
        gsr_window_bars=100,
    )

    expected_landed_10g = (2880.0 / troy_oz) * 10.0 * 88.0 * (1.0 + duty) * (1.0 + gst)
    assert res["landed_parity"]["landed_inr_per_10g"] == pytest.approx(expected_landed_10g, rel=1e-12)
    assert res["landed_parity"]["landed_inr_per_gram"] == pytest.approx(expected_landed_10g / 10.0, rel=1e-12)

    assert res["gsr"]["current_gsr"] == pytest.approx(2880.0 / 36.0, rel=1e-12)
    assert res["fx_cushion"]["fx_cushion_pct"] == pytest.approx(((88.0 / 80.0) - 1.0) * 100.0, rel=1e-12)

    gb_par = res["etf_parity"]["GOLDBEES.NS"]
    assert gb_par["premium_discount_pct"] == pytest.approx(2.0, rel=1e-9)

    # Un-truncated peak DD ((2880 - 3200) / 3200 = -10.0%) vs truncated 30-bar DD ((2880 - 2950) / 2950 = -2.37%)
    gold_dd = res["drawdowns"]["gold_usd"]
    assert gold_dd["full_window"]["own_peak_drawdown_pct"] == pytest.approx(((2880.0 - 3200.0) / 3200.0) * 100.0, rel=1e-12)
    assert gold_dd["truncated_window"]["own_peak_drawdown_pct"] == pytest.approx(((2880.0 - 2950.0) / 2950.0) * 100.0, rel=1e-12)
    assert gold_dd["truncation_gap_pct"] < -5.0  # material understatement in truncated window

    # Peak-synchronized drawdown on GOLDBEES at gold_peak_date (idx 10)
    assert res["drawdowns"]["GOLDBEES.NS"]["full_window"]["peak_synchronized_drawdown_pct"] is not None
    assert res["drawdowns"]["GOLDBEES.NS"]["truncated_window"]["peak_synchronized_drawdown_pct"] is None


def test_payoff_ladder_chandelier_stop_and_sll_buffer() -> None:
    # 30 bars with ATR = 2.0 (constant H-L=2.0, no gaps, steady close=100.0, high=101.0, low=99.0; last 5 bars high=110.0)
    bars = [_make_bar(i, 100.0, 101.0, 99.0, 100.0) for i in range(29)]
    # Bar 29: high=110.0, low=108.0, close=109.0? Wait: keep TR=2.0 -> if prev close=100, H=102, L=100, C=101 has TR=2.0!
    # Let's just use explicit atr_value=4.0 AND verify Chandelier highest_high=110.0 -> 110.0 - 3.0*4.0 = 98.0!
    bars[-1] = _make_bar(29, 108.0, 110.0, 104.0, 105.0)
    res = compute_position_payoff_ladder(
        open_quantity=50.0,
        cost_basis=100.0,
        current_price=105.0,
        milestone_levels=[
            {"label": "stop", "price": 98.0},
            {"label": "target_1", "price": 119.0},
        ],
        bars=bars,
        atr_value=4.0,
        intended_stop_price=98.02,
        chandelier_window=22,
        chandelier_atr_mult=3.0,
        tick_size=0.05,
        buffer_atr_mult=0.25,
        stop_buffer_ticks=2,
        symbol="BEL.NS",
    )

    snap = res["position_snapshot"]
    assert snap["cost_value"] == pytest.approx(5000.0)
    assert snap["current_value"] == pytest.approx(5250.0)
    assert snap["unrealized_pnl"] == pytest.approx(250.0)
    assert snap["unrealized_pnl_pct"] == pytest.approx(5.0)
    assert snap["breakeven_required_pct"] == pytest.approx(((100.0 / 105.0) - 1.0) * 100.0)

    chan = res["atr_trailing_stop"]
    assert chan is not None
    assert chan["highest_high"] == pytest.approx(110.0)
    assert chan["long_trailing_stop"] == pytest.approx(110.0 - 3.0 * 4.0)  # 98.0

    # SL-L buffer: intended_stop_price=98.02 -> trigger=98.0; atr_buf = 0.25 * 4.0 = 1.0 (20 ticks)
    buf = res["execution_order_buffer"]
    assert buf is not None
    assert buf["trigger_price"] == pytest.approx(98.0)
    assert buf["buffer_points"] == pytest.approx(1.0)
    assert buf["buffer_ticks"] == 20
    assert buf["sell_limit_price"] == pytest.approx(97.0)
    assert buf["buy_limit_price"] == pytest.approx(99.0)

    # Upside/downside ratio for target_1 (119.0): upside = 119 - 105 = 14, downside = 105 - 98.02 = 6.98
    t1 = next(x for x in res["payoff_ladder"] if x["label"] == "target_1")
    assert t1["position_value"] == pytest.approx(50.0 * 119.0)
    assert t1["unrealized_pnl"] == pytest.approx(50.0 * (119.0 - 100.0))
    assert t1["distance_atr"] == pytest.approx(14.0 / 4.0)
    assert t1["upside_to_downside_ratio"] == pytest.approx(14.0 / (105.0 - 98.02), rel=1e-9)
