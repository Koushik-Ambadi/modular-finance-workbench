"""Input and output value objects for primary-timeframe analysis."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from math import isfinite


class StructureDirection(str, Enum):
    SUPPORT = "support"
    RESISTANCE = "resistance"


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
    structure: HorizontalStructure
    bars: tuple[OHLCVBar, ...]
    zone_configurations: tuple[ZoneConfiguration, ...] = (
        ZoneConfiguration(),
    )
    warmup_bars: tuple[OHLCVBar, ...] = ()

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
class AnalysisResult:
    schema_version: str
    symbol: str
    timeframe: str
    structure: HorizontalStructure
    analysis_start: datetime
    analysis_end: datetime
    reference_price: float
    reference_timestamp: datetime
    candle_morphology: tuple[CandleMorphologyObservation, ...]
    configurations: tuple[ConfigurationEvidence, ...]
    method_versions: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """Return JSON-compatible values without losing enum/time provenance."""
        from .serialization import to_json_value

        value = to_json_value(self)
        if not isinstance(value, dict):
            raise TypeError("analysis result serialization must produce an object")
        return value
