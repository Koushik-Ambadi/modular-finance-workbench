# path: engine/models/candle.py

from dataclasses import dataclass


@dataclass(slots=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None
