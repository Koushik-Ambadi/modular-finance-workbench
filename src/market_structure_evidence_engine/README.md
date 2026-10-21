# Market structure evidence engine module

## Navigation

- Project index: [`docs/README.md`](../../docs/README.md)
- Architecture: [`docs/architecture.md`](../../docs/architecture.md)
- Entry point: [`__init__.py`](__init__.py) exports `analyze` and input/output
  value objects.
- Upstream: caller-supplied `AnalysisRequest` with chronological OHLCV bars,
  warm-up bars, horizontal anchor, timeframe, and zone configurations.
- Downstream: immutable `AnalysisResult`; `to_dict()` returns a
  JSON-compatible mapping.
- Decisions: [ADR-0004](../../docs/decisions/0004-proposed-sr-zone-calibration.md)
  and [ADR-0005](../../docs/decisions/0005-structure-interaction-evidence-scope.md).
- Methods: [S/R zones and interaction episodes](../../docs/metrics/sr-zones-and-interactions.md),
  [candle morphology](../../docs/metrics/candle-morphology.md).
- Verification: [`docs/testing.md`](../../docs/testing.md).
- Operations: none; no provider or long-running service exists.
- Known issues: [`docs/known-issues.md`](../../docs/known-issues.md).

## Responsibility and maturity

This package calculates descriptive evidence for a single user-supplied
horizontal support or resistance structure from in-memory OHLCV. It owns input
invariants, Wilder ATR, zone observations, continuous interaction episodes,
basic candle anatomy, and JSON-compatible result conversion.

Status: initial implementation; not yet runtime-verified.
Module ID: `primary-sr-evidence`
Intended maturity: prototype
Update trigger: a request/result contract or calculation behavior changes.

It does not fetch or repair market data, discover structures, calculate candle
pattern labels, infer near approaches, apply recency decay, combine timeframe
evidence, evaluate targets, or make trade decisions.

## Contract

### Request

`AnalysisRequest` contains a symbol, timeframe string, `HorizontalStructure`,
chronological `bars` for the analysis window, exactly one baseline among one or
more `ZoneConfiguration` values, and optional earlier `warmup_bars`. Warm-up
bars feed ATR only and are excluded from reported analysis candles and episodes.
All timestamps must be timezone-aware. Bars must have strictly increasing
timestamps and are assumed to be completed candles; callers must exclude a
still-forming bar. Calendar/session gap validation is not implemented.

`OHLCVBar` rejects non-finite values, invalid OHLC order, negative volume, and
naive timestamps. It does not repair missing bars, infer corporate actions,
validate exchange calendars, or choose a data source. Those are explicit
adapter/data-contract work for a later gate.

### Result

`AnalysisResult` reports schema version, symbol/timeframe, exact supplied
structure, analysis start/end, latest-close reference price and timestamp,
candle morphology for each analysis candle, and separate configuration
evidence. Each configuration contains per-candle ATR/zone bounds, range
intersection, close position, approach side where observable, warm-up gaps, and
episode records. Candle morphology is a timestamped sequence of named objects.
The method versions are included in the result.

No aggregate score, trade verdict, confirmed-breakout label, or recommendation
is emitted. Near-approach threshold and reaction outcomes are not implemented.

## Implementation literacy

- Runtime: Python 3.12 or newer, standard-library runtime dependencies only.
- `models.py` uses frozen, slotted dataclasses for input/output values and
  validates basic invariants at construction.
- `calculations/atr.py` builds true range sequentially, seeds Wilder ATR with a
  simple mean of the first `n` true ranges, then applies Wilder smoothing.
  Values are aligned with input bars; the first `n-1` values are unavailable.
- `calculations/candles.py` computes body, upper/lower wick, range, ratios, and
  close location. A zero-range bar retains zero lengths and null ratios.
- `evaluation.py` concatenates explicit warm-up and analysis bars, calculates
  each requested zone configuration independently, and groups consecutive
  range/zone intersections into episodes. Episode IDs are deterministic for a
  given configuration and input ordering.
- `serialization.py` recursively maps dataclasses, tuples, enums, and datetimes
  to JSON-compatible dictionaries/lists/scalars; it does not serialize to a
  file or make network calls.
- Runtime flow is `AnalysisRequest` → ATR and candle calculations → per-config
  zone observations → episode grouping → `AnalysisResult` → optional
  `to_dict()`.
- Calculation cost is linear in bar count per configuration, `O(B * C)` time
  and `O(B * C)` output memory for `B` analysis bars and `C` configurations.

## Current constraints and next work

- The package has not been executed or tested yet. The result schema is an
  initial Python contract, not a frozen external API.
- Zone boundaries vary with prior-bar ATR. Episode grouping uses the bounds
  that apply on each candle; sensitivity of episode membership to expanding or
  contracting boundaries needs review.
- No event horizon, near-approach distance, pattern catalog, recency weight,
  intrabar composition, provider, or target/invalidation scenario is present.
- The next gate is to verify the first local calculation path and add regression
  protection before expanding the evidence catalog.
