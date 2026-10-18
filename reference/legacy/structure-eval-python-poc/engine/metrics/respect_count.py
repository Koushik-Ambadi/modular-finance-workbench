# path: engine/metrics/respect_count.py

from engine.calculations.atr import calculate_atr
from engine.calculations.touch_analysis import analyze_touch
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
            name="Respect Count",
            value=None,
            confidence=0.0,
            summary="Insufficient ATR data",
            details={},
        )

    touches = context.structure.touch_points

    if not touches:
        return MetricResult(
            name="Respect Count",
            value=0.0,
            confidence=0.0,
            summary="No touch points available",
            details={
                "total_respects": 0,
                "total_touches": 0,
                "respect_ratio": 0.0,
                "respected_touch_indices": [],
            },
        )

    valid_touches = []
    respected_indices = []

    for touch in touches:
        if not touch.touch_confirmation:
            continue

        analysis = analyze_touch(
            market_data=context.market_data,
            touch_point=touch,
            structure_definition=context.structure,
            atr_result=atr_result,
        )

        valid_touches.append(touch)

        if not analysis.broke_structure:
            respected_indices.append(touch.index)

    total_touches = len(valid_touches)
    total_respects = len(respected_indices)

    respect_ratio = total_respects / total_touches if total_touches > 0 else 0.0

    return MetricResult(
        name="Respect Count",
        value=respect_ratio,
        confidence=1.0 if total_touches else 0.0,
        summary="Counts valid structure-respecting touches",
        details={
            "total_respects": total_respects,
            "total_touches": total_touches,
            "respect_ratio": respect_ratio,
            "respected_touch_indices": respected_indices,
        },
    )
