#python/engine/structure.py

# ============================================================
#  STRUCTURAL EVALUATION ENGINE - STRUCTURE BUILDER
#
#  Takes: StructureInput (manual structure) + OHLCV df
#  Returns: Level with chronological touch + breakout history
#
#  Core rules:
#  - Breakout is a transition event, not a continuous outside state
#  - Touches can be detected via body, wick, or proximity
#  - Reactions are directional and role-aware
#  - Support/resistance can flip after confirmed breakout
# ============================================================

from __future__ import annotations

import math
from dataclasses import asdict

import numpy as np
import pandas as pd

from core.config import (
    BREAKOUT_ATR_EXPANSION,
    BREAKOUT_CONFIRM_BARS,
    BREAKOUT_FOLLOW_THROUGH_BARS,
    BREAKOUT_PREVIOUS_INTERACTION_REQUIRED,
    BREAKOUT_VOLUME_PARTICIPATION,
    MIN_TOUCH_GAP_BARS,
    REACTION_WINDOW,
    SIGNAL_THRESHOLDS,
    TOUCH_DECAY_RATE,
    TOUCH_DECAY_START,
    TOUCH_PROXIMITY_ATR,
    TOUCH_USE_BODY,
    TOUCH_USE_WICKS,
    ZONE_BUFFER_ATR,
    resolve_engine_profile,
)
from core.types import Breakout, Level, StructureInput, Touch


STATE_OUTSIDE_BELOW = "outside_below"
STATE_INSIDE_ZONE = "inside_zone"
STATE_OUTSIDE_ABOVE = "outside_above"


def _safe_float(value, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if np.isfinite(result) else default


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _merged_profile(structure: StructureInput, df: pd.DataFrame) -> dict:
    profile = structure.profile or {}
    user_overrides = structure.user_overrides or {}
    volatility = profile.get("volatility")
    instrument = profile.get("instrument")
    strictness = structure.strictness or profile.get("strictness") or "balanced"
    merged = resolve_engine_profile(
        timeframe=structure.timeframe,
        volatility=volatility,
        instrument=instrument,
        strictness=strictness,
        user_overrides=user_overrides,
    )

    direct_fields = {
        "zone_mode": structure.zone_mode,
        "touch_use_wicks": structure.touch_use_wicks,
        "touch_use_body": structure.touch_use_body,
        "touch_proximity_atr": structure.touch_proximity_atr,
        "reaction_window": structure.reaction_window,
        "breakout_confirm_bars": structure.breakout_confirm_bars,
        "breakout_atr_expansion": structure.breakout_atr_expansion,
        "breakout_volume_participation": structure.breakout_volume_participation,
        "breakout_follow_through_bars": structure.breakout_follow_through_bars,
        "touch_spacing_bars": structure.touch_spacing_bars,
        "zone_buffer_atr": structure.zone_buffer_atr,
        "strictness": structure.strictness,
    }
    for key, value in direct_fields.items():
        if value is not None:
            merged[key] = value

    if merged.get("breakout_confirm_bars") is None:
        merged["breakout_confirm_bars"] = BREAKOUT_CONFIRM_BARS
    if merged.get("reaction_window") is None:
        merged["reaction_window"] = REACTION_WINDOW
    if merged.get("touch_proximity_atr") is None:
        merged["touch_proximity_atr"] = TOUCH_PROXIMITY_ATR
    if merged.get("touch_use_wicks") is None:
        merged["touch_use_wicks"] = TOUCH_USE_WICKS
    if merged.get("touch_use_body") is None:
        merged["touch_use_body"] = TOUCH_USE_BODY
    if merged.get("zone_buffer_atr") is None:
        merged["zone_buffer_atr"] = ZONE_BUFFER_ATR
    if merged.get("breakout_atr_expansion") is None:
        merged["breakout_atr_expansion"] = BREAKOUT_ATR_EXPANSION
    if merged.get("breakout_volume_participation") is None:
        merged["breakout_volume_participation"] = BREAKOUT_VOLUME_PARTICIPATION
    if merged.get("breakout_follow_through_bars") is None:
        merged["breakout_follow_through_bars"] = BREAKOUT_FOLLOW_THROUGH_BARS
    if merged.get("touch_spacing_bars") is None:
        merged["touch_spacing_bars"] = MIN_TOUCH_GAP_BARS
    return merged


def _series_median_atr(df: pd.DataFrame, atr_col: str) -> float:
    if atr_col not in df.columns or df.empty:
        return 1.0
    series = pd.to_numeric(df[atr_col], errors="coerce").replace([np.inf, -np.inf], np.nan)
    value = float(series.median()) if not series.dropna().empty else 1.0
    return max(value, 1e-6)


def _zone_half_width(structure: StructureInput, df: pd.DataFrame, profile: dict, median_atr: float) -> float:
    buffer_atr = _safe_float(profile.get("zone_buffer_atr"), ZONE_BUFFER_ATR)
    mode = str(profile.get("zone_mode") or "atr_symmetric").lower()
    base_half = median_atr * buffer_atr

    close = pd.to_numeric(df["close"], errors="coerce") if "close" in df.columns else pd.Series(dtype=float)
    high = pd.to_numeric(df["high"], errors="coerce") if "high" in df.columns else pd.Series(dtype=float)
    low = pd.to_numeric(df["low"], errors="coerce") if "low" in df.columns else pd.Series(dtype=float)
    price = _safe_float(structure.price)

    distances = (close - price).abs().dropna() if not close.empty else pd.Series(dtype=float)
    range_spread = (high - low).dropna() if not high.empty and not low.empty else pd.Series(dtype=float)

    if mode == "touch_dispersion" and not distances.empty:
        return max(base_half, float(distances.quantile(0.35)))
    if mode == "percentile_cluster" and not distances.empty:
        tight = float(distances.quantile(0.25))
        wide = float(distances.quantile(0.65))
        return max(base_half * 0.8, (tight + wide) / 2.0)
    if mode == "wick_extremes" and not range_spread.empty:
        return max(base_half, float(range_spread.quantile(0.60)) / 2.0)
    if mode == "hybrid":
        pieces = [base_half]
        if not distances.empty:
            pieces.append(float(distances.quantile(0.35)))
        if not range_spread.empty:
            pieces.append(float(range_spread.quantile(0.60)) / 2.0)
        return max(base_half * 0.75, float(np.mean(pieces)))
    return base_half


def _derive_relation(close: float, low: float, high: float) -> str:
    if close < low:
        return STATE_OUTSIDE_BELOW
    if close > high:
        return STATE_OUTSIDE_ABOVE
    return STATE_INSIDE_ZONE


def _touch_direction(close: float, zone_low: float, zone_high: float, relation: str) -> str:
    if relation == STATE_OUTSIDE_ABOVE:
        return "from_above"
    if relation == STATE_OUTSIDE_BELOW:
        return "from_below"
    midpoint = (zone_low + zone_high) / 2
    return "from_above" if close >= midpoint else "from_below"


def _role_for_touch(level: Level, touch_direction: str) -> str:
    if level.input.kind in {"support", "resistance"}:
        return level.input.kind
    return "support" if touch_direction == "from_above" else "resistance"


def _wick_atr(row: pd.Series, atr: float, touch_direction: str) -> float:
    open_ = _safe_float(row.get("open"))
    close = _safe_float(row.get("close"))
    high = _safe_float(row.get("high"))
    low = _safe_float(row.get("low"))
    body_high = max(open_, close)
    body_low = min(open_, close)
    if touch_direction == "from_above":
        wick = body_low - low
    else:
        wick = high - body_high
    return round(max(wick, 0.0) / max(atr, 1e-6), 4)


def _body_overlaps_zone(row: pd.Series, zone_low: float, zone_high: float) -> bool:
    open_ = _safe_float(row.get("open"))
    close = _safe_float(row.get("close"))
    body_high = max(open_, close)
    body_low = min(open_, close)
    return body_high >= zone_low and body_low <= zone_high


def _wick_overlaps_zone(row: pd.Series, zone_low: float, zone_high: float) -> bool:
    low = _safe_float(row.get("low"))
    high = _safe_float(row.get("high"))
    return high >= zone_low and low <= zone_high


def _close_near_zone(close: float, zone_low: float, zone_high: float, atr: float, proximity_atr: float) -> bool:
    if zone_low <= close <= zone_high:
        return True
    distance = min(abs(close - zone_low), abs(close - zone_high))
    return distance <= max(atr, 1e-6) * max(proximity_atr, 0.0)


def _compute_favorable_and_adverse(
    entry: float,
    future_window: pd.DataFrame,
    touch_direction: str,
) -> tuple[float, float]:
    future_high = _safe_float(future_window["high"].max(), entry) if not future_window.empty else entry
    future_low = _safe_float(future_window["low"].min(), entry) if not future_window.empty else entry

    if touch_direction == "from_above":
        favorable = future_high - entry
        adverse = entry - future_low
    else:
        favorable = entry - future_low
        adverse = future_high - entry
    return max(favorable, 0.0), max(adverse, 0.0)


def _touch_independent(level: Level, bar_idx: int, close: float, atr: float, profile: dict) -> bool:
    if level.last_touch_bar is not None:
        if (bar_idx - level.last_touch_bar) < int(profile.get("touch_spacing_bars", MIN_TOUCH_GAP_BARS)):
            return False

    if not level.touches:
        return True

    last_touch = level.touches[-1]
    atr_distance = abs(close - last_touch.price) / max(atr, 1e-6)
    if atr_distance < max(float(profile.get("touch_proximity_atr", TOUCH_PROXIMITY_ATR)), 0.0):
        return False

    return True


def _confirm_breakout(
    df: pd.DataFrame,
    idx: int,
    level: Level,
    direction: str,
    atr: float,
    median_atr: float,
    profile: dict,
) -> tuple[bool, int, float]:
    confirm_bars = int(profile.get("breakout_confirm_bars", BREAKOUT_CONFIRM_BARS))
    follow_through_bars = int(profile.get("breakout_follow_through_bars", BREAKOUT_FOLLOW_THROUGH_BARS))
    expansion_threshold = float(profile.get("breakout_atr_expansion", BREAKOUT_ATR_EXPANSION))
    volume_threshold = float(profile.get("breakout_volume_participation", BREAKOUT_VOLUME_PARTICIPATION))

    future = df.iloc[idx + 1 : idx + 1 + max(confirm_bars, follow_through_bars) + 1]
    if future.empty:
        return False, 0, 0.0

    if direction == "up":
        held = 0
        for _, frow in future.iterrows():
            close = _safe_float(frow.get("close"))
            if close > level.zone_high:
                held += 1
            else:
                break
    else:
        held = 0
        for _, frow in future.iterrows():
            close = _safe_float(frow.get("close"))
            if close < level.zone_low:
                held += 1
            else:
                break

    current_volume = _safe_float(df.iloc[idx].get("volume"), 1.0)
    vol_baseline = float(pd.to_numeric(df["volume"], errors="coerce").replace(0, np.nan).median()) if "volume" in df.columns else 1.0
    volume_participation = current_volume / max(vol_baseline, 1e-6)
    atr_expansion = atr / max(median_atr, 1e-6)

    confirmed = (
        held >= confirm_bars and
        held >= follow_through_bars and
        atr_expansion >= expansion_threshold and
        volume_participation >= volume_threshold
    )
    return confirmed, held, min(1.0, (held / max(confirm_bars, 1)) * 0.4 + min(atr_expansion / max(expansion_threshold, 1e-6), 1.5) * 0.3 + min(volume_participation / max(volume_threshold, 1e-6), 1.5) * 0.3)


def _role_flip(current_role: str, breakout_direction: str) -> str:
    if current_role == "support" and breakout_direction == "down":
        return "resistance"
    if current_role == "resistance" and breakout_direction == "up":
        return "support"
    return current_role


def _state_to_lifecycle(level: Level) -> str:
    touch_count = len(level.touches)
    if level.state == "broken":
        return "broken"
    if level.role_flips > 0:
        return "flipped"
    if any(b.confirmed for b in level.breakouts):
        return "accepted"
    if touch_count <= 1:
        return "fresh"
    avg_reaction = float(np.mean([t.reaction for t in level.touches])) if level.touches else 0.0
    reaction_slope = 0.0
    if touch_count > 1:
        reactions = [t.reaction for t in level.touches]
        reaction_slope = float(np.polyfit(range(len(reactions)), reactions, 1)[0]) if len(reactions) > 1 else 0.0
    if any(t.duration >= 3 for t in level.touches):
        return "absorbing"
    if reaction_slope < 0 or avg_reaction < 0.8:
        return "weakening"
    return "defended"


def build_zone(price: float, atr: float, buffer_multiplier: float) -> tuple[float, float]:
    half = max(atr * buffer_multiplier, 1e-6)
    return price - half, price + half


def build_level(
    structure: StructureInput,
    df: pd.DataFrame,
    atr_col: str = "atr_14",
) -> Level:
    level = Level(input=structure)
    profile = _merged_profile(structure, df)

    median_atr = _series_median_atr(df, atr_col)
    half_width = _zone_half_width(structure, df, profile, median_atr)
    level.zone_low = _safe_float(structure.price) - half_width
    level.zone_high = _safe_float(structure.price) + half_width
    level.current_role = structure.kind if structure.kind in {"support", "resistance"} else "support"
    level.zone_state = STATE_INSIDE_ZONE
    level.state_history = []

    vol_baseline = float(pd.to_numeric(df["volume"], errors="coerce").replace(0, np.nan).median()) if "volume" in df.columns else 1.0
    prev_relation = None
    prev_interaction = False
    prev_close = None

    for i, row in df.iterrows():
        prior_interaction = prev_interaction
        close = _safe_float(row.get("close"))
        atr_v = _safe_float(row.get(atr_col), median_atr)
        atr_v = max(atr_v, 1e-6)
        bar_idx = _safe_int(row.get("idx", i), i)
        relation = _derive_relation(close, level.zone_low, level.zone_high)
        level.state_history.append(relation)

        touch_direction = _touch_direction(close, level.zone_low, level.zone_high, relation)
        touch_role = _role_for_touch(level, touch_direction)
        raw_touch = (
            (profile.get("touch_use_body", True) and _body_overlaps_zone(row, level.zone_low, level.zone_high)) or
            (profile.get("touch_use_wicks", True) and _wick_overlaps_zone(row, level.zone_low, level.zone_high)) or
            _close_near_zone(close, level.zone_low, level.zone_high, atr_v, float(profile.get("touch_proximity_atr", TOUCH_PROXIMITY_ATR)))
        )

        independent = _touch_independent(level, bar_idx, close, atr_v, profile)
        is_touch = raw_touch and independent

        if is_touch:
            future = df.iloc[i + 1 : i + 1 + int(profile.get("reaction_window", REACTION_WINDOW))]
            favorable, adverse = _compute_favorable_and_adverse(close, future, touch_direction)
            wick = _wick_atr(row, atr_v, touch_direction)
            body_high = max(_safe_float(row.get("open")), close)
            body_low = min(_safe_float(row.get("open")), close)
            body_overlap = body_high >= level.zone_low and body_low <= level.zone_high
            duration = 1
            for j in range(i + 1, min(i + 20, len(df))):
                next_close = _safe_float(df.iloc[j].get("close"))
                if level.zone_low <= next_close <= level.zone_high:
                    duration += 1
                else:
                    break

            touch = Touch(
                time=row["datetime"],
                price=close,
                direction=touch_direction,
                atr=atr_v,
                reaction=round(favorable, 4),
                favorable_reaction=round(favorable, 4),
                adverse_excursion=round(adverse, 4),
                wick=round(wick, 4),
                volume=round(_safe_float(row.get("volume"), vol_baseline) / max(vol_baseline, 1e-6), 4),
                duration=duration,
                bar_index=bar_idx,
                zone_state=relation,
                role=touch_role,
            )
            level.touches.append(touch)
            level.last_touch_bar = bar_idx
            prev_interaction = True

        breakout_dir = None
        if prev_close is not None and prior_interaction and prev_relation == STATE_INSIDE_ZONE:
            if prev_close <= level.zone_high and close > level.zone_high and level.current_role == "resistance":
                breakout_dir = "up"
            elif prev_close >= level.zone_low and close < level.zone_low and level.current_role == "support":
                breakout_dir = "down"

        if breakout_dir is not None:
            future = df.iloc[i + 1 : i + 1 + BREAKOUT_CONFIRM_BARS + 1]
            held = 0
            for _, future_row in future.iterrows():
                future_close = _safe_float(future_row["close"])
                if breakout_dir == "up" and future_close > level.zone_high:
                    held += 1
                elif breakout_dir == "down" and future_close < level.zone_low:
                    held += 1
                else:
                    break
            confirmed = held >= BREAKOUT_CONFIRM_BARS
            bo = Breakout(
                time=row["datetime"],
                price=close,
                direction=breakout_dir,
                atr=atr_v,
                close_beyond=True,
                confirmed=confirmed,
                failed=not confirmed,
                bars_held=held,
                transition_from=prev_relation or "",
                transition_to=relation,
                role_before=level.current_role,
                role_after=_role_flip(level.current_role, breakout_dir) if confirmed else level.current_role,
                confirmation_score=1.0 if confirmed else 0.0,
            )
            level.breakouts.append(bo)
            if confirmed:
                level.state = "broken"
                new_role = _role_flip(level.current_role, breakout_dir)
                if new_role != level.current_role:
                    level.current_role = new_role
                    level.role_flips += 1

        prev_relation = relation
        prev_close = close
        if level.state != "broken" and relation == STATE_INSIDE_ZONE:
            level.zone_state = STATE_INSIDE_ZONE
        elif relation == STATE_OUTSIDE_ABOVE:
            level.zone_state = STATE_OUTSIDE_ABOVE
        elif relation == STATE_OUTSIDE_BELOW:
            level.zone_state = STATE_OUTSIDE_BELOW

    level.lifecycle = _state_to_lifecycle(level)
    if level.breakouts and any(bo.confirmed for bo in level.breakouts):
        level.state = "broken" if level.role_flips == 0 else "flipped"
    elif level.touches:
        level.state = "active"

    return level


def _compute_reaction(df: pd.DataFrame, idx: int, atr: float) -> float:
    window = df.iloc[idx + 1 : idx + 1 + REACTION_WINDOW]
    if window.empty or atr == 0:
        return 0.0
    entry = float(df.iloc[idx]["close"])
    up_move = float(window["high"].max()) - entry
    dn_move = entry - float(window["low"].min())
    move = max(up_move, dn_move)
    return round(move / atr, 4)


def _compute_duration(df: pd.DataFrame, idx: int, level: Level) -> int:
    count = 1
    for j in range(idx + 1, min(idx + 20, len(df))):
        p = float(df.iloc[j]["close"])
        if level.zone_low <= p <= level.zone_high:
            count += 1
        else:
            break
    return count


def _check_flip(level: Level, price: float):
    mid = (level.zone_low + level.zone_high) / 2
    if level.input.kind == "support" and price < level.zone_low:
        level.input.kind = "resistance"
        level.role_flips += 1
    elif level.input.kind == "resistance" and price > level.zone_high:
        level.input.kind = "support"
        level.role_flips += 1


def _last_breakout_bar(level: Level, df: pd.DataFrame) -> int:
    if not level.breakouts:
        return -999
    last_time = level.breakouts[-1].time
    match = df[df["datetime"] == last_time]
    if match.empty:
        return -999
    return int(match.iloc[0].get("idx", -999))


def apply_decay(level: Level) -> float:
    n = len(level.touches)
    if n <= TOUCH_DECAY_START:
        return 1.0
    return TOUCH_DECAY_RATE ** (n - TOUCH_DECAY_START)


def compute_strength(level: Level) -> float:
    if not level.touches:
        return 0.0

    decay = apply_decay(level)
    reactions = [getattr(t, "reaction", 0.5) for t in level.touches]
    wicks = [getattr(t, "wick", 0.5) for t in level.touches]

    avg_reaction = float(np.mean(reactions)) if reactions else 0.0
    avg_wick = float(np.mean(wicks)) if wicks else 0.0

    touch_penalty = max(0.0, (len(level.touches) - 5) * 0.05)
    flip_penalty = level.role_flips * 0.1

    strength = (0.5 * min(avg_reaction / 3.0, 1.0) + 0.3 * min(avg_wick / 2.0, 1.0) + 0.2)
    strength *= decay
    strength -= touch_penalty
    strength -= flip_penalty

    return max(0.0, min(1.0, strength))


def export_level(level: Level) -> dict:
    strength = compute_strength(level)
    return {
        "type": level.input.kind,
        "strength": strength,
        "touch_count": len(level.touches),
        "role_flips": level.role_flips,
        "state": level.state,
        "avg_reaction": float(np.mean([t.reaction for t in level.touches])) if level.touches else 0.0,
        "avg_wick": float(np.mean([t.wick for t in level.touches])) if level.touches else 0.0,
        "decay": apply_decay(level),
        "behavior": "strong" if strength > 0.7 else "weak" if strength < 0.4 else "neutral",
        "liquidity_state": "absorption" if len(level.touches) > 8 else "fresh",
    }
