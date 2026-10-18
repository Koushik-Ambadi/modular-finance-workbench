# path: engine/evaluation_engine.py

from collections.abc import Callable

from engine.calculations.calculation_cache import CalculationCache
from engine.metrics.breakout_strength import calculate as breakout_strength
from engine.metrics.reaction_strength import calculate as reaction_strength
from engine.metrics.rejection_strength import calculate as rejection_strength
from engine.metrics.respect_count import calculate as respect_count
from engine.models.evaluation_context import EvaluationContext
from engine.models.evaluation_result import EvaluationResult
from engine.models.market_data import MarketData
from engine.models.metric_result import MetricResult
from engine.models.structure_definition import StructureDefinition

MetricFunction = Callable[[EvaluationContext], MetricResult]


class EvaluationEngine:

    def __init__(self) -> None:
        self._metrics: dict[str, MetricFunction] = {}

        self.register_metric(
            "reaction_strength",
            reaction_strength,
        )
        self.register_metric(
            "respect_count",
            respect_count,
        )
        self.register_metric(
            "rejection_strength",
            rejection_strength,
        )
        self.register_metric(
            "breakout_strength",
            breakout_strength,
        )

    def register_metric(
        self,
        name: str,
        metric: MetricFunction,
    ) -> None:
        self._metrics[name] = metric

    def evaluate(
        self,
        structure: StructureDefinition,
        market_data: MarketData,
        metrics: list[str] | None = None,
    ) -> EvaluationResult:
        context = EvaluationContext(
            structure=structure,
            market_data=market_data,
            calculation_cache=CalculationCache(),
        )

        requested_metrics = metrics if metrics is not None else list(self._metrics.keys())

        results: list[MetricResult] = []

        for metric_name in requested_metrics:
            metric = self._metrics.get(metric_name)

            if metric is None:
                continue

            result = metric(context)
            results.append(result)

        return EvaluationResult(
            structure_id=structure.structure_id,
            metrics=results,
        )

    def list_metrics(self) -> list[str]:
        return list(self._metrics.keys())
