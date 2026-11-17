from __future__ import annotations

from market_structure_evidence_engine.backtest import run_backtest_suite


def test_full_backtest_verification_suite() -> None:
    report = run_backtest_suite()
    assert report["overall_status"] == "ALL_TESTS_PASSED", f"Backtest failed: {report}"
    assert report["support_bounce"]["passed"] is True
    assert report["resistance_breakout"]["passed"] is True
    assert report["parallel_channel"]["passed"] is True
    assert report["regression_channel"]["passed"] is True
    assert report["zone_absorption_trajectory"]["passed"] is True
    assert report["multi_structure_confluence"]["passed"] is True
