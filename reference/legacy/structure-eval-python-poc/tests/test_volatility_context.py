# path: tests/test_volatility_context.py

from engine.calculations.calculation_cache import CalculationCache
from engine.metrics.volatility_context import calculate
from engine.models.candle import Candle
from engine.models.evaluation_context import EvaluationContext
from engine.models.market_data import MarketData
from engine.models.structure_definition import StructureDefinition


def test_volatility_context_returns_result():
    candles = [
        Candle(
            timestamp=i,
            open=100,
            high=105,
            low=95,
            close=102,
            volume=1000,
        )
        for i in range(20)
    ]

    context = EvaluationContext(
        structure=StructureDefinition(
            structure_id="test",
            structure_type="test",
            instrument="TEST",
            timeframe="1d",
        ),
        market_data=MarketData(
            symbol="TEST",
            timeframe="1d",
            candles=candles,
        ),
        calculation_cache=CalculationCache(),
    )

    result = calculate(context)

    assert result.name == "Volatility Context"
    assert result.value is not None
