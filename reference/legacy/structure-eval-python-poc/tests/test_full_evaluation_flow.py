# path: tests/test_full_evaluation_flow.py

from engine.data_ingestion.data_loader import DataLoader
from engine.evaluation_engine import EvaluationEngine
from engine.models.structure_definition import StructureDefinition
from engine.models.touch_point import TouchPoint
from engine.reports.report_builder import ReportBuilder


def test_full_evaluation_flow():
    loader = DataLoader()

    market_data = loader.load(
        symbol="AAPL",
        timeframe="1d",
        period="1mo",
    )

    structure = StructureDefinition(
        structure_id="test_structure",
        structure_type="support",
        instrument="AAPL",
        timeframe="1d",
        touch_points=[
            TouchPoint(
                timestamp=market_data.candles[5].timestamp,
                price=market_data.candles[5].close,
                touch_confirmation=True,
                candle_anatomy={
                    "wick_ratio": 0.6,
                },
                metadata={},
                index=5,
            )
        ],
    )

    engine = EvaluationEngine()

    result = engine.evaluate(
        structure=structure,
        market_data=market_data,
    )

    report = ReportBuilder().build(result)
    print(report)

    assert report["structure_id"] == "test_structure"
    assert "metrics" in report

    assert len(report["metrics"]) == 4
    metric_names = [metric["name"] for metric in report["metrics"]]

    assert "Reaction Strength" in metric_names
    assert "Respect Count" in metric_names
    assert "Rejection Strength" in metric_names
    assert "Breakout Strength" in metric_names
