"""Primary-timeframe market structure evidence orchestration.

Evaluates single and multiple user-supplied structures:
- Horizontal support & resistance zones
- Trendlines (2-point anchor interpolation/extrapolation)
- Parallel channels (baseline, offset rail, midline)
- Linear regression channels (OLS fit window, R^2, standard error bands)
- Price zones (fixed horizontal supply/demand bands)
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from .calculations.atr import wilder_atr
from .calculations.candles import candle_morphology
from .calculations.confluence import compute_confluence
from .calculations.diagnostics import audit_trade_entry, compute_structural_diagnostics
from .calculations.geometry import BarGeometry, compute_structure_geometry
from .calculations.reactions import evaluate_interactions_and_reactions
from .models import (
    AnalysisRequest,
    AnalysisResult,
    CandleMorphologyObservation,
    ClosePosition,
    ConfigurationEvidence,
    DiagnosticConfig,
    EntryAuditResult,
    InteractionEpisode,
    MultiStructureResult,
    OHLCVBar,
    SingleStructureEvaluation,
    StructureDefinition,
    StructureDirection,
    ZoneBarObservation,
    ZoneBounds,
    ZoneConfiguration,
)


def analyze(
    request: AnalysisRequest,
    *,
    reaction_horizons: Sequence[int] = (1, 3, 5, 10, 20),
    wick_threshold: float = 0.35,
    min_atr_mult: float = 0.5,
    diagnostic_config: DiagnosticConfig | None = None,
) -> AnalysisResult:
    """Evaluate supplied structures against user-provided bars."""
    all_bars = request.warmup_bars + request.bars
    analysis_bars = request.bars
    warmup_count = len(request.warmup_bars)
    primary_structure = request.structure if request.structure is not None else request.structures[0]

    baseline_config = next(c for c in request.zone_configurations if c.is_baseline)
    baseline_atr_all = wilder_atr(all_bars, baseline_config.atr_period)
    baseline_atr_analysis = baseline_atr_all[warmup_count:]

    configurations: list[ConfigurationEvidence] = []
    for configuration in request.zone_configurations:
        atr_all = wilder_atr(all_bars, configuration.atr_period)
        atr_analysis = atr_all[warmup_count:]
        geo_series, _ = compute_structure_geometry(
            analysis_bars,
            primary_structure,
            atr_analysis,
            zone_multiplier=configuration.multiplier,
        )
        obs = _build_zone_observations(
            all_bars=all_bars,
            analysis_bars=analysis_bars,
            warmup_count=warmup_count,
            atr_values=atr_all,
            geometry_series=geo_series,
        )
        eps = _interaction_episodes(obs, configuration.configuration_id)
        configurations.append(
            ConfigurationEvidence(
                configuration=configuration,
                observations=tuple(obs),
                episodes=tuple(eps),
            )
        )

    primary_geo, _ = compute_structure_geometry(
        analysis_bars,
        primary_structure,
        baseline_atr_analysis,
        zone_multiplier=baseline_config.multiplier,
    )
    direction = getattr(primary_structure, "direction", StructureDirection.SUPPORT)
    metrics, _, _ = evaluate_interactions_and_reactions(
        bars=analysis_bars,
        geometry_series=primary_geo,
        direction=direction,
        atr_values=baseline_atr_analysis,
        configuration_id=baseline_config.configuration_id,
        reaction_horizons=reaction_horizons,
        wick_threshold=wick_threshold,
        min_atr_mult=min_atr_mult,
    )

    multi_evals: list[SingleStructureEvaluation] = [
        _evaluate_single_structure(
            analysis_bars=analysis_bars,
            structure=struct,
            atr_values=baseline_atr_analysis,
            baseline_config=baseline_config,
            reaction_horizons=reaction_horizons,
            wick_threshold=wick_threshold,
            min_atr_mult=min_atr_mult,
            include_diagnostics=False,
        )
        for struct in request.structures
    ]

    last_bar = analysis_bars[-1]
    reference_atr = baseline_atr_analysis[-1] if baseline_atr_analysis and baseline_atr_analysis[-1] is not None else None

    primary_diag = compute_structural_diagnostics(
        bars=analysis_bars,
        structure_level=primary_geo[-1].center,
        structure_direction=direction,
        atr_value=reference_atr,
        config=diagnostic_config,
    )
    enriched_primary_metrics = replace(metrics, diagnostics=primary_diag)

    confluence_clusters, _, _ = compute_confluence(
        evaluated_structures=multi_evals,
        reference_price=last_bar.close,
        reference_atr=reference_atr,
    )

    morphology = tuple(
        CandleMorphologyObservation(
            timestamp=bar.timestamp,
            morphology=candle_morphology(bar),
        )
        for bar in analysis_bars
    )

    return AnalysisResult(
        schema_version="evidence-result-v2",
        symbol=request.symbol,
        timeframe=request.timeframe,
        structure=primary_structure,
        analysis_start=analysis_bars[0].timestamp,
        analysis_end=analysis_bars[-1].timestamp,
        reference_price=last_bar.close,
        reference_timestamp=last_bar.timestamp,
        candle_morphology=morphology,
        configurations=tuple(configurations),
        method_versions=(
            "sr-zone-atr-wilder-v1",
            "sr-interaction-episode-v1",
            "candle-morphology-v1",
            "multi-geometry-evidence-v1",
            "reaction-excursion-v2",
            "trajectory-evidence-v1",
            "structural-diagnostics-v2",
        ),
        metrics=enriched_primary_metrics,
        multi_results=tuple(multi_evals),
        confluence=confluence_clusters,
    )


def analyze_multi(
    request: AnalysisRequest,
    *,
    reaction_horizons: Sequence[int] = (1, 3, 5, 10, 20),
    wick_threshold: float = 0.35,
    min_atr_mult: float = 0.5,
    diagnostic_config: DiagnosticConfig | None = None,
    include_per_structure_diagnostics: bool = False,
) -> MultiStructureResult:
    """Evaluate multiple structures with hoisted bar_context and cross-structure confluence."""
    all_bars = request.warmup_bars + request.bars
    analysis_bars = request.bars
    warmup_count = len(request.warmup_bars)

    baseline_config = next(c for c in request.zone_configurations if c.is_baseline)
    atr_all = wilder_atr(all_bars, baseline_config.atr_period)
    atr_analysis = atr_all[warmup_count:]

    multi_evals = [
        _evaluate_single_structure(
            analysis_bars=analysis_bars,
            structure=struct,
            atr_values=atr_analysis,
            baseline_config=baseline_config,
            reaction_horizons=reaction_horizons,
            wick_threshold=wick_threshold,
            min_atr_mult=min_atr_mult,
            diagnostic_config=diagnostic_config,
            include_diagnostics=include_per_structure_diagnostics,
        )
        for struct in request.structures
    ]

    last_bar = analysis_bars[-1]
    ref_atr = atr_analysis[-1] if atr_analysis and atr_analysis[-1] is not None else None

    bar_context = compute_structural_diagnostics(
        bars=analysis_bars,
        atr_value=ref_atr,
        config=diagnostic_config,
    )

    confluence_clusters, near_sup, near_res = compute_confluence(
        evaluated_structures=multi_evals,
        reference_price=last_bar.close,
        reference_atr=ref_atr,
    )

    return MultiStructureResult(
        schema_version="multi-structure-result-v2",
        symbol=request.symbol,
        timeframe=request.timeframe,
        analysis_start=analysis_bars[0].timestamp,
        analysis_end=analysis_bars[-1].timestamp,
        reference_price=last_bar.close,
        reference_timestamp=last_bar.timestamp,
        reference_atr=ref_atr,
        structures=tuple(multi_evals),
        confluence_clusters=confluence_clusters,
        nearest_support=near_sup,
        nearest_resistance=near_res,
        method_versions=(
            "sr-zone-atr-wilder-v1",
            "multi-geometry-evidence-v1",
            "reaction-excursion-v2",
            "trajectory-evidence-v1",
            "cross-structure-confluence-v1",
            "structural-diagnostics-v2",
        ),
        bar_context=bar_context,
    )


def _evaluate_single_structure(
    analysis_bars: Sequence[OHLCVBar],
    structure: StructureDefinition,
    atr_values: Sequence[float | None],
    baseline_config: ZoneConfiguration,
    *,
    reaction_horizons: Sequence[int] = (1, 3, 5, 10, 20),
    wick_threshold: float = 0.35,
    min_atr_mult: float = 0.5,
    diagnostic_config: DiagnosticConfig | None = None,
    include_diagnostics: bool = False,
) -> SingleStructureEvaluation:
    geo_series, details = compute_structure_geometry(
        analysis_bars,
        structure,
        atr_values,
        zone_multiplier=baseline_config.multiplier,
    )
    direction = getattr(structure, "direction", StructureDirection.SUPPORT)
    metrics, episodes, _ = evaluate_interactions_and_reactions(
        bars=analysis_bars,
        geometry_series=geo_series,
        direction=direction,
        atr_values=atr_values,
        configuration_id=baseline_config.configuration_id,
        reaction_horizons=reaction_horizons,
        wick_threshold=wick_threshold,
        min_atr_mult=min_atr_mult,
    )

    if include_diagnostics:
        ref_atr = atr_values[-1] if atr_values and atr_values[-1] is not None else None
        diag = compute_structural_diagnostics(
            bars=analysis_bars,
            structure_level=geo_series[-1].center,
            structure_direction=direction,
            atr_value=ref_atr,
            config=diagnostic_config,
        )
        enriched_metrics = replace(metrics, diagnostics=diag)
    else:
        enriched_metrics = metrics

    struct_type = getattr(structure, "structure_type", None)
    type_str = struct_type.value if hasattr(struct_type, "value") else str(type(structure).__name__)
    dir_str = direction.value if hasattr(direction, "value") else str(direction)

    return SingleStructureEvaluation(
        structure_id=structure.structure_id,
        structure_type=type_str,
        direction=dir_str,
        reference_level=geo_series[-1].center,
        metrics=enriched_metrics,
        episodes=tuple(episodes),
        details=details,
    )


def _build_zone_observations(
    *,
    all_bars: tuple[OHLCVBar, ...],
    analysis_bars: tuple[OHLCVBar, ...],
    warmup_count: int,
    atr_values: list[float | None],
    geometry_series: list[BarGeometry],
) -> list[ZoneBarObservation]:
    observations: list[ZoneBarObservation] = []
    for offset, bar in enumerate(analysis_bars):
        index = warmup_count + offset
        prior_index = index - 1
        prior_atr = atr_values[prior_index] if prior_index >= 0 else None
        geo = geometry_series[offset]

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

        zone = ZoneBounds(
            anchor_price=geo.center,
            half_width=geo.tolerance,
            full_width=2 * geo.tolerance,
            lower=geo.lower,
            upper=geo.upper,
        )
        intersects = (bar.high >= zone.lower) and (bar.low <= zone.upper)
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


def audit_entry(
    symbol: str,
    entry_price: float,
    entry_date: str,
    bars: Sequence[OHLCVBar],
    structure_level: float | None = None,
    structure_direction: StructureDirection = StructureDirection.SUPPORT,
    stated_reason: str | None = None,
    atr_period: int = 14,
    config: DiagnosticConfig | None = None,
) -> EntryAuditResult:
    """Audit a trade entry by analyzing price action, structure, and premise corroboration."""
    return audit_trade_entry(
        symbol=symbol,
        entry_price=entry_price,
        entry_date=entry_date,
        bars=bars,
        structure_level=structure_level,
        structure_direction=structure_direction,
        stated_reason=stated_reason,
        atr_period=atr_period,
        config=config,
    )
