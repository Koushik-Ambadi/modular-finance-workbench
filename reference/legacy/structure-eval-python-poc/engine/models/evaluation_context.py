# path: engine/models/evaluation_context.py

from dataclasses import dataclass, field
from typing import Any

from engine.models.market_data import MarketData
from engine.models.structure_definition import StructureDefinition


@dataclass(slots=True)
class EvaluationContext:
    structure: StructureDefinition
    market_data: MarketData
    calculation_cache: dict[str, Any] = field(default_factory=dict)
