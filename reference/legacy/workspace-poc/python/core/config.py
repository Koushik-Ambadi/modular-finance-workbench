#python/core/config.py

# ============================================================
#  STRUCTURAL EVALUATION ENGINE — CONFIG
#  All thresholds named. No magic numbers in logic files.
#  Timeframe multipliers allow dynamic scaling.
# ============================================================

# --- ATR ---
ATR_WINDOW_FAST = 14
ATR_WINDOW_SLOW = 50

# --- ZONE ---
ZONE_BUFFER_ATR = 0.5          # zone half-width = ATR * this
TOUCH_USE_WICKS = True
TOUCH_USE_BODY = True
TOUCH_PROXIMITY_ATR = 0.25

# --- TOUCH DECAY ---
TOUCH_DECAY_START = 3          # decay begins after N touches
TOUCH_DECAY_RATE = 0.92        # per-touch multiplier after start

# --- REACTION ---
REACTION_WINDOW = 5            # bars to measure post-touch reaction

# --- SPACING ---
# Minimum bars between two touches to count as independent
MIN_TOUCH_GAP_BARS = 1

# --- BREAKOUT ---
BREAKOUT_CONFIRM_BARS = 3      # bars to hold beyond zone to confirm
BREAKOUT_ATR_EXPANSION = 1.0
BREAKOUT_VOLUME_PARTICIPATION = 1.0
BREAKOUT_FOLLOW_THROUGH_BARS = 2
BREAKOUT_PREVIOUS_INTERACTION_REQUIRED = True

# --- ZONE MODES ---
ZONE_CONSTRUCTION_MODES = {
    "atr_symmetric",
    "touch_dispersion",
    "percentile_cluster",
    "wick_extremes",
    "hybrid",
}

# --- STRICTNESS PRESETS ---
STRICTNESS_PRESETS = {
    "aggressive": {
        "touch_proximity_atr": 0.40,
        "breakout_confirm_bars": 2,
        "touch_spacing_bars": 1,
        "zone_buffer_atr": 0.22,
        "breakout_atr_expansion": 0.9,
        "breakout_volume_participation": 0.9,
        "reaction_window": 3,
    },
    "balanced": {
        "touch_proximity_atr": 0.25,
        "breakout_confirm_bars": 3,
        "touch_spacing_bars": 2,
        "zone_buffer_atr": 0.20,
        "breakout_atr_expansion": 1.0,
        "breakout_volume_participation": 1.0,
        "reaction_window": 5,
    },
    "conservative": {
        "touch_proximity_atr": 0.18,
        "breakout_confirm_bars": 4,
        "touch_spacing_bars": 3,
        "zone_buffer_atr": 0.28,
        "breakout_atr_expansion": 1.15,
        "breakout_volume_participation": 1.1,
        "reaction_window": 7,
    },
}

# --- TIMEFRAME PROFILES ---
TIMEFRAME_PROFILES = {
    "1m": {"reaction_window": 2, "breakout_confirm_bars": 1, "touch_spacing_bars": 1, "zone_buffer_atr": 0.20},
    "5m": {"reaction_window": 3, "breakout_confirm_bars": 1, "touch_spacing_bars": 1, "zone_buffer_atr": 0.22},
    "15m": {"reaction_window": 3, "breakout_confirm_bars": 1, "touch_spacing_bars": 1, "zone_buffer_atr": 0.25},
    "30m": {"reaction_window": 4, "breakout_confirm_bars": 2, "touch_spacing_bars": 1, "zone_buffer_atr": 0.28},
    "1h": {"reaction_window": 4, "breakout_confirm_bars": 2, "touch_spacing_bars": 2, "zone_buffer_atr": 0.30},
    "4h": {"reaction_window": 5, "breakout_confirm_bars": 2, "touch_spacing_bars": 2, "zone_buffer_atr": 0.40},
    "1d": {"reaction_window": 5, "breakout_confirm_bars": 3, "touch_spacing_bars": 2, "zone_buffer_atr": 0.18},
    "1w": {"reaction_window": 8, "breakout_confirm_bars": 3, "touch_spacing_bars": 3, "zone_buffer_atr": 0.60},
    "1M": {"reaction_window": 12, "breakout_confirm_bars": 4, "touch_spacing_bars": 4, "zone_buffer_atr": 0.75},
}

# --- VOLATILITY PROFILES ---
VOLATILITY_PROFILES = {
    "low": {"zone_buffer_atr": 0.70, "touch_proximity_atr": 0.30},
    "normal": {"zone_buffer_atr": 0.50, "touch_proximity_atr": 0.25},
    "high": {"zone_buffer_atr": 0.35, "touch_proximity_atr": 0.20},
}

# --- TIMEFRAME ROLES ---
TIMEFRAME_ROLES = {
    "1w": "macro_regime",
    "1m": "macro_regime",
    "1d": "primary",
    "1h": "execution",
    "4h": "execution",
    "15m": "execution",
    "5m": "execution",
    "1m": "execution",
    "1M": "macro_regime",
}

# --- TIMEFRAME WEIGHTS ---
# Used to weight level importance across timeframes (higher = heavier)
TIMEFRAME_WEIGHT = {
    "1m":  0.05,
    "5m":  0.10,
    "15m": 0.20,
    "30m": 0.30,
    "1h":  0.40,
    "4h":  0.60,
    "1d":  0.80,
    "1W":  1.00,
    "1M":  1.20,
}

# --- GROWW WEEKLY CANDLE ---
# Groww groups Mon 09:15 → Fri 15:30 IST as one weekly candle.
# We align on Monday as week start for resampling.
GROWW_WEEK_START = "W-MON"

# --- SIGNAL THRESHOLDS (all named, no inline literals) ---
SIGNAL_THRESHOLDS = {
    # reaction
    "low_reaction_atr_multiple": 1.0,       # avg reaction below this → low reaction zone
    "strong_reaction_atr_multiple": 2.0,    # avg reaction above this → strong zone

    # touch count bands (raw — LLM interprets meaning)
    "touch_fresh_max": 3,
    "touch_tested_max": 6,
    "touch_mature_max": 10,
    # above mature_max → overtested

    # clustering (0=spread out, 1=all at once)
    "clustering_tight": 0.7,
    "clustering_loose": 0.3,

    # wick
    "wick_dominance_strong": 0.6,    # >60% of touches have wick > 1 ATR

    # cleanliness
    "cleanliness_high": 0.7,
    "cleanliness_low": 0.4,

    # decay
    "decay_healthy": 0.7,
    "decay_degraded": 0.4,

    # volume
    "volume_spike": 1.5,     # relative to baseline (1.0 = avg)
    "volume_dry": 0.6,

    # spacing gaps (in bars — timeframe dependent)
    "gap_significant_bars": 20,   # a gap this big = level was "rested"
}


def deep_merge_dicts(base: dict, override: dict | None) -> dict:
    result = dict(base)
    if not override:
        return result
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge_dicts(result[key], value)
        else:
            result[key] = value
    return result


def timeframe_profile_key(timeframe: str | None) -> str:
    raw = str(timeframe or "1d").strip()
    if raw in TIMEFRAME_PROFILES:
        return raw
    lowered = raw.lower()
    if lowered in TIMEFRAME_PROFILES:
        return lowered
    return lowered


def resolve_engine_profile(
    timeframe: str | None = None,
    volatility: str | None = None,
    instrument: str | None = None,
    strictness: str | None = None,
    user_overrides: dict | None = None,
) -> dict:
    profile = {
        "zone_mode": "atr_symmetric",
        "touch_use_wicks": TOUCH_USE_WICKS,
        "touch_use_body": TOUCH_USE_BODY,
        "touch_proximity_atr": TOUCH_PROXIMITY_ATR,
        "reaction_window": REACTION_WINDOW,
        "breakout_confirm_bars": BREAKOUT_CONFIRM_BARS,
        "breakout_atr_expansion": BREAKOUT_ATR_EXPANSION,
        "breakout_volume_participation": BREAKOUT_VOLUME_PARTICIPATION,
        "breakout_follow_through_bars": BREAKOUT_FOLLOW_THROUGH_BARS,
        "touch_spacing_bars": MIN_TOUCH_GAP_BARS,
        "zone_buffer_atr": ZONE_BUFFER_ATR,
        "strictness": "balanced",
        "score_weights": {
            "reaction_component": 0.30,
            "wick_component": 0.15,
            "breakout_component": 0.20,
            "cleanliness_component": 0.15,
            "decay_component": 0.10,
            "volume_component": 0.10,
        },
        "state_names": {
            "outside_below": "outside_below",
            "inside_zone": "inside_zone",
            "outside_above": "outside_above",
            "fresh": "fresh",
            "defended": "defended",
            "weakening": "weakening",
            "absorbing": "absorbing",
            "broken": "broken",
            "flipped": "flipped",
            "accepted": "accepted",
        },
    }

    tf_key = timeframe_profile_key(timeframe)
    profile = deep_merge_dicts(profile, TIMEFRAME_PROFILES.get(tf_key))
    profile = deep_merge_dicts(profile, VOLATILITY_PROFILES.get(str(volatility).lower(), None) if volatility else None)
    if strictness and strictness.lower() in STRICTNESS_PRESETS:
        profile = deep_merge_dicts(profile, STRICTNESS_PRESETS[strictness.lower()])
        profile["strictness"] = strictness.lower()
    if instrument:
        # Placeholder for instrument-specific overrides, if any are later loaded.
        profile = deep_merge_dicts(profile, {})
    profile = deep_merge_dicts(profile, user_overrides or {})
    return profile
