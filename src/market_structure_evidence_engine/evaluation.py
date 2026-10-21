"""Primary-timeframe horizontal S/R evidence orchestration."""

from __future__ import annotations

from datetime import datetime

from .calculations.atr import wilder_atr
from .calculations.candles import candle_morphology
from .models import (
    AnalysisRequest,
    AnalysisResult,
    CandleMorphologyObservation,
    ClosePosition,
    ConfigurationEvidence,
    InteractionEpisode,
    OHLCVBar,
    ZoneBarObservation,
    ZoneBounds,
    ZoneConfiguration,
)


def analyze(request: AnalysisRequest) -> AnalysisResult:
    """Evaluate a supplied horizontal structure against user-provided bars."""
    all_bars = request.warmup_bars + request.bars
    configurations: list[ConfigurationEvidence] = []

    for configuration in request.zone_configurations:
        atr_values = wilder_atr(all_bars, configuration.atr_period)
        observations = _zone_observations(
            all_bars=all_bars,
            analysis_bars=request.bars,
            warmup_count=len(request.warmup_bars),
            atr_values=atr_values,
            configuration=configuration,
            anchor=request.structure.anchor_price,
        )
        episodes = _interaction_episodes(observations, configuration.configuration_id)
        configurations.append(
            ConfigurationEvidence(
                configuration=configuration,
                observations=tuple(observations),
                episodes=tuple(episodes),
            )
        )

    morphology = tuple(
        CandleMorphologyObservation(
            timestamp=bar.timestamp,
            morphology=candle_morphology(bar),
        )
        for bar in request.bars
    )
    last_bar = request.bars[-1]
    return AnalysisResult(
        schema_version="evidence-result-v1",
        symbol=request.symbol,
        timeframe=request.timeframe,
        structure=request.structure,
        analysis_start=request.bars[0].timestamp,
        analysis_end=request.bars[-1].timestamp,
        reference_price=last_bar.close,
        reference_timestamp=last_bar.timestamp,
        candle_morphology=morphology,
        configurations=tuple(configurations),
        method_versions=(
            "sr-zone-atr-wilder-v1",
            "sr-interaction-episode-v1",
            "candle-morphology-v1",
        ),
    )


def _zone_observations(
    *,
    all_bars: tuple[OHLCVBar, ...],
    analysis_bars: tuple[OHLCVBar, ...],
    warmup_count: int,
    atr_values: list[float | None],
    configuration: ZoneConfiguration,
    anchor: float,
) -> list[ZoneBarObservation]:
    observations: list[ZoneBarObservation] = []
    for offset, bar in enumerate(analysis_bars):
        index = warmup_count + offset
        prior_index = index - 1
        prior_atr = atr_values[prior_index] if prior_index >= 0 else None
        if prior_atr is None:
            observations.append(
                ZoneBarObservation(
                    timestamp=bar.timestamp,
                    atr_timestamp=None,
                    atr_value=None,
                    zone=None,
                    range_intersects=None,
                    close_position=None,
                    approach_side=None,
                    unavailable_reason="prior_atr_warmup_incomplete",
                )
            )
            continue

        half_width = configuration.multiplier * prior_atr
        zone = ZoneBounds(
            anchor_price=anchor,
            half_width=half_width,
            full_width=2 * half_width,
            lower=anchor - half_width,
            upper=anchor + half_width,
        )
        intersects = bar.high >= zone.lower and bar.low <= zone.upper
        if bar.close < zone.lower:
            close_position = ClosePosition.BELOW
        elif bar.close > zone.upper:
            close_position = ClosePosition.ABOVE
        else:
            close_position = ClosePosition.WITHIN

        previous_close = all_bars[prior_index].close
        if previous_close < zone.lower:
            approach_side = "from_below"
        elif previous_close > zone.upper:
            approach_side = "from_above"
        else:
            approach_side = None

        observations.append(
            ZoneBarObservation(
                timestamp=bar.timestamp,
                atr_timestamp=all_bars[prior_index].timestamp,
                atr_value=prior_atr,
                zone=zone,
                range_intersects=intersects,
                close_position=close_position,
                approach_side=approach_side,
            )
        )
    return observations


def _interaction_episodes(
    observations: list[ZoneBarObservation], configuration_id: str
) -> list[InteractionEpisode]:
    episodes: list[InteractionEpisode] = []
    start: datetime | None = None
    last_interaction: datetime | None = None
    exit_timestamp: datetime | None = None
    count = 0
    approach_side: str | None = None
    boundary_start = False

    def close_episode() -> None:
        nonlocal start, last_interaction, exit_timestamp, count
        nonlocal approach_side, boundary_start
        if start is None or last_interaction is None:
            return
        episode_number = len(episodes) + 1
        episodes.append(
            InteractionEpisode(
                episode_id=f"{configuration_id}-episode-{episode_number:04d}",
                start_timestamp=start,
                last_interaction_timestamp=last_interaction,
                exit_timestamp=exit_timestamp,
                intersecting_bar_count=count,
                starts_at_available_boundary=boundary_start,
                approach_side=approach_side,
            )
        )
        start = None
        last_interaction = None
        exit_timestamp = None
        count = 0
        approach_side = None
        boundary_start = False

    previous_available = False
    for observation in observations:
        if observation.range_intersects is None:
            continue
        if observation.range_intersects:
            if start is None:
                start = observation.timestamp
                approach_side = observation.approach_side
                boundary_start = not previous_available
            last_interaction = observation.timestamp
            count += 1
        elif start is not None:
            exit_timestamp = observation.timestamp
            close_episode()
        previous_available = True

    if start is not None:
        close_episode()
    return episodes
