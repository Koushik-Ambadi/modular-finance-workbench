# path: tests/test_touch_quality.py

from engine.calculations.calculation_cache import CalculationCache
from engine.metrics.rejection_strength import calculate
from engine.models.candle import Candle
from engine.models.evaluation_context import EvaluationContext
from engine.models.market_data import MarketData
from engine.models.structure_definition import StructureDefinition
from engine.models.touch_point import TouchPoint


def test_reaction_strength_returns_metric_result():
    candles = [
        Candle(
            timestamp=i,
            open=100,
            high=105 + i,
            low=95,
            close=102 + i,
            volume=1000,
        )
        for i in range(20)
    ]

    structure = StructureDefinition(
        structure_id="test_structure",
        structure_type="support",
        instrument="TEST",
        timeframe="1d",
        anchor_points=[],
        touch_points=[
            TouchPoint(
                timestamp=0,
                price=100,
                touch_confirmation=True,
                candle_anatomy={},
                metadata={},
                index=0,
            )
        ],
        metadata={},
    )

    context = EvaluationContext(
        structure=structure,
        market_data=MarketData(
            symbol="TEST",
            timeframe="1d",
            candles=candles,
        ),
        calculation_cache=CalculationCache(),
    )

    result = calculate(context)

    assert result.name == "Rejection Strength"
    assert result.value is not None
    assert "rejection_scores" in result.details
    assert "average_rejection_strength" in result.details
