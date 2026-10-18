# path: engine/models/market_data.py

from dataclasses import dataclass, field

from engine.models.candle import Candle


@dataclass(slots=True)
class MarketData:
    symbol: str
    timeframe: str
    candles: list[Candle] = field(default_factory=list)
