# ADR 0003: Analysis inputs and evidence output boundary

- Status: accepted direction; detailed metric formulas remain open
- Date: 2026-10-18
- Decision owner: project

## Context

The project is a measurement layer before a trade decision. Downstream consumers need usable observations without replaying the original OHLCV history, while retaining enough provenance to audit each derived value.

## Accepted direction

1. Do not emit one weighted structure-strength score or a categorical trade verdict. Return separate explainable observations and measurements for downstream reasoning.
2. Support and resistance are zones, not idealized single prices. The engine derives a zone width from declared evidence and a documented method; it must report bounds, width, calibration inputs, and method version.
3. An analysis request declares its date window and primary candle timeframe. It may name additional perspective timeframes over the requested window when data is available. No timeframe mixing, silent resampling, or date-window expansion is implied.
4. The latest close in the analyzed series is the default reference entry for hypothetical distance and risk/reward-style observations. Report its timestamp. It is an analysis reference, not a guaranteed executable fill or recommendation.
5. Relative strength initially requires a user-supplied benchmark. Automatic related-index selection is a later capability.
6. Every emitted derived value has a documented and versioned calculation method, with provenance and interpretation limits, so downstream consumers can use the result without replaying the full history.

## Alternatives considered

- A single aggregate score: rejected because it hides evidence and pushes a decision-shaped interpretation into the measurement layer.
- Treat each S/R structure as one exact price: rejected because observed interaction is a range and the tolerated width changes which bars count as interactions.
- Automatically select benchmarks and context timeframes in the first slice: deferred because selection rules would add unverified behavior.
- Treat latest close as an executable trade fill: rejected because market execution can differ from the analyzed bar's close.

## Open questions before implementation

- Are targets and invalidation levels user-supplied, inferred from nearby structures, or both? Risk/reward must name its assumptions and cannot imply that a target is recommended.
- Which relative-strength measure, benchmark timeframe, and alignment rules apply?
- If a requested secondary timeframe has incomplete coverage, is that view omitted with a reason or returned as insufficient data?
- Near-approach threshold, reaction horizon, maximum favorable/adverse excursion, minimum meaningful exit, and gap semantics remain open in [S/R methods](../metrics/sr-zones-and-interactions.md).
- Intrabar alignment requires a declared session calendar/timezone and missing-bar policy before implementation uses lower-timeframe candles to enrich a parent bar.
- ATR warm-up can use explicitly supplied pre-roll bars, excluded from the analysis window and evidence counts. The evaluator must not silently extend a requested history window; missing pre-roll can leave initial zone observations unavailable.
- Candidate recency decay and behavior-change comparisons remain open; retain raw episodes and report age before choosing a weighted summary.
- Candle pattern names and context thresholds remain open; raw candle anatomy is specified separately.

## Consequences

- Metric definitions are a first-class, versioned project artifact in `docs/metrics/`.
- Zone width and derived measures must disclose their calibration inputs, as-of behavior, configuration, and method version.
- Multi-timeframe output remains partitioned by timeframe.
- Risk/reward-style values are scenario measurements grounded in the reference close and explicit target/invalidity assumptions.

## Reconsider when

Evidence from the first deterministic evaluation slice shows that this boundary is too restrictive or that an input cannot be reproduced from the declared request and market data.
