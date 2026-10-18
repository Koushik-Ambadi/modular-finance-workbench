# path: engine/calculations/reactions.py

from engine.models.reaction_result import ReactionResult


def find_reaction_after_touch(
    candles,
    touch_index: int,
    structure_price: float,
    atr: float,
) -> ReactionResult:
    if touch_index >= len(candles) - 1:
        return ReactionResult(
            price_move=0.0,
            atr_multiple=0.0,
            bars_taken=0,
            direction="none",
        )

    future_candles = candles[touch_index + 1 :]

    highest = max(c.high for c in future_candles)
    lowest = min(c.low for c in future_candles)

    upward_move = highest - structure_price
    downward_move = structure_price - lowest

    if upward_move >= downward_move:
        price_move = upward_move
        direction = "up"
    else:
        price_move = downward_move
        direction = "down"

    bars_taken = len(future_candles)

    return ReactionResult(
        price_move=price_move,
        atr_multiple=(price_move / atr if atr > 0 else 0.0),
        bars_taken=bars_taken,
        direction=direction,
    )


def calculate_reaction_distance(
    reaction: ReactionResult,
) -> float:
    return reaction.price_move


def calculate_reaction_atr_multiple(
    reaction: ReactionResult,
) -> float:
    return reaction.atr_multiple
