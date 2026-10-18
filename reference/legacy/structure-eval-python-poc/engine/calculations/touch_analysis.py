# path: engine/calculations/touch_analysis.py

from engine.models.touch_analysis import TouchAnalysis


def analyze_touch(
    market_data,
    touch_point,
    structure_definition,
    atr_result,
) -> TouchAnalysis:
    candles = market_data.candles

    touch_index = touch_point.index
    structure_price = touch_point.price

    if touch_index >= len(candles) - 1:
        return TouchAnalysis(
            touch_index=touch_index,
            reaction_distance=0.0,
            reaction_atr=0.0,
            reaction_direction="none",
            bars_to_peak=0,
            returned_to_structure=False,
            broke_structure=False,
            breakout_direction="none",
            max_favorable_move=0.0,
            max_adverse_move=0.0,
        )

    future_candles = candles[touch_index + 1 :]

    highest = max(c.high for c in future_candles)
    lowest = min(c.low for c in future_candles)

    upward_move = highest - structure_price
    downward_move = structure_price - lowest

    if upward_move >= downward_move:
        reaction_direction = "up"
        reaction_distance = upward_move
        peak_index = max(
            range(len(future_candles)),
            key=lambda i: future_candles[i].high,
        )
    else:
        reaction_direction = "down"
        reaction_distance = downward_move
        peak_index = max(
            range(len(future_candles)),
            key=lambda i: future_candles[i].low,
        )

    atr = atr_result.latest or 0.0

    structure_type = structure_definition.structure_type.lower()

    broke_structure = False
    breakout_direction = "none"

    if structure_type == "support":
        if lowest < structure_price:
            broke_structure = True
            breakout_direction = "down"

    elif structure_type == "resistance":
        if highest > structure_price:
            broke_structure = True
            breakout_direction = "up"

    returned_to_structure = any(
        candle.low <= structure_price <= candle.high for candle in future_candles
    )

    if reaction_direction == "up":
        max_favorable_move = upward_move
        max_adverse_move = downward_move
    else:
        max_favorable_move = downward_move
        max_adverse_move = upward_move

    return TouchAnalysis(
        touch_index=touch_index,
        reaction_distance=reaction_distance,
        reaction_atr=(reaction_distance / atr if atr > 0 else 0.0),
        reaction_direction=reaction_direction,
        bars_to_peak=peak_index + 1,
        returned_to_structure=returned_to_structure,
        broke_structure=broke_structure,
        breakout_direction=breakout_direction,
        max_favorable_move=max_favorable_move,
        max_adverse_move=max_adverse_move,
    )
