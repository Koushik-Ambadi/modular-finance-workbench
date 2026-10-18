# path: engine/models/touch_analysis.py

from dataclasses import dataclass


@dataclass(slots=True)
class TouchAnalysis:
    touch_index: int

    reaction_distance: float
    reaction_atr: float
    reaction_direction: str
    bars_to_peak: int

    returned_to_structure: bool

    broke_structure: bool
    breakout_direction: str

    max_favorable_move: float
    max_adverse_move: float
