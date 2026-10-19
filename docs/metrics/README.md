# Metric methodology

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-19
Update trigger: a metric or derived output field is proposed, implemented, changed, or retired.
Source of truth for: how each emitted value is calculated and what it can support.
Does not own: a downstream trade decision or recommendation.

## Contract

Every derived output field must map to a reviewed method entry before implementation emits it. The machine output must include the method identifier/version (or a stable reference to it), along with enough run metadata to identify the input bars, structure, timeframes, and calculation parameters used.

Each method entry records:

- observation it measures and interpretation boundary;
- exact formula/algorithm, input names, units, and direction conventions;
- timeframe, evaluation window, reaction/lookback window, aggregation, and as-of rules;
- zone calibration inputs and whether they precede the evaluated interval;
- parameters and their rationale;
- missing/insufficient-data behavior and uncertainty;
- output schema, units, and provenance/version;
- worked calculation and a deterministic fixture or equivalent verification evidence;
- known sensitivity, failure cases, and what the value does not establish.

## Initial candidate outputs

These are candidate observations for the first S/R slice, not yet approved formulas:

- derived zone boundaries, width in price units, and normalized width;
- interaction/touch timestamps and approach direction;
- favorable/adverse movement after an interaction over declared windows;
- close-based breakout and subsequent acceptance/rejection observations;
- volume relative to a declared baseline;
- volatility and candle-range/body/wick context;
- distance from the latest close (reference entry) to supplied or derived scenario levels;
- relative performance against a user-supplied benchmark.

No single weighted strength score or categorical trade decision is part of this contract.

## Proposed first method

The prior-bar Wilder ATR zone proposal is recorded in
[`ADR-0004`](../decisions/0004-proposed-sr-zone-calibration.md). It is not yet
approved, and no code may emit values from it until the method is accepted and
this document contains the complete ATR initialization, warm-up, and worked
example.

## Open method questions

G0 must settle zone-width calibration, touch episode de-duplication, reaction windows, breakout/acceptance semantics, volume baseline, reference target/invalidity inputs, and exact benchmark-relative calculation. Until then, the list above is descriptive only.
