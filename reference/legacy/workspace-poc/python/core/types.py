#python/core/types.py

# ============================================================
#  STRUCTURAL EVALUATION ENGINE — TYPES
#  Single canonical definition. No duplicates across files.
# ============================================================

from dataclasses import dataclass, field
from typing import List, Optional, Any


@dataclass
class Touch:
    """One discrete visit to a level zone."""
    time: Any                   # datetime
    price: float                # close price at touch
    direction: str              # "from_above" | "from_below"
    atr: float                  # ATR at time of touch

    reaction: float = 0.0       # post-touch move in ATR units
    favorable_reaction: float = 0.0
    adverse_excursion: float = 0.0
    wick: float = 0.0           # wick size in ATR units
    volume: float = 1.0         # relative volume (1.0 = baseline)
    duration: int = 1           # bars spent near level (absorption proxy)
    bar_index: int = 0          # absolute bar index in the dataset
    zone_state: str = ""        # outside_below | inside_zone | outside_above
    role: str = ""              # support | resistance | trendline


@dataclass
class Breakout:
    """A price excursion beyond the zone boundary."""
    time: Any
    price: float
    direction: str              # "up" | "down"
    atr: float
    close_beyond: bool          # did candle CLOSE beyond zone?
    confirmed: bool = False     # did follow-through happen?
    failed: bool = False        # did price snap back?
    bars_held: int = 0          # how many bars it held beyond zone
    transition_from: str = ""
    transition_to: str = ""
    role_before: str = ""
    role_after: str = ""
    confirmation_score: float = 0.0


@dataclass
class StructureInput:
    """
    What YOU provide manually when identifying a structure.
    The engine evaluates this — it does not detect it.
    """
    label: str                          # e.g. "R1", "S1", "TL_upper", "CH_low"
    kind: str                           # "support" | "resistance" | "trendline" | "channel_high" | "channel_low"
    price: float                        # the exact level price you identified
    timeframe: str                      # "1W", "1d", "4h", etc.

    date_from: Optional[str] = None     # ISO date — start of your observation window
    date_to: Optional[str] = None       # ISO date — end of your observation window (None = latest)

    zone_buffer_atr: float = 0.5        # ATR multiplier for zone width (override per level if needed)
    zone_mode: str = "atr_symmetric"
    strictness: str = "balanced"
    notes: str = ""                     # your free-text context (passed through to output)
    points: Optional[List[dict]] = None  # trendline / fib anchors: [{"date": "...", "price": ...}, ...]
    fib_ratio: Optional[float] = None    # optional fib ratio for fib lines, if you want the pipeline to compute one
    profile: Optional[dict] = None      # resolved layered profile
    user_overrides: Optional[dict] = None
    touch_use_wicks: Optional[bool] = None
    touch_use_body: Optional[bool] = None
    touch_proximity_atr: Optional[float] = None
    reaction_window: Optional[int] = None
    breakout_confirm_bars: Optional[int] = None
    breakout_atr_expansion: Optional[float] = None
    breakout_volume_participation: Optional[float] = None
    breakout_follow_through_bars: Optional[int] = None
    touch_spacing_bars: Optional[int] = None


@dataclass
class Level:
    """
    Internal representation built from StructureInput + price data.
    Holds the full accumulated touch history.
    """
    input: StructureInput

    zone_low: float = 0.0
    zone_high: float = 0.0
    zone_state: str = "inside_zone"
    lifecycle: str = "fresh"
    current_role: str = ""

    touches: List[Touch] = field(default_factory=list)
    breakouts: List[Breakout] = field(default_factory=list)

    state: str = "active"           # "active" | "broken" | "flipped"
    role_flips: int = 0
    last_touch_bar: Optional[int] = None
    state_history: List[str] = field(default_factory=list)
