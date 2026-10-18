# path: engine/models/structure_definition.py

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class StructureDefinition:
    structure_id: str
    structure_type: str
    instrument: str
    timeframe: str
    anchor_points: list[Any] = field(default_factory=list)
    touch_points: list[Any] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
