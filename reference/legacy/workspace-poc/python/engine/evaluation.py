#python/engine/evaluation.py

# ============================================================
#  STRUCTURAL EVALUATION ENGINE — EVALUATION
#
#  DESIGN PHILOSOPHY:
#  - Emit RAW series alongside aggregates everywhere
#  - No hardcoded pass/fail conclusions
#  - Thresholds from config, named, not inline literals
#  - Output is structured for LLM consumption:
#      every metric has a "raw" series + "stats" dict
#  - Signals are OBSERVATIONS, not decisions
# ============================================================

import numpy as np
from typing import List

from core.types import Level, Touch, Breakout
from core.config import SIGNAL_THRESHOLDS as THR, TIMEFRAME_WEIGHT, TOUCH_DECAY_RATE, TOUCH_DECAY_START


# ═══════════════════════════════════════════════════════════
#  TOUCH METRICS
# ═══════════════════════════════════════════════════════════

def evaluate_touches(touches: List[Touch]) -> dict:
    n = len(touches)
    if n == 0:
        return {"count": 0, "raw": [], "stats": {}, "band": "none"}

    # ── Time gaps between touches (in bars) ──────────────────
    bar_indices = [t.bar_index for t in touches]
    gaps = [bar_indices[i+1] - bar_indices[i] for i in range(len(bar_indices)-1)]

    # ── Touch band (raw count range, no judgment) ────────────
    # boundaries are inclusive; overtested = strictly above mature_max
    if n <= THR["touch_fresh_max"]:
        band = "fresh"
    elif n <= THR["touch_tested_max"]:
        band = "tested"
    elif n <= THR["touch_mature_max"]:
        band = "mature"
    else:
        band = "overtested"  # n > touch_mature_max

    # ── Clustering: inverse of gap std dev (normalized) ──────
    clustering = float(1 / (1 + np.std(gaps))) if gaps else None

    # ── Rest periods: gaps larger than threshold ──────────────
    significant_gap = THR["gap_significant_bars"]
    rest_periods = [g for g in gaps if g >= significant_gap]

    return {
        "count": n,
        "band": band,                    # fresh / tested / mature / overtested
        "raw": {
            "bar_indices": bar_indices,
            "gaps_bars":   gaps,         # bar distance between consecutive touches
            "timestamps":  [str(t.time) for t in touches],
            "prices":      [t.price for t in touches],
        },
        "stats": {
            "gap_mean":         float(np.mean(gaps)) if gaps else None,
            "gap_std":          float(np.std(gaps))  if gaps else None,
            "gap_min":          float(np.min(gaps))  if gaps else None,
            "gap_max":          float(np.max(gaps))  if gaps else None,
            "clustering":       clustering,
            "rest_periods":     len(rest_periods),   # how many times level "rested"
            "max_rest_bars":    int(max(rest_periods)) if rest_periods else 0,
        }
    }


# ═══════════════════════════════════════════════════════════
#  REACTION METRICS  ← core of your level quality signal
# ═══════════════════════════════════════════════════════════

def evaluate_reactions(touches: List[Touch]) -> dict:
    """
    Reaction is the most important metric — this section
    emits the FULL chronological series so your LLM can see
    exactly how the level's reaction strength evolved over time.
    """
    if not touches:
        return {"raw": [], "stats": {}, "trend": {}, "momentum": {}}

    reactions = [t.reaction for t in touches]
    n = len(reactions)

    # ── Trend via linear regression ──────────────────────────
    slope = float(np.polyfit(range(n), reactions, 1)[0]) if n > 1 else 0.0

    # ── Rolling windows (last 3 vs prior) ────────────────────
    if n >= 6:
        recent_avg = float(np.mean(reactions[-3:]))
        prior_avg  = float(np.mean(reactions[-6:-3]))
        momentum   = recent_avg - prior_avg
    elif n >= 3:
        recent_avg = float(np.mean(reactions[-3:]))
        prior_avg  = float(np.mean(reactions[:-3])) if n > 3 else None
        momentum   = (recent_avg - prior_avg) if prior_avg is not None else None
    else:
        recent_avg = float(np.mean(reactions))
        prior_avg  = None
        momentum   = None

    # ── Per-touch context for LLM ────────────────────────────
    touch_series = [
        {
            "time":      str(t.time),
            "price":     t.price,
            "reaction":  t.reaction,
            "atr":       t.atr,
            "reaction_atr_normalized": round(t.reaction, 4),  # already in ATR units
            "volume":    t.volume,
            "wick":      t.wick,
        }
        for t in touches
    ]

    return {
        "raw": touch_series,        # FULL chronological series — LLM reads this
        "stats": {
            "avg":       float(np.mean(reactions)),
            "max":       float(np.max(reactions)),
            "min":       float(np.min(reactions)),
            "std":       float(np.std(reactions)),
            "first":     reactions[0],
            "last":      reactions[-1],
            "delta_first_to_last": reactions[-1] - reactions[0],
        },
        "trend": {
            "slope":        slope,         # negative = weakening over time
            "direction":    "weakening" if slope < 0 else "strengthening" if slope > 0 else "flat",
            "recent_avg_3": recent_avg,
            "prior_avg_3":  prior_avg,
        },
        "momentum": {
            "delta_recent_vs_prior": momentum,  # negative = recent touches weaker
            "interpretation_hint":  (
                "recent touches weaker than prior" if momentum is not None and momentum < 0
                else "recent touches stronger than prior" if momentum is not None and momentum > 0
                else "insufficient data"
            )
        }
    }


# ═══════════════════════════════════════════════════════════
#  WICK METRICS
# ═══════════════════════════════════════════════════════════

def evaluate_wicks(touches: List[Touch]) -> dict:
    if not touches:
        return {"raw": [], "stats": {}}

    wicks = [t.wick for t in touches]

    # wick > 1.0 ATR = meaningful rejection candle
    dominance_threshold = 1.0
    dominant_count = sum(1 for w in wicks if w > dominance_threshold)

    return {
        "raw": [{"time": str(t.time), "wick_atr": t.wick, "price": t.price} for t in touches],
        "stats": {
            "avg_wick_atr":      float(np.mean(wicks)),
            "max_wick_atr":      float(np.max(wicks)),
            "wick_dominance":    dominant_count / len(wicks),  # fraction with strong wick
            "dominant_count":    dominant_count,
            "total":             len(wicks),
        }
    }


# ═══════════════════════════════════════════════════════════
#  VOLUME METRICS
# ═══════════════════════════════════════════════════════════

def evaluate_volume(touches: List[Touch]) -> dict:
    if not touches:
        return {"raw": [], "stats": {}}

    volumes = [t.volume for t in touches]   # already relative (1.0 = baseline)

    spikes  = sum(1 for v in volumes if v >= THR["volume_spike"])
    dry     = sum(1 for v in volumes if v <= THR["volume_dry"])

    return {
        "raw": [{"time": str(t.time), "volume_rel": t.volume, "price": t.price} for t in touches],
        "stats": {
            "avg_rel":      float(np.mean(volumes)),
            "max_rel":      float(np.max(volumes)),
            "min_rel":      float(np.min(volumes)),
            "spike_count":  spikes,      # touches with notably high volume
            "dry_count":    dry,         # touches with notably low volume
            "spike_frac":   spikes / len(volumes),
            "dry_frac":     dry   / len(volumes),
        },
        "note": "volume_rel: 1.0 = median volume of observation window"
    }


# ═══════════════════════════════════════════════════════════
#  DECAY METRICS
# ═══════════════════════════════════════════════════════════

def evaluate_decay(touches: List[Touch]) -> dict:
    from core.config import TOUCH_DECAY_START, TOUCH_DECAY_RATE

    n = len(touches)
    if n == 0:
        return {"decay_factor": 1.0, "fatigue_touches": 0, "stats": {}}

    decay_steps = max(0, n - TOUCH_DECAY_START)
    decay_factor = TOUCH_DECAY_RATE ** decay_steps

    # Per-touch decay series so LLM can see curve shape
    decay_series = []
    for i in range(n):
        steps = max(0, (i + 1) - TOUCH_DECAY_START)
        decay_series.append(round(TOUCH_DECAY_RATE ** steps, 4))

    return {
        "decay_factor":    round(float(decay_factor), 4),
        "fatigue_touches": max(0, n - TOUCH_DECAY_START),
        "decay_rate":      TOUCH_DECAY_RATE,
        "decay_start_n":   TOUCH_DECAY_START,
        "raw_series":      decay_series,     # decay value at each touch — shows curve
        "stats": {
            "current_weight":  round(float(decay_factor), 4),
            "pct_of_fresh":    round(float(decay_factor) * 100, 1),  # % of original strength
        }
    }


# ═══════════════════════════════════════════════════════════
#  ABSORPTION / TIME METRICS
# ═══════════════════════════════════════════════════════════

def evaluate_absorption(touches: List[Touch]) -> dict:
    if not touches:
        return {"raw": [], "stats": {}, "absorption_detected": False}

    durations = [t.duration for t in touches]

    # absorption = price spending multiple bars at level without bouncing
    absorption_threshold = 3   # bars
    absorbed = [d for d in durations if d >= absorption_threshold]

    return {
        "raw": [{"time": str(t.time), "duration_bars": t.duration} for t in touches],
        "stats": {
            "avg_duration":     float(np.mean(durations)),
            "max_duration":     int(np.max(durations)),
            "absorption_count": len(absorbed),
            "absorption_frac":  len(absorbed) / len(durations),
        },
        "absorption_detected": len(absorbed) > 0,
        "note": f"absorption = close staying in zone for >= {absorption_threshold} bars"
    }


# ═══════════════════════════════════════════════════════════
#  CLEANLINESS
# ═══════════════════════════════════════════════════════════

def evaluate_cleanliness(touches: List[Touch]) -> dict:
    """
    How consistent is the reaction quality?
    Low variance = clean, predictable level.
    High variance = noisy, unreliable level.
    """
    if not touches:
        return {"cleanliness": None, "stats": {}}

    reactions = [t.reaction for t in touches]
    variance   = float(np.std(reactions))
    cleanliness = float(1 / (1 + variance))

    return {
        "cleanliness":  round(cleanliness, 4),
        "note": "1.0 = perfectly consistent reactions, 0.0 = chaotic",
        "stats": {
            "reaction_std": round(variance, 4),
            "cv":           round(variance / np.mean(reactions), 4) if np.mean(reactions) > 0 else None,
            # coefficient of variation — normalized measure of dispersion
        }
    }


# ═══════════════════════════════════════════════════════════
#  BREAKOUT METRICS
# ═══════════════════════════════════════════════════════════

def evaluate_breakouts(breakouts: List[Breakout]) -> dict:
    if not breakouts:
        return {"attempts": 0, "raw": [], "stats": {}}

    attempts   = len(breakouts)
    confirmed  = [b for b in breakouts if b.confirmed]
    failed     = [b for b in breakouts if b.failed]
    ambiguous  = [b for b in breakouts if not b.confirmed and not b.failed]

    return {
        "attempts":  attempts,
        "raw": [
            {
                "time":         str(b.time),
                "price":        b.price,
                "direction":    b.direction,
                "close_beyond": b.close_beyond,
                "confirmed":    b.confirmed,
                "failed":       b.failed,
                "bars_held":    b.bars_held,
                "atr":          b.atr,
            }
            for b in breakouts
        ],
        "stats": {
            "confirmed_count":  len(confirmed),
            "failed_count":     len(failed),
            "ambiguous_count":  len(ambiguous),
            "failure_rate":     len(failed)    / attempts,
            "confirm_rate":     len(confirmed) / attempts,
        }
    }


# ═══════════════════════════════════════════════════════════
#  ROLE FLIP HISTORY
# ═══════════════════════════════════════════════════════════

def evaluate_role_flips(level: Level) -> dict:
    return {
        "flip_count": level.role_flips,
        "current_role": level.input.kind,
        "note": "role flips = confirmed breakouts that changed S↔R; more flips = contested, ambiguous zone"
    }


# ═══════════════════════════════════════════════════════════
#  STRENGTH SCORE  (one number, fully explained)
# ═══════════════════════════════════════════════════════════

def compute_strength_score(level: Level) -> dict:
    """
    A composite score with all components exposed.
    Not a decision — a weighted summary of the metrics.
    Your LLM should use this alongside raw metrics, not instead of them.
    """
    touches = level.touches
    if not touches:
        return {"score": 0.0, "label": "weak", "components": {}}

    reactions = [t.reaction for t in touches]
    wicks = [t.wick for t in touches]
    volumes = [t.volume for t in touches]
    n = len(touches)

    avg_reaction = float(np.mean(reactions)) if reactions else 0.0
    avg_wick = float(np.mean(wicks)) if wicks else 0.0
    avg_volume = float(np.mean(volumes)) if volumes else 1.0

    reaction_component = min(avg_reaction / 3.0, 1.0)
    wick_component = min(avg_wick / 2.0, 1.0)
    breakout_attempts = len(level.breakouts)
    breakout_confirmed = sum(1 for b in level.breakouts if b.confirmed)
    breakout_failed = sum(1 for b in level.breakouts if b.failed)
    breakout_component = 0.0
    if breakout_attempts:
        breakout_component = max(0.0, min(1.0, ((breakout_confirmed - breakout_failed) / breakout_attempts + 1.0) / 2.0))

    cleanliness_component = max(0.0, min(1.0, float(1 / (1 + np.std(reactions))) if reactions else 0.0))
    decay_component = TOUCH_DECAY_RATE ** max(0, n - TOUCH_DECAY_START)
    volume_component = max(0.0, min(1.0, avg_volume / THR["volume_spike"]))

    flip_penalty = level.role_flips * 0.1
    touch_penalty = max(0.0, (n - 5) * 0.05)
    tf_weight = TIMEFRAME_WEIGHT.get(level.input.timeframe, 0.5)

    raw_score = (
        0.30 * reaction_component +
        0.15 * wick_component +
        0.20 * breakout_component +
        0.15 * cleanliness_component +
        0.10 * decay_component +
        0.10 * volume_component +
        0.20
    )

    score = raw_score * tf_weight
    score = score - flip_penalty - touch_penalty
    score = round(max(0.0, min(1.0, score)), 4)

    return {
        "score": score,
        "label": "strong" if score > 0.7 else "weak" if score < 0.4 else "moderate",
        "components": {
            "reaction_component": round(reaction_component, 4),
            "wick_component": round(wick_component, 4),
            "breakout_component": round(breakout_component, 4),
            "cleanliness_component": round(cleanliness_component, 4),
            "decay_component": round(decay_component, 4),
            "volume_component": round(volume_component, 4),
            "avg_reaction_input": round(avg_reaction, 4),
            "avg_wick_input": round(avg_wick, 4),
            "avg_volume_input": round(avg_volume, 4),
            "raw_score": round(raw_score, 4),
            "tf_weight_applied": tf_weight,
            "flip_penalty": round(flip_penalty, 4),
            "touch_penalty": round(touch_penalty, 4),
        },
        "note": "score is one composite number — always cross-check with raw reaction series and cleanliness",
    }


# ═══════════════════════════════════════════════════════════
#  SIGNALS  (observations only, no decisions)
# ═══════════════════════════════════════════════════════════

def generate_signals(metrics: dict) -> List[dict]:
    """
    Each signal is a named observation with the value that triggered it
    and the threshold used. No 'buy' / 'sell' / 'valid' / 'invalid'.
    Your LLM interprets these in context of your other layers.
    """
    signals = []

    def sig(name, observation, value, threshold=None):
        signals.append({
            "signal":      name,
            "observation": observation,
            "value":       value,
            "threshold":   threshold,
        })

    r = metrics.get("reaction") or {}
    t = metrics.get("touch") or {}
    d = metrics.get("decay") or {}
    v = metrics.get("volume") or {}
    bo = metrics.get("breakout") or {}
    cl = metrics.get("cleanliness") or {}
    ab = metrics.get("absorption") or {}

    trend = r.get("trend") or {}
    slope = trend.get("slope", 0.0)
    if slope is None:
        slope = 0.0
    if slope < -0.05:
        sig(
            "reaction_weakening",
            "reaction strength has declined across successive touches",
            round(slope, 4),
            threshold=-0.05,
        )
    elif slope > 0.05:
        sig(
            "reaction_strengthening",
            "reaction strength has increased across successive touches",
            round(slope, 4),
            threshold=0.05,
        )

    mom = (r.get("momentum") or {}).get("delta_recent_vs_prior")
    if mom is not None and mom < -0.5:
        sig(
            "momentum_fading",
            "last 3 touch reactions materially weaker than preceding 3",
            round(mom, 4),
            threshold=-0.5,
        )

    if t.get("band") == "overtested":
        sig(
            "overtested_level",
            f"touch count {t.get('count', 0)} exceeds mature band threshold {THR['touch_mature_max']}",
            t.get("count", 0),
            threshold=THR["touch_mature_max"],
        )

    if d.get("decay_factor", 1.0) < 0.4:
        sig(
            "heavy_decay",
            f"level has decayed to {d.get('stats', {}).get('pct_of_fresh', 100)}% of fresh strength",
            d.get("decay_factor", 1.0),
            threshold=0.4,
        )

    if v.get("stats", {}).get("dry_frac", 0.0) > 0.6:
        sig(
            "low_volume_touches",
            f"{v.get('stats', {}).get('dry_count', 0)} of {t.get('count', 0)} touches occurred on dry volume",
            round(v.get("stats", {}).get("dry_frac", 0.0), 2),
            threshold=THR["volume_dry"],
        )

    if v.get("stats", {}).get("spike_frac", 0.0) > 0.4:
        sig(
            "high_volume_touches",
            f"{v.get('stats', {}).get('spike_count', 0)} of {t.get('count', 0)} touches had volume spikes — institution activity possible",
            round(v.get("stats", {}).get("spike_frac", 0.0), 2),
            threshold=THR["volume_spike"],
        )

    if bo.get("attempts", 0) > 0:
        if bo.get("stats", {}).get("confirm_rate", 0.0) > 0:
            sig(
                "confirmed_breakout_occurred",
                f"{bo.get('stats', {}).get('confirmed_count', 0)} confirmed breakout(s) detected",
                bo.get("stats", {}).get("confirm_rate", 0.0),
            )
        if bo.get("stats", {}).get("failure_rate", 0.0) == 1.0:
            sig(
                "all_breakouts_failed",
                "every breakout attempt was rejected — level has defended strongly",
                bo.get("stats", {}).get("failure_rate", 0.0),
            )

    if ab.get("absorption_detected", False):
        sig(
            "absorption_detected",
            f"price spent multiple bars inside zone on {ab.get('stats', {}).get('absorption_count', 0)} occasion(s)",
            ab.get("stats", {}).get("absorption_count", 0),
        )

    c_val = cl.get("cleanliness")
    if c_val is not None and c_val < THR["cleanliness_low"]:
        sig(
            "noisy_level",
            "high variance in reactions — level is inconsistent",
            round(c_val, 4),
            threshold=THR["cleanliness_low"],
        )
    elif c_val is not None and c_val > THR["cleanliness_high"]:
        sig(
            "clean_level",
            "low variance in reactions — level is consistent and predictable",
            round(c_val, 4),
            threshold=THR["cleanliness_high"],
        )

    rest = t.get("stats", {}).get("rest_periods", 0)
    if rest > 0:
        sig(
            "level_rested",
            f"price was absent from zone for {rest} significant gap period(s) — max gap: {t.get('stats', {}).get('max_rest_bars', 0)} bars. A rested level is fresher.",
            rest,
        )

    return signals


# ═══════════════════════════════════════════════════════════
#  MASTER EVALUATOR
# ═══════════════════════════════════════════════════════════

def evaluate_level(level: Level) -> dict:
    """
    Full evaluation of a Level. Returns a structured dict
    ready for your LLM agent to consume.

    Structure:
      meta         — what was evaluated
      zone         — zone boundaries
      touch_eval   — touch count, gaps, timing
      reaction_eval— full chronological reaction series + trend
      wick_eval    — wick quality
      volume_eval  — relative volume at each touch
      decay_eval   — decay curve
      absorption   — time-at-level
      cleanliness  — reaction consistency
      breakout_eval— any breakout events
      role_flips   — S↔R flip history
      strength     — composite score (with all components exposed)
      signals      — named observations (no decisions)
    """
    touches   = level.touches
    breakouts = level.breakouts

    touch_eval    = evaluate_touches(touches)
    reaction_eval = evaluate_reactions(touches)
    wick_eval     = evaluate_wicks(touches)
    volume_eval   = evaluate_volume(touches)
    decay_eval    = evaluate_decay(touches)
    absorption    = evaluate_absorption(touches)
    cleanliness   = evaluate_cleanliness(touches)
    breakout_eval = evaluate_breakouts(breakouts)
    role_flips    = evaluate_role_flips(level)
    strength      = compute_strength_score(level)

    metrics = {
        "touch":      touch_eval,
        "reaction":   reaction_eval,
        "trend":      reaction_eval.get("trend", {}),
        "wick":       wick_eval,
        "volume":     volume_eval,
        "decay":      decay_eval,
        "absorption": absorption,
        "cleanliness":cleanliness,
        "breakout":   breakout_eval,
    }

    signals = generate_signals(metrics)

    return {
        "meta": {
            "label":     level.input.label,
            "kind":      level.input.kind,
            "price":     level.input.price,
            "timeframe": level.input.timeframe,
            "date_from": level.input.date_from,
            "date_to":   level.input.date_to,
            "notes":     level.input.notes,
            "state":     level.state,
        },
        "zone": {
            "low":  round(level.zone_low, 4),
            "high": round(level.zone_high, 4),
            "mid":  round((level.zone_low + level.zone_high) / 2, 4),
            "width_atr_units": round(
                (level.zone_high - level.zone_low) /
                (level.touches[0].atr if touches else 1), 4
            ),
        },
        "touch_eval":     touch_eval,
        "reaction_eval":  reaction_eval,
        "wick_eval":      wick_eval,
        "volume_eval":    volume_eval,
        "decay_eval":     decay_eval,
        "absorption":     absorption,
        "cleanliness":    cleanliness,
        "breakout_eval":  breakout_eval,
        "role_flips":     role_flips,
        "strength":       strength,
        "signals":        signals,
    }
