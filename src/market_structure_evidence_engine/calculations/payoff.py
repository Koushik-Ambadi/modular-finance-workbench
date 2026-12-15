"""Position payoff ladder, Chandelier ATR trailing stop, and SL-L order buffer math."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from ..models import OHLCVBar
from .atr import wilder_atr


def _round_to_tick(price: float, tick_size: float) -> float:
    steps = round(price / tick_size)
    return round(steps * tick_size, 6)


def compute_position_payoff_ladder(
    open_quantity: float,
    cost_basis: float,
    current_price: float,
    milestone_levels: Sequence[dict[str, Any] | float] | None = None,
    bars: Sequence[OHLCVBar] | None = None,
    atr_value: float | None = None,
    atr_period: int = 14,
    intended_stop_price: float | None = None,
    chandelier_window: int = 22,
    chandelier_atr_mult: float = 3.0,
    tick_size: float = 0.05,
    buffer_atr_mult: float = 0.25,
    stop_buffer_ticks: int = 2,
    symbol: str | None = None,
) -> dict[str, Any]:
    """Compute position P&L payoff ladder, Chandelier ATR trailing stop, and SL-L trigger/limit buffer."""
    if open_quantity < 0.0:
        raise ValueError("open_quantity must be non-negative")
    if cost_basis < 0.0:
        raise ValueError("cost_basis must be non-negative")
    if current_price <= 0.0:
        raise ValueError("current_price must be positive")
    if tick_size <= 0.0:
        raise ValueError("tick_size must be positive")
    if chandelier_window < 1 or atr_period < 1:
        raise ValueError("chandelier_window and atr_period must be at least 1")

    resolved_atr = atr_value
    if resolved_atr is None and bars:
        atr_series = wilder_atr(bars, atr_period)
        resolved_atr = atr_series[-1]

    cost_value = open_quantity * cost_basis
    current_value = open_quantity * current_price
    unrealized_pnl = current_value - cost_value
    unrealized_pnl_pct = ((current_price / cost_basis) - 1.0) * 100.0 if cost_basis > 0.0 else None
    breakeven_required_pct = ((cost_basis / current_price) - 1.0) * 100.0 if cost_basis > 0.0 else None

    # Chandelier ATR trailing stop
    chandelier_block: dict[str, Any] | None = None
    if bars and len(bars) >= chandelier_window and resolved_atr is not None and resolved_atr > 0.0:
        tail = bars[-chandelier_window:]
        highest_high = max(float(b.high) for b in tail)
        lowest_low = min(float(b.low) for b in tail)
        long_stop = highest_high - chandelier_atr_mult * resolved_atr
        short_stop = lowest_low + chandelier_atr_mult * resolved_atr
        chandelier_block = {
            "window": chandelier_window,
            "atr_period": atr_period,
            "atr_value": resolved_atr,
            "atr_mult": chandelier_atr_mult,
            "highest_high": highest_high,
            "lowest_low": lowest_low,
            "long_trailing_stop": long_stop,
            "short_trailing_stop": short_stop,
            "distance_to_long_stop_pct": ((current_price - long_stop) / current_price) * 100.0,
            "distance_to_long_stop_atr": (current_price - long_stop) / resolved_atr,
        }

    # Determine reference stop for downside / SL-L buffer
    ref_stop = intended_stop_price
    if ref_stop is None and chandelier_block is not None:
        ref_stop = chandelier_block["long_trailing_stop"]

    order_buffer_block: dict[str, Any] | None = None
    if ref_stop is not None and ref_stop > 0.0:
        trigger_price = _round_to_tick(ref_stop, tick_size)
        atr_buf = (buffer_atr_mult * resolved_atr) if (resolved_atr is not None and resolved_atr > 0.0) else 0.0
        min_tick_buf = stop_buffer_ticks * tick_size
        raw_buf = max(atr_buf, min_tick_buf)
        buf_ticks = max(stop_buffer_ticks, int(math.ceil(raw_buf / tick_size)))
        limit_buffer = round(buf_ticks * tick_size, 6)
        sell_limit_price = round(max(tick_size, trigger_price - limit_buffer), 6)
        buy_limit_price = round(trigger_price + limit_buffer, 6)
        order_buffer_block = {
            "intended_stop_price": ref_stop,
            "tick_size": tick_size,
            "trigger_price": trigger_price,
            "buffer_points": limit_buffer,
            "buffer_ticks": buf_ticks,
            "buffer_pct": (limit_buffer / trigger_price) * 100.0 if trigger_price > 0.0 else None,
            "sell_limit_price": sell_limit_price,
            "buy_limit_price": buy_limit_price,
        }

    # Build milestone levels
    resolved_milestones: list[tuple[str, float]] = []
    if milestone_levels is not None:
        for idx, item in enumerate(milestone_levels):
            if isinstance(item, dict):
                label = str(item.get("label", f"level_{idx + 1}"))
                price = float(item["price"])
            else:
                price = float(item)
                label = f"level_{price:.2f}"
            if price > 0.0:
                resolved_milestones.append((label, price))
    else:
        if cost_basis > 0.0:
            resolved_milestones.append(("cost_basis", cost_basis))
        if ref_stop is not None and ref_stop > 0.0:
            resolved_milestones.append(("stop_reference", ref_stop))
        if bars:
            closes = [float(b.close) for b in bars]
            if len(closes) >= 20:
                resolved_milestones.append(("sma_20", sum(closes[-20:]) / 20.0))
                resolved_milestones.append(("high_20d", max(float(b.high) for b in bars[-20:])))
                resolved_milestones.append(("low_20d", min(float(b.low) for b in bars[-20:])))
            if len(bars) >= 252:
                resolved_milestones.append(("high_252d", max(float(b.high) for b in bars[-252:])))

    resolved_milestones.sort(key=lambda pair: pair[1])

    downside_risk = (current_price - ref_stop) if (ref_stop is not None and current_price > ref_stop) else None
    ladder: list[dict[str, Any]] = []
    for label, lvl_price in resolved_milestones:
        pos_val = open_quantity * lvl_price
        pnl = pos_val - cost_value
        pct_vs_cost = ((lvl_price / cost_basis) - 1.0) * 100.0 if cost_basis > 0.0 else None
        dist_pts = lvl_price - current_price
        dist_pct = (dist_pts / current_price) * 100.0
        dist_atr = (dist_pts / resolved_atr) if (resolved_atr is not None and resolved_atr > 0.0) else None
        upside_downside = (
            (dist_pts / downside_risk)
            if (downside_risk is not None and downside_risk > 0.0 and dist_pts > 0.0)
            else None
        )
        ladder.append(
            {
                "label": label,
                "level_price": lvl_price,
                "position_value": pos_val,
                "unrealized_pnl": pnl,
                "pct_vs_cost": pct_vs_cost,
                "distance_points": dist_pts,
                "distance_pct": dist_pct,
                "distance_atr": dist_atr,
                "upside_to_downside_ratio": upside_downside,
            }
        )

    return {
        "symbol": symbol,
        "position_snapshot": {
            "open_quantity": open_quantity,
            "cost_basis": cost_basis,
            "current_price": current_price,
            "cost_value": cost_value,
            "current_value": current_value,
            "unrealized_pnl": unrealized_pnl,
            "unrealized_pnl_pct": unrealized_pnl_pct,
            "breakeven_required_pct": breakeven_required_pct,
            "atr_value": resolved_atr,
        },
        "atr_trailing_stop": chandelier_block,
        "execution_order_buffer": order_buffer_block,
        "payoff_ladder": ladder,
        "methods": ["position-payoff-ladder-v1"],
        "limitations": [
            "Payoff calculations are gross arithmetic projections excluding brokerage, STT, taxes, and slippage.",
        ],
    }
