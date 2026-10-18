# path: engine/models/reaction_result.py

from dataclasses import dataclass


@dataclass(slots=True)
class ReactionResult:
    price_move: float
    atr_multiple: float
    bars_taken: int
    direction: str
