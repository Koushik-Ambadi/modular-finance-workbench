# path: engine/metrics/breakout_strength.py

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
            name="Breakout Strength",
            value=None,
            confidence=0.0,
            summary="Insufficient ATR data",
            details={},
        )

    scores = []

    for touch in context.structure.touch_points:
        analysis = analyze_touch(
            market_data=context.market_data,
            touch_point=touch,
            structure_definition=context.structure,
            atr_result=atr_result,
        )

        if not analysis.broke_structure:
            continue

        atr_component = min(
            analysis.reaction_atr / 2,
            1.0,
        )

        speed_component = 1 / analysis.bars_to_peak if analysis.bars_to_peak > 0 else 0.0

        follow_through_component = (
            1.0 if analysis.max_favorable_move > analysis.max_adverse_move else 0.0
        )

        direction_component = 1.0 if analysis.breakout_direction != "none" else 0.0

        score = (
            atr_component * 0.4
            + follow_through_component * 0.3
            + speed_component * 0.2
            + direction_component * 0.1
        )

        scores.append(score)

    if not scores:
        return MetricResult(
            name="Breakout Strength",
            value=0.0,
            confidence=0.0,
            summary="No breakouts detected",
            details={
                "average_breakout_strength": 0.0,
                "breakout_count": 0,
                "strongest_breakout": 0.0,
                "breakout_scores": [],
            },
        )

    average_strength = sum(scores) / len(scores)

    return MetricResult(
        name="Breakout Strength",
        value=average_strength,
        confidence=1.0,
        summary="Measures structure breakout strength",
        details={
            "average_breakout_strength": average_strength,
            "breakout_count": len(scores),
            "strongest_breakout": max(scores),
            "breakout_scores": scores,
        },
    )
