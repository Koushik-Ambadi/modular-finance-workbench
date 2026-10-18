# path: engine/models/touch_point.py

from dataclasses import dataclass


@dataclass(slots=True)
class TouchPoint:
    timestamp: int
    price: float
    touch_confirmation: bool
    candle_anatomy: dict
    metadata: dict
    index: int
