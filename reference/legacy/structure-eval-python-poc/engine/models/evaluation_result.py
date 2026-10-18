# path: engine/models/evaluation_result.py

from dataclasses import dataclass, field

from engine.models.metric_result import MetricResult


@dataclass(slots=True)
class EvaluationResult:
    structure_id: str
    metrics: list[MetricResult] = field(default_factory=list)
    metadata: dict[str, object] = field(default_factory=dict)
