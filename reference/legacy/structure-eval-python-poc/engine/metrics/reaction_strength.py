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
            name="Reaction Strength",
            value=None,
            confidence=0.0,
            summary="Insufficient ATR data",
            details={},
        )

    touches = context.structure.touch_points

    if not touches:
        return MetricResult(
            name="Reaction Strength",
            value=0.0,
            confidence=0.0,
            summary="No touch points available",
            details={
                "reactions_per_touch": [],
            },
        )

    analyses = [
        analyze_touch(
            market_data=context.market_data,
            touch_point=touch,
            structure_definition=context.structure,
            atr_result=atr_result,
        )
        for touch in touches
    ]

    reactions = [analysis.reaction_atr for analysis in analyses]

    average_atr_reaction = sum(reactions) / len(reactions)

    return MetricResult(
        name="Reaction Strength",
        value=average_atr_reaction,
        confidence=min(
            average_atr_reaction / 2,
            1.0,
        ),
        summary="Average reaction strength after structure touches",
        details={
            "reactions_per_touch": reactions,
            "strongest_reaction": max(reactions),
            "weakest_reaction": min(reactions),
            "average_bars": (sum(a.bars_to_peak for a in analyses) / len(analyses)),
        },
    )
