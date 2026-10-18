# path: engine/models/metric_result.py

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class MetricResult:
    name: str
    value: Any
    confidence: float
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
