# path: engine/calculations/atr.py

from dataclasses import dataclass, field

from engine.calculations.calculation_cache import CalculationCache
from engine.models.market_data import MarketData


@dataclass(slots=True)
class AtrResult:
    period: int
    values: list[float] = field(default_factory=list)
    latest: float | None = None


def calculate_atr(
    market_data: MarketData,
    cache: CalculationCache,
    period: int = 14,
) -> AtrResult:
    cache_key = f"atr_{period}"

    cached = cache.get(cache_key)

    if cached is not None:
        return cached

    candles = market_data.candles

    if len(candles) <= period:
        result = AtrResult(
            period=period,
            values=[],
            latest=None,
        )
        cache.set(cache_key, result)
        return result

    true_ranges: list[float] = []

    for index, candle in enumerate(candles):
        if index == 0:
            true_range = candle.high - candle.low
        else:
            previous_close = candles[index - 1].close

            true_range = max(
                candle.high - candle.low,
                abs(candle.high - previous_close),
                abs(candle.low - previous_close),
            )

        true_ranges.append(true_range)

    atr_values: list[float] = []

    first_atr = sum(true_ranges[:period]) / period
    atr_values.append(first_atr)

    previous_atr = first_atr

    for true_range in true_ranges[period:]:
        current_atr = ((previous_atr * (period - 1)) + true_range) / period

        atr_values.append(current_atr)
        previous_atr = current_atr

    result = AtrResult(
        period=period,
        values=atr_values,
        latest=atr_values[-1] if atr_values else None,
    )

    cache.set(cache_key, result)

    return result
