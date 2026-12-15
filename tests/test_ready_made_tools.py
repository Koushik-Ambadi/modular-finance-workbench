from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

from market_structure_evidence_engine.calculations import (
    analyze_macro_cycle_and_swings,
    compute_range_extrema_and_diagnostics,
    evaluate_breakout_profile_for_levels,
)
from market_structure_evidence_engine.mcp_server import create_server
from market_structure_evidence_engine.models import OHLCVBar


def _create_multi_year_bars(n_years: int = 5) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    base = datetime(2022, 1, 3, 9, 15, tzinfo=timezone.utc)
    current = base
    price = 100.0

    # Simulate roughly 250 bars per year
    for i in range(n_years * 250):
        # Oscillate price with an upward drift
        wave = ((i % 50) - 25) * 0.4
        drift = i * 0.1
        close = price + drift + wave
        high = close + 1.5
        low = close - 1.5
        open_val = close - 0.2
        vol = 5000.0 + (i % 20) * 100

        bars.append(
            OHLCVBar(
                timestamp=current,
                open=open_val,
                high=high,
                low=low,
                close=close,
                volume=vol,
            )
        )
        current += timedelta(days=1 if current.weekday() < 4 else 3)

    return bars


def test_extrema_and_diagnostics_calculation() -> None:
    bars = _create_multi_year_bars(n_years=2)
    res = compute_range_extrema_and_diagnostics(bars, lookback_bars=252)

    assert "latest_close" in res
    assert res["total_bars_evaluated"] == 252
    assert "extrema_52w" in res
    assert res["extrema_52w"]["high_52w"] > res["extrema_52w"]["low_52w"]
    assert "all_time_extrema" in res
    assert "moving_averages" in res
    assert res["moving_averages"]["sma_20"] is not None
    assert res["moving_averages"]["sma_50"] is not None
    assert res["moving_averages"]["alignment"] in {
        "bullish_stacked",
        "bearish_stacked",
        "bullish_structure",
        "bearish_structure",
        "neutral_mixed",
    }
    assert res["volatility"]["wilder_atr_14"] is not None
    assert res["volume"]["volume_expansion_ratio"] > 0


def test_breakout_profile_calculation() -> None:
    bars = _create_multi_year_bars(n_years=1)
    latest_close = float(bars[-1].close)
    candidate_levels = [latest_close - 5.0, latest_close + 5.0]

    res = evaluate_breakout_profile_for_levels("TEST", candidate_levels, bars, zone_atr_mult=0.5)

    assert res["symbol"] == "TEST"
    assert len(res["breakout_evaluations"]) == 2

    # Check lower level (below latest close)
    lower_eval = next(e for e in res["breakout_evaluations"] if e["target_level"] < latest_close)
    assert lower_eval["proximity"]["distance_points"] > 0
    assert lower_eval["breakout_status"]["consecutive_closes_above"] > 0
    assert "failure_risk" not in lower_eval
    assert "is_confirmed_breakout" not in lower_eval
    assert "breach_follow_through_rate" in lower_eval["interaction_profile"]


def test_macro_cycle_analyzer_calculation() -> None:
    bars = _create_multi_year_bars(n_years=4)
    res = analyze_macro_cycle_and_swings("NIFTY_REALTY", bars, period_years=4, scale_factor=0.1)

    assert res["symbol_or_index"] == "NIFTY_REALTY"
    assert len(res["yearly_performance"]) >= 3
    assert len(res["swing_peaks"]) >= 3
    assert len(res["swing_troughs"]) >= 3
    assert "secular_extrema" in res
    assert "max_drawdown_cycle" in res
    assert res["scale_factor"] == 0.1
    assert "scaled" in res["yearly_performance"][0]


def test_mcp_ready_made_tools_integration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = tmp_path / "mcp_tools.sqlite3"
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(test_db))

    server = create_server()
    pos_tool = server._tool_manager.get_tool("get_portfolio_position_context")
    extrema_tool = server._tool_manager.get_tool("get_range_extrema_diagnostics")
    breakout_tool = server._tool_manager.get_tool("evaluate_breakout_profile")
    macro_tool = server._tool_manager.get_tool("analyze_macro_cycle")
    alert_create_tool = server._tool_manager.get_tool("create_investment_alert")
    alert_eval_tool = server._tool_manager.get_tool("evaluate_investment_alerts")

    bars = _create_multi_year_bars(n_years=2)
    bars_dict = [
        {
            "timestamp": b.timestamp.isoformat(),
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
        }
        for b in bars
    ]

    # 1. Extrema tool
    ext_res = extrema_tool.fn(symbol="BANKBEES.NS", bars=bars_dict, lookback_bars=252)
    assert "extrema_52w" in ext_res
    assert ext_res["total_bars_evaluated"] == 252

    # 2. Breakout tool
    bo_res = breakout_tool.fn(
        symbol="BANKBEES.NS",
        candidate_levels=[bars[-1].close - 2.0, bars[-1].close + 2.0],
        bars=bars_dict,
    )
    assert len(bo_res["breakout_evaluations"]) == 2

    # 3. Macro cycle tool
    macro_res = macro_tool.fn(
        symbol_or_index="^CNXREALTY",
        bars=bars_dict,
        period_years=2,
        scale_factor=0.1,
    )
    assert "yearly_performance" in macro_res

    # 4. Position context tool on empty DB returns safe structured zeroes
    pos_res = pos_tool.fn(symbol="BANKBEES.NS")
    assert pos_res["symbol"] == "BANKBEES.NS"
    assert pos_res["total_open_quantity"] == 0.0

    # 5. Alert create tool
    al_res = alert_create_tool.fn(
        symbol="BANKBEES.NS",
        trigger_type="price_above",
        target_value=640.0,
        action_message="Take 50% profit on test of 640 resistance",
        severity="high",
        tags="resistance, exit",
    )
    assert al_res["id"]
    assert al_res["symbol"] == "BANKBEES.NS"
    assert al_res["status"] == "active"

    # 6. Alert evaluate tool
    eval_res = alert_eval_tool.fn(symbol="BANKBEES.NS")
    assert eval_res["total_evaluated"] == 1
