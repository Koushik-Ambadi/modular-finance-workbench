# path: engine/metrics/volatility_context.py

from engine.calculations.atr import calculate_atr
from engine.models.evaluation_context import EvaluationContext
from engine.models.metric_result import MetricResult


def calculate(context: EvaluationContext) -> MetricResult:
    atr_result = calculate_atr(
        market_data=context.market_data,
        cache=context.calculation_cache,
        period=14,
    )

    if atr_result.latest is None:
        return MetricResult(
            name="Volatility Context",
            value=None,
            confidence=0.0,
            summary="Insufficient data for volatility calculation",
            details={
                "atr_period": atr_result.period,
            },
        )

    return MetricResult(
        name="Volatility Context",
        value=atr_result.latest,
        confidence=1.0,
        summary="Volatility measured using ATR",
        details={
            "atr_period": atr_result.period,
            "atr": atr_result.latest,
        },
    )
