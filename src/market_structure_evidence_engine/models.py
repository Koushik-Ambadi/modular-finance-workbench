"""Input and output value objects for primary-timeframe analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from math import isfinite


class StructureType(str, Enum):
    HORIZONTAL = "horizontal"
    TRENDLINE = "trendline"
    PARALLEL_CHANNEL = "parallel_channel"
    REGRESSION_CHANNEL = "regression_channel"
    ZONE = "zone"


class StructureDirection(str, Enum):
    SUPPORT = "support"
    RESISTANCE = "resistance"
    TWO_WAY = "two_way"


class ClosePosition(str, Enum):
    BELOW = "below_zone"
    WITHIN = "within_zone"
    ABOVE = "above_zone"


@dataclass(frozen=True, slots=True)
class OHLCVBar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("bar timestamps must be timezone-aware")
        values = (self.open, self.high, self.low, self.close, self.volume)
        if not all(isfinite(value) for value in values):
            raise ValueError("OHLCV values must be finite numbers")
        if self.low > min(self.open, self.close):
            raise ValueError("low must not exceed open or close")
        if self.high < max(self.open, self.close):
            raise ValueError("high must not be below open or close")
        if self.low > self.high:
            raise ValueError("low must not exceed high")
        if self.volume < 0:
            raise ValueError("volume must be non-negative")


@dataclass(frozen=True, slots=True)
class HorizontalStructure:
    structure_id: str
    direction: StructureDirection
    anchor_price: float
    anchor_timestamp: datetime | None = None
    structure_type: StructureType = StructureType.HORIZONTAL

    def __post_init__(self) -> None:
        if not self.structure_id.strip():
            raise ValueError("structure_id must not be empty")
        if not isinstance(self.direction, StructureDirection):
            raise ValueError("direction must be a StructureDirection value")
        if not isfinite(self.anchor_price) or self.anchor_price <= 0:
            raise ValueError("anchor_price must be finite and greater than zero")
        if self.anchor_timestamp is not None and (
            self.anchor_timestamp.tzinfo is None
            or self.anchor_timestamp.utcoffset() is None
        ):
            raise ValueError("anchor_timestamp must be timezone-aware")


@dataclass(frozen=True, slots=True)
class TrendlinePoint:
    timestamp: datetime
    price: float
    bar_index: int | None = None

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        if not isfinite(self.price) or self.price <= 0:
            raise ValueError("price must be finite and positive")
        if self.bar_index is not None and self.bar_index < 0:
            raise ValueError("bar_index must be non-negative")


@dataclass(frozen=True, slots=True)
class TrendlineStructure:
    structure_id: str
    direction: StructureDirection
    point_a: TrendlinePoint
    point_b: TrendlinePoint
    structure_type: StructureType = StructureType.TRENDLINE
    extend_forward: bool = True

    def __post_init__(self) -> None:
        if not self.structure_id.strip():
            raise ValueError("structure_id must not be empty")
        if not isinstance(self.direction, StructureDirection):
            raise ValueError("direction must be a StructureDirection value")
        if self.point_a.timestamp >= self.point_b.timestamp:
            raise ValueError("point_a must occur strictly before point_b")


@dataclass(frozen=True, slots=True)
class ParallelChannelStructure:
    structure_id: str
    base_point_a: TrendlinePoint
    base_point_b: TrendlinePoint
    channel_width: float | None = None
    opposite_point: TrendlinePoint | None = None
    direction: StructureDirection = StructureDirection.TWO_WAY
    structure_type: StructureType = StructureType.PARALLEL_CHANNEL
    extend_forward: bool = True

    def __post_init__(self) -> None:
        if not self.structure_id.strip():
            raise ValueError("structure_id must not be empty")
        if self.base_point_a.timestamp >= self.base_point_b.timestamp:
            raise ValueError("base_point_a must occur strictly before base_point_b")
        if self.channel_width is None and self.opposite_point is None:
            raise ValueError("either channel_width or opposite_point must be provided")
        if self.channel_width is not None and (not isfinite(self.channel_width) or self.channel_width <= 0):
            raise ValueError("channel_width must be finite and positive")


@dataclass(frozen=True, slots=True)
class RegressionChannelStructure:
    structure_id: str
    fit_start_timestamp: datetime | None = None
    fit_end_timestamp: datetime | None = None
    lookback_bars: int = 50
    band_multiplier: float = 2.0
    direction: StructureDirection = StructureDirection.TWO_WAY
    structure_type: StructureType = StructureType.REGRESSION_CHANNEL

    def __post_init__(self) -> None:
        if not self.structure_id.strip():
            raise ValueError("structure_id must not be empty")
        if self.lookback_bars < 3:
            raise ValueError("lookback_bars must be at least 3")
        if not isfinite(self.band_multiplier) or self.band_multiplier <= 0:
            raise ValueError("band_multiplier must be finite and positive")
        if (
            self.fit_start_timestamp is not None
            and self.fit_end_timestamp is not None
            and self.fit_start_timestamp >= self.fit_end_timestamp
        ):
            raise ValueError("fit_start_timestamp must occur before fit_end_timestamp")


@dataclass(frozen=True, slots=True)
class ZoneStructure:
    structure_id: str
    direction: StructureDirection
    price_low: float
    price_high: float
    anchor_timestamp: datetime | None = None
    structure_type: StructureType = StructureType.ZONE

    def __post_init__(self) -> None:
        if not self.structure_id.strip():
            raise ValueError("structure_id must not be empty")
        if not isfinite(self.price_low) or not isfinite(self.price_high):
            raise ValueError("price_low and price_high must be finite numbers")
        if self.price_low <= 0:
            raise ValueError("price_low must be positive")
        if self.price_high <= self.price_low:
            raise ValueError("price_high must be strictly greater than price_low")
        if self.anchor_timestamp is not None and (
            self.anchor_timestamp.tzinfo is None
            or self.anchor_timestamp.utcoffset() is None
        ):
            raise ValueError("anchor_timestamp must be timezone-aware")


StructureDefinition = (
    HorizontalStructure
    | TrendlineStructure
    | ParallelChannelStructure
    | RegressionChannelStructure
    | ZoneStructure
)


@dataclass(frozen=True, slots=True)
class ZoneConfiguration:
    configuration_id: str = "atr14-x0_5"
    atr_period: int = 14
    multiplier: float = 0.5
    is_baseline: bool = True

    def __post_init__(self) -> None:
        identifier = self.configuration_id
        valid_identifier = all(
            char.isalnum() or char in "-_" for char in identifier
        )
        if not identifier or not valid_identifier:
            raise ValueError(
                "configuration_id must contain only letters, numbers, '-' or '_'"
            )
        if self.atr_period < 1:
            raise ValueError("atr_period must be at least 1")
        if not isfinite(self.multiplier) or self.multiplier < 0:
            raise ValueError("multiplier must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class AnalysisRequest:
    symbol: str
    timeframe: str
    structure: StructureDefinition | None = None
    bars: tuple[OHLCVBar, ...] = ()
    zone_configurations: tuple[ZoneConfiguration, ...] = (
        ZoneConfiguration(),
    )
    warmup_bars: tuple[OHLCVBar, ...] = ()
    structures: tuple[StructureDefinition, ...] = ()

    def __post_init__(self) -> None:
        if not self.symbol.strip():
            raise ValueError("symbol must not be empty")
        if not self.timeframe.strip():
            raise ValueError("timeframe must not be empty")
        if not self.bars:
            raise ValueError("at least one analysis bar is required")
        if not self.zone_configurations:
            raise ValueError("at least one zone configuration is required")
        identifiers = [c.configuration_id for c in self.zone_configurations]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("zone configuration IDs must be unique")
        if sum(c.is_baseline for c in self.zone_configurations) != 1:
            raise ValueError("exactly one zone configuration must be the baseline")

        # Handle structure / structures backward compatibility
        if self.structure is not None and not self.structures:
            object.__setattr__(self, "structures", (self.structure,))
        elif self.structures and self.structure is None:
            object.__setattr__(self, "structure", self.structures[0])
        elif self.structure is None and not self.structures:
            raise ValueError("at least one structure must be supplied")

        combined = self.warmup_bars + self.bars
        timestamps = [bar.timestamp for bar in combined]
        if any(left >= right for left, right in zip(timestamps, timestamps[1:])):
            raise ValueError("warmup and analysis bars must be strictly chronological")


@dataclass(frozen=True, slots=True)
class CandleMorphology:
    body: float
    upper_wick: float
    lower_wick: float
    range: float
    body_ratio: float | None
    upper_wick_ratio: float | None
    lower_wick_ratio: float | None
    close_location: float | None
    undefined_reason: str | None = None


@dataclass(frozen=True, slots=True)
class CandleMorphologyObservation:
    timestamp: datetime
    morphology: CandleMorphology


@dataclass(frozen=True, slots=True)
class ZoneBounds:
    anchor_price: float
    half_width: float
    full_width: float
    lower: float
    upper: float


@dataclass(frozen=True, slots=True)
class ZoneBarObservation:
    timestamp: datetime
    atr_timestamp: datetime | None
    atr_value: float | None
    zone: ZoneBounds | None
    range_intersects: bool | None
    close_position: ClosePosition | None
    approach_side: str | None
    unavailable_reason: str | None = None


@dataclass(frozen=True, slots=True)
class InteractionEpisode:
    episode_id: str
    start_timestamp: datetime
    last_interaction_timestamp: datetime
    exit_timestamp: datetime | None
    intersecting_bar_count: int
    starts_at_available_boundary: bool
    approach_side: str | None


@dataclass(frozen=True, slots=True)
class ConfigurationEvidence:
    configuration: ZoneConfiguration
    observations: tuple[ZoneBarObservation, ...]
    episodes: tuple[InteractionEpisode, ...]


@dataclass(frozen=True, slots=True)
class ProximityMetrics:
    reference_price: float
    structure_level: float
    distance: float
    distance_percent: float
    distance_atr: float | None
    position: str


@dataclass(frozen=True, slots=True)
class InteractionMetrics:
    touch_count: int
    episode_count: int
    touches_from_above: int
    touches_from_below: int
    last_touch_timestamp: datetime | None
    bars_since_last_touch: int | None
    touches_last_20_bars: int
    median_gap_bars: float | None


@dataclass(frozen=True, slots=True)
class RejectionMetrics:
    median_rejection_wick_ratio: float | None
    latest_rejection_wick_ratio: float | None
    hold_rate: float | None
    rejection_rate: float | None = None


@dataclass(frozen=True, slots=True)
class ReactionMetrics:
    horizon_1_bar_median_return_percent: float | None
    horizon_3_bar_median_return_percent: float | None
    horizon_5_bar_median_return_percent: float | None
    horizon_1_bar_median_atr: float | None
    horizon_3_bar_median_atr: float | None
    horizon_5_bar_median_atr: float | None
    gt_zero_reaction_ratio_3b: float | None
    horizon_median_return_percent: dict[int, float | None] = field(default_factory=dict)
    horizon_median_atr: dict[int, float | None] = field(default_factory=dict)
    multi_horizon_bounce_rate: dict[int, float | None] = field(default_factory=dict)

    @property
    def favorable_bounce_ratio(self) -> float | None:
        return self.gt_zero_reaction_ratio_3b


@dataclass(frozen=True, slots=True)
class BreakoutMetrics:
    wick_penetration_count: int
    close_breach_count: int
    max_consecutive_breaches: int
    current_consecutive_breaches: int
    false_breakout_count: int
    breach_follow_through_rate: float | None = None


@dataclass(frozen=True, slots=True)
class VolumeMetrics:
    median_volume_ratio_at_touch: float | None
    median_volume_ratio_at_breach: float | None
    latest_bar_volume_ratio: float | None


@dataclass(frozen=True, slots=True)
class TrajectoryMetrics:
    sample_count: int
    recent_touches_evaluated: int
    reaction_return_delta: float | None
    rejection_wick_delta: float | None
    test_gap_delta: float | None
    penetration_depth_delta: float | None
    status: str


@dataclass(frozen=True, slots=True)
class DiagnosticConfig:
    """Configurable lookback parameters and threshold triggers for structural diagnostics."""

    range_windows: tuple[int, ...] = (20, 60, 252)
    momentum_windows: tuple[int, ...] = (5, 20, 60)
    sma_periods: tuple[int, ...] = (20, 50, 200)
    volume_baseline_period: int = 20
    upper_range_threshold: float = 80.0
    lower_range_threshold: float = 20.0
    momentum_negative_threshold: float = 0.0
    wick_defense_threshold: float = 0.35
    volume_expansion_threshold: float = 1.3
    structure_proximity_atr_threshold: float = 1.0


@dataclass(frozen=True, slots=True)
class StructuralDiagnostics:
    """Objective, factual measurements of price position, momentum, moving averages, and candle anatomy."""

    range_positions: dict[int, float | None]
    range_position_60d_percent: float | None
    range_position_252d_percent: float | None
    distance_from_60d_high_percent: float | None
    distance_from_60d_low_percent: float | None
    sma_values: dict[int, float | None]
    sma_distances_percent: dict[int, float | None]
    sma_20: float | None
    sma_50: float | None
    sma_200: float | None
    distance_sma_20_percent: float | None
    distance_sma_50_percent: float | None
    distance_sma_200_percent: float | None
    trend_alignment: str
    momentum_percent: dict[int, float | None]
    momentum_5d_percent: float | None
    momentum_20d_percent: float | None
    intrabar_close_location: float | None
    lower_wick_ratio: float | None
    upper_wick_ratio: float | None
    body_ratio: float | None
    rejection_wick_ratio: float | None
    volume_ratio_vs_baseline: float | None
    threshold_exceedances: dict[str, bool]

    def to_dict(self) -> dict[str, object]:
        from .serialization import to_json_value

        value = to_json_value(self)
        if not isinstance(value, dict):
            raise TypeError("structural diagnostics serialization must produce an object")
        return value



@dataclass(frozen=True, slots=True)
class StructureMetrics:
    proximity: ProximityMetrics
    interactions: InteractionMetrics
    rejection: RejectionMetrics
    reaction: ReactionMetrics
    breakout: BreakoutMetrics
    volume: VolumeMetrics
    trajectory: TrajectoryMetrics
    diagnostics: StructuralDiagnostics | None = None


@dataclass(frozen=True, slots=True)
class ConfluenceCluster:
    cluster_id: str
    min_price: float
    max_price: float
    mean_price: float
    structures: tuple[str, ...]
    structure_count: int
    distance_from_current: float
    distance_atr: float | None


@dataclass(frozen=True, slots=True)
class SingleStructureEvaluation:
    structure_id: str
    structure_type: str
    direction: str
    reference_level: float
    metrics: StructureMetrics
    episodes: tuple[InteractionEpisode, ...]
    details: dict[str, object]


@dataclass(frozen=True, slots=True)
class MultiStructureResult:
    schema_version: str
    symbol: str
    timeframe: str
    analysis_start: datetime
    analysis_end: datetime
    reference_price: float
    reference_timestamp: datetime
    reference_atr: float | None
    structures: tuple[SingleStructureEvaluation, ...]
    confluence_clusters: tuple[ConfluenceCluster, ...]
    nearest_support: dict[str, object] | None
    nearest_resistance: dict[str, object] | None
    method_versions: tuple[str, ...]
    bar_context: StructuralDiagnostics | None = None

    def to_dict(self) -> dict[str, object]:
        from .serialization import to_json_value

        value = to_json_value(self)
        if not isinstance(value, dict):
            raise TypeError("multi structure result serialization must produce an object")
        return value


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    schema_version: str
    symbol: str
    timeframe: str
    structure: StructureDefinition
    analysis_start: datetime
    analysis_end: datetime
    reference_price: float
    reference_timestamp: datetime
    candle_morphology: tuple[CandleMorphologyObservation, ...]
    configurations: tuple[ConfigurationEvidence, ...]
    method_versions: tuple[str, ...]
    metrics: StructureMetrics | None = None
    multi_results: tuple[SingleStructureEvaluation, ...] = ()
    confluence: tuple[ConfluenceCluster, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Return JSON-compatible values without losing enum/time provenance."""
        from .serialization import to_json_value

        value = to_json_value(self)
        if not isinstance(value, dict):
            raise TypeError("analysis result serialization must produce an object")
        return value


@dataclass(frozen=True, slots=True)
class EntryAuditResult:
    schema_version: str
    symbol: str
    entry_date: str
    entry_price: float
    reference_close: float
    entry_day_range: dict[str, float]
    entry_efficiency_percentile: float | None
    diagnostics: StructuralDiagnostics
    stated_reason: str | None
    premise_verification: dict[str, object]
    factual_observations: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        from .serialization import to_json_value

        value = to_json_value(self)
        if not isinstance(value, dict):
            raise TypeError("entry audit serialization must produce an object")
        return value
