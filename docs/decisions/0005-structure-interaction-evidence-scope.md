# ADR 0005: Structure interaction evidence scope

- Status: accepted direction; detailed metric methods remain versioned work
- Date: 2026-10-21 (source discussion dated 2026-10-19)
- Decision owner: project
- Source: [saved zone-calculation and features discussion](../../reference/discussions/2026-10-19-structure-analysis-zone-calculation-and-features.html), especially user turns 3, 5, 7, and 9; final user turn explicitly accepted the discussed direction and added candle morphology.

## Context

The project owner identifies a horizontal support or resistance level visually
from chart candles, then wants objective evidence about subsequent price
behavior. The engine supports that analysis and leaves all trading decisions to
the owner or a downstream decision system.

## Decision

1. A request names the instrument, chart/history window, primary candle
   timeframe, structure direction, and user-selected anchor. For resistance,
   the anchor is associated with a selected candle high; for support, a selected
   candle low. Preserve the exact input anchor and optional source-candle
   identity rather than silently adjusting it to fit later reactions.
2. Return separate evidence: zone configuration and bounds, interaction
   episodes, near approaches, candle closes relative to zone boundaries,
   subsequent price behavior, volume and volatility context, and applicable
   candle morphology. Do not return a single weighted strength score, a
   categorical structure verdict, or a trade decision.
3. ATR period and width multiplier are configurable. Keep a documented baseline
   and allow nested alternative widths to expose sensitivity; alternatives are
   not independent structures or independent evidence. The baseline decision
   is in [ADR-0004](0004-proposed-sr-zone-calibration.md).
4. A touch is a continuous interaction episode, not one event per overlapping
   candle. It starts at first candle-range intersection after price is outside,
   remains open while consecutive ranges intersect the zone, and ends after a
   candle's full range is outside. A later intersection begins a new episode.
   A near approach without intersection is reported separately.
5. Report a candle close beyond a boundary and what subsequent candles do
   (remain outside, return inside, or move farther away). Do not decide whether
   a breakout is confirmed or valid.
6. Keep primary timeframe measurements separate. Finer-timeframe candles may
   optionally enrich a primary candle's path (for example hourly bars within a
   daily observation) when available and correctly aligned to the same session.
   Preserve parent-candle and intrabar episode counts separately; lower-time
   data must not silently rewrite or multiply primary-timeframe events.
7. Preserve raw historical episodes and describe recency and changes in
   behavior separately. Candidate comparisons include excursion size, time in
   zone, closes beyond, return frequency, and volume. Any decay weighting is a
   separate configurable summary with unweighted evidence retained; its
   function and half-life are not fixed by this decision.
8. Compute OHLC candle anatomy and present it around interactions and important
   boundary events. Pattern names (such as hammer or hanging man) are
   descriptive labels only, must have deterministic versioned definitions,
   and must not be treated as reversal evidence by themselves.
9. Volume, spread/liquidity, capitalization, sector/index context, and prior
   reactions remain separate observations or context. Do not use them as
   opaque zone-width multipliers in the baseline.

## Scope boundary

This accepts measurement directions, not every formula or data requirement.
The first code slice remains a small in-memory OHLCV path. The intended
standalone API/local-file ingestion and reusable OHLCV store were clarified
later in [ADR-0006](0006-market-data-sources-and-reuse.md). Optional intrabar
analysis, decayed summaries, external benchmark/index/sector context, and
additional structure types may be sequenced after the reusable primary-timeframe
horizontal S/R flow is stable. No data provider, pattern threshold catalog,
reaction horizon, decay half-life, or liquidity proxy is selected here.

## Alternatives considered

- Count every overlapping candle as a separate touch: rejected because it
  inflates repeated tests while price remains in one continuous interaction.
- Combine all observations into one strength value: rejected because it hides
  component evidence and obscures the downstream decision boundary.
- Mix lower- and higher-timeframe candles into one event stream: rejected
  because it changes event counts and loses timeframe-specific meaning.
- Let volume, market cap, or sector context directly widen the zone: deferred
  because the relationship and parameterization have not been demonstrated.
- Label closes as confirmed breakouts: rejected because the engine's contract
  is to report observations, not make the interpretation for downstream.

## Reconsider when

Sensitivity studies, example review, or observed data-quality constraints show
that the episode, timeframe, decay, or candle-evidence boundaries do not match
the intended measurement. Update the affected metric method and preserve
comparability through method versions.
