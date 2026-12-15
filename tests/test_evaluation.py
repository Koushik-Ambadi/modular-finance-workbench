from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from market_structure_evidence_engine.calculations.atr import wilder_atr
from market_structure_evidence_engine.calculations.candles import candle_morphology
from market_structure_evidence_engine.calculations.geometry import compute_structure_geometry
from market_structure_evidence_engine.evaluation import analyze, analyze_multi, audit_entry
from market_structure_evidence_engine.models import (
    AnalysisRequest,
    DiagnosticConfig,
    HorizontalStructure,
    OHLCVBar,
    ParallelChannelStructure,
    RegressionChannelStructure,
    StructureDirection,
    StructureType,
    TrendlinePoint,
    TrendlineStructure,
    ZoneConfiguration,
    ZoneStructure,
)
from market_structure_evidence_engine.summary import summarize, summarize_entry_audit, summarize_multi


def make_bar(
    index: int,
    open_price: float,
    high_price: float,
    low_price: float,
    close_price: float,
    volume: float = 1000.0,
) -> OHLCVBar:
    base = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    return OHLCVBar(
        timestamp=base + timedelta(hours=index),
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=volume,
    )


def test_horizontal_structure_analysis() -> None:
    bars = tuple(
        make_bar(i, 100.0, 102.0, 98.0, 101.0, 500.0)
        for i in range(30)
    )
    req = AnalysisRequest(
        symbol="TEST",
        timeframe="1h",
        structure=HorizontalStructure("h-1", StructureDirection.SUPPORT, 96.0),
        bars=bars,
    )
    res = analyze(req)
    assert res.symbol == "TEST"
    assert res.structure.structure_id == "h-1"
    assert res.metrics is not None
    assert res.metrics.proximity.reference_price == 101.0
    assert res.metrics.proximity.structure_level == 96.0
    assert res.metrics.proximity.position == "above"
    assert res.metrics.interactions.touch_count == 30

    summary = summarize(req, res)
    assert summary["symbol"] == "TEST"
    assert "proximity" in summary
    assert "interactions_summary" in summary
    assert "rejection_and_bounce" in summary


def test_trendline_structure_analysis() -> None:
    # Upward trending slope: bar 0 at 100, bar 20 at 120 -> slope = 1.0 per bar
    bars = tuple(
        make_bar(i, 100.0 + i, 101.0 + i, 99.5 + i, 100.5 + i)
        for i in range(30)
    )
    pt_a = TrendlinePoint(bars[0].timestamp, 100.0, bar_index=0)
    pt_b = TrendlinePoint(bars[20].timestamp, 120.0, bar_index=20)
    line = TrendlineStructure("t-1", StructureDirection.SUPPORT, pt_a, pt_b)

    req = AnalysisRequest(
        symbol="TEST",
        timeframe="1h",
        structure=line,
        bars=bars,
    )
    res = analyze(req)
    assert res.metrics is not None
    assert res.metrics.proximity.structure_level == pytest.approx(129.0)
    assert res.metrics.proximity.reference_price == pytest.approx(129.5)
    assert res.metrics.interactions.touch_count > 0

    summary = summarize(req, res)
    assert summary["structure"]["type"] == StructureType.TRENDLINE.value


def test_parallel_channel_analysis() -> None:
    bars = tuple(
        make_bar(i, 100.0 + i * 0.5, 104.0 + i * 0.5, 98.0 + i * 0.5, 101.0 + i * 0.5)
        for i in range(25)
    )
    pt_a = TrendlinePoint(bars[0].timestamp, 98.0, bar_index=0)
    pt_b = TrendlinePoint(bars[20].timestamp, 108.0, bar_index=20)
    chan = ParallelChannelStructure(
        "c-1",
        base_point_a=pt_a,
        base_point_b=pt_b,
        channel_width=6.0,
        direction=StructureDirection.TWO_WAY,
    )

    req = AnalysisRequest(
        symbol="TEST",
        timeframe="1h",
        structure=chan,
        bars=bars,
    )
    res = analyze(req)
    assert res.metrics is not None
    assert res.metrics.proximity.position == "inside"


def test_regression_channel_analysis() -> None:
    bars = tuple(
        make_bar(i, 50.0 + i * 0.2, 51.0 + i * 0.2, 49.0 + i * 0.2, 50.1 + i * 0.2)
        for i in range(40)
    )
    reg = RegressionChannelStructure(
        "r-1",
        lookback_bars=40,
        band_multiplier=2.0,
    )
    req = AnalysisRequest(
        symbol="TEST",
        timeframe="1h",
        structure=reg,
        bars=bars,
    )
    res = analyze(req)
    assert res.metrics is not None
    assert res.metrics.interactions.touch_count > 0


def test_price_zone_analysis() -> None:
    bars = tuple(
        make_bar(i, 90.0, 96.0, 88.0, 92.0)
        for i in range(20)
    )
    zone = ZoneStructure("z-1", StructureDirection.SUPPORT, price_low=91.0, price_high=95.0)
    req = AnalysisRequest(
        symbol="TEST",
        timeframe="1h",
        structure=zone,
        bars=bars,
    )
    res = analyze(req)
    assert res.metrics is not None
    assert res.metrics.proximity.position == "inside"


def test_multi_structure_and_confluence() -> None:
    bars = tuple(
        make_bar(i, 100.0, 103.0, 97.0, 101.0)
        for i in range(30)
    )
    s1 = HorizontalStructure("h-sup", StructureDirection.SUPPORT, 98.0)
    s2 = ZoneStructure("z-sup", StructureDirection.SUPPORT, 97.5, 98.5)
    s3 = HorizontalStructure("h-res", StructureDirection.RESISTANCE, 115.0)

    req = AnalysisRequest(
        symbol="TEST",
        timeframe="1h",
        structures=(s1, s2, s3),
        bars=bars,
    )
    res = analyze_multi(req)
    assert len(res.structures) == 3
    assert len(res.confluence_clusters) == 1
    assert res.confluence_clusters[0].structure_count == 2
    assert "h-sup" in res.confluence_clusters[0].structures
    assert "z-sup" in res.confluence_clusters[0].structures
    assert res.nearest_support is not None
    assert res.nearest_support["structure_id"] in {"h-sup", "z-sup"}
    assert res.nearest_resistance is not None
    assert res.nearest_resistance["structure_id"] == "h-res"

    sum_multi = summarize_multi(res)
    assert sum_multi["structures_count"] == 3
    assert len(sum_multi["confluence_clusters"]) == 1


def test_edge_case_flat_bars() -> None:
    # Completely flat price, zero volume
    bars = tuple(
        make_bar(i, 100.0, 100.0, 100.0, 100.0, 0.0)
        for i in range(20)
    )
    req = AnalysisRequest(
        symbol="FLAT",
        timeframe="1h",
        structure=HorizontalStructure("flat-1", StructureDirection.SUPPORT, 100.0),
        bars=bars,
    )
    res = analyze(req)
    assert res.metrics is not None
    # Verify no ZeroDivisionError or crash
    assert res.metrics.proximity.distance == 0.0
    summary = summarize(req, res)
    assert summary["symbol"] == "FLAT"


def test_audit_entry_configurable_diagnostics() -> None:
    # 65 bars steadily increasing: starts at 100, reaches ~198
    bars = tuple(
        make_bar(i, 100.0 + i * 1.5, 102.0 + i * 1.5, 99.0 + i * 1.5, 101.0 + i * 1.5, 1000.0)
        for i in range(65)
    )
    # Test with custom configured windows and thresholds
    cfg = DiagnosticConfig(
        range_windows=(10, 30, 60),
        momentum_windows=(5, 15),
        sma_periods=(10, 20),
        upper_range_threshold=85.0,
        lower_range_threshold=15.0,
    )
    res = audit_entry(
        symbol="GROWTH",
        entry_price=197.0,
        entry_date="2026-02-01",
        bars=bars,
        structure_level=180.0,
        structure_direction=StructureDirection.SUPPORT,
        stated_reason="Bought on pullback to support at low",
        config=cfg,
    )
    assert res.symbol == "GROWTH"
    assert res.diagnostics.range_positions[10] is not None
    assert res.diagnostics.range_positions[30] is not None
    assert res.diagnostics.range_position_60d_percent is not None
    assert res.diagnostics.range_position_60d_percent > 75.0
    # Parametric threshold exceedance check
    assert res.diagnostics.threshold_exceedances["range_above_upper_threshold"] is True
    assert res.diagnostics.threshold_exceedances["range_below_lower_threshold"] is False
    assert "range_claim" in res.premise_verification

    sum_dict = summarize_entry_audit(res)
    assert sum_dict["symbol"] == "GROWTH"
    assert "diagnostics" in sum_dict
    assert "threshold_exceedances" in sum_dict["diagnostics"]

    compact_audit = summarize_entry_audit(res, detail_level="compact")
    assert "factual_observations" not in compact_audit
    assert "sma_20" not in compact_audit["diagnostics"]
    assert "sma_values" in compact_audit["diagnostics"]


def test_summarize_hoisted_bar_context_and_compact_dedup() -> None:
    bars = tuple(
        make_bar(i, 100.0, 103.0, 97.0, 101.0)
        for i in range(30)
    )
    s1 = HorizontalStructure("h-sup", StructureDirection.SUPPORT, 98.0)
    s2 = ZoneStructure("z-sup", StructureDirection.SUPPORT, 97.5, 98.5)
    s3 = HorizontalStructure("h-res", StructureDirection.RESISTANCE, 115.0)

    req_single = AnalysisRequest(symbol="TEST", timeframe="1h", structure=s1, bars=bars)
    res_single = analyze(req_single)
    compact_single = summarize(req_single, res_single, detail_level="compact", legacy_compat=False)
    assert "observations" not in compact_single
    assert "bar_context" in compact_single
    assert "structural_diagnostics" not in compact_single
    assert "gt_zero_reaction_ratio_3b" in compact_single["rejection_and_bounce"]["forward_reactions"]
    assert "favorable_bounce_ratio" not in compact_single["rejection_and_bounce"]["forward_reactions"]

    req_multi = AnalysisRequest(symbol="TEST", timeframe="1h", structures=(s1, s2, s3), bars=bars)
    res_multi = analyze_multi(req_multi)
    assert res_multi.bar_context is not None
    compact_multi = summarize_multi(res_multi, detail_level="compact", legacy_compat=False)
    assert compact_multi["bar_context"] is not None
    for s_entry in compact_multi["structures"]:
        assert "structural_diagnostics" not in s_entry
        assert "favorable_bounce_ratio" not in s_entry["rejection_and_bounce"]
        assert "gt_zero_reaction_ratio_3b" in s_entry["rejection_and_bounce"]


