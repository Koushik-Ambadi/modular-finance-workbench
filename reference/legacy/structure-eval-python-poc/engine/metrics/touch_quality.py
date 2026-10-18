# path: engine/metrics/touch_quality.py

from engine.calculations.atr import calculate_atr
from engine.calculations.touch_analysis import analyze_touch
from engine.models.evaluation_context import EvaluationContext
from engine.models.metric_result import MetricResult


def calculate_touch_quality_score(touch, analysis) -> float:
    score = 0.0

    if touch.touch_confirmation:
        score += 0.4

    anatomy = touch.candle_anatomy or {}

    if anatomy.get("wick_ratio", 0) > 0.5:
        score += 0.3

    if not analysis.broke_structure:
        score += 0.3

    return score


def calculate(context: EvaluationContext) -> MetricResult:
    atr_result = calculate_atr(
        market_data=context.market_data,
        cache=context.calculation_cache,
        period=14,
    )

    if atr_result.latest is None:
        return MetricResult(
            name="Touch Quality",
            value=None,
            confidence=0.0,
            summary="Insufficient ATR data",
            details={},
        )

    touches = context.structure.touch_points

    if not touches:
        return MetricResult(
            name="Touch Quality",
            value=0.0,
            confidence=0.0,
            summary="No touch points available",
            details={
                "touch_scores": [],
            },
        )

    scores = []

    for touch in touches:
        analysis = analyze_touch(
            market_data=context.market_data,
            touch_point=touch,
            structure_definition=context.structure,
            atr_result=atr_result,
        )

        score = calculate_touch_quality_score(
            touch,
            analysis,
        )

        scores.append(score)

    average_score = sum(scores) / len(scores)

    return MetricResult(
        name="Touch Quality",
        value=average_score,
        confidence=1.0,
        summary="Measures quality of structure touches",
        details={
            "touch_scores": scores,
            "average_score": average_score,
        },
    )
