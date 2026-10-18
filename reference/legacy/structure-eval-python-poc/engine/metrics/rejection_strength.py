# path: engine/metrics/rejection_strength.py

from engine.calculations.atr import calculate_atr
from engine.calculations.touch_analysis import analyze_touch
from engine.metrics.touch_quality import calculate_touch_quality_score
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
            name="Rejection Strength",
            value=None,
            confidence=0.0,
            summary="Insufficient ATR data",
            details={},
        )

    touches = context.structure.touch_points

    if not touches:
        return MetricResult(
            name="Rejection Strength",
            value=0.0,
            confidence=0.0,
            summary="No touch points available",
            details={
                "rejection_scores": [],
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

        touch_quality = calculate_touch_quality_score(
            touch,
            analysis,
        )

        reaction_component = min(
            analysis.reaction_atr / 2,
            1.0,
        )

        speed_component = 1 / analysis.bars_to_peak if analysis.bars_to_peak > 0 else 0.0

        respect_component = 1.0 if not analysis.broke_structure else 0.0

        score = (
            reaction_component * 0.4
            + speed_component * 0.2
            + touch_quality * 0.3
            + respect_component * 0.1
        )

        scores.append(score)

    average_strength = sum(scores) / len(scores)

    return MetricResult(
        name="Rejection Strength",
        value=average_strength,
        confidence=1.0,
        summary="Measures rejection strength after structure touches",
        details={
            "average_rejection_strength": average_strength,
            "strongest_rejection": max(scores),
            "weakest_rejection": min(scores),
            "rejection_scores": scores,
        },
    )
