# Metric methodology

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-21
Update trigger: a metric or derived output field is proposed, implemented, changed, or retired.
Source of truth for: how each emitted value is calculated and what it can support.
Does not own: a downstream trade decision or recommendation.

## Contract

Every derived output field must map to a reviewed method entry before
implementation emits it. Machine output identifies method version and run
metadata sufficient to identify input bars, structure, timeframes, and
calculation parameters.

Each method entry records:

- observation and interpretation boundary;
- exact formula/algorithm, inputs, units, and direction conventions;
- timeframe, evaluation/reaction window, aggregation, and as-of rules;
- zone calibration inputs and whether they precede the evaluated interval;
- parameters and rationale;
- insufficient-data behavior and uncertainty;
- output fields, units, provenance, and method version;
- worked calculation and deterministic verification evidence before code
  emits the method;
- sensitivity, failure cases, and what the value does not establish.

## First S/R method owners

- [Zone calibration and interaction episodes](sr-zones-and-interactions.md):
  prior-bar ATR zones, configurable periods/multipliers, episode grouping,
  boundary observations, and remaining method questions.
- [Candle morphology](candle-morphology.md):
  raw wick/body/range measures and the requirements for future pattern labels.

## Additional candidate evidence

- favorable/adverse movement after an interaction over declared windows;
- volume relative to a declared baseline;
- volatility and candle context at selected events;
- distance from latest close (reference entry) to explicit scenario levels;
- relative performance against a user-supplied benchmark;
- separately reported evidence across requested timeframes;
- recency and change in behavior while preserving raw historical episodes;
- optional lower-timeframe path details nested under a primary-timeframe event.

These candidates remain unimplemented until their exact windows, baselines,
alignment, missing-data behavior, and interpretation limits are documented. No
single weighted strength score or categorical trade decision belongs in this
contract.

## Open method questions

Still open: near-approach threshold, reaction horizons, excursion formulas,
breakout follow-through windows, volume baseline, target/invalidity inputs,
benchmark-relative calculation, candle-pattern definitions, recency-decay
function and half-life, and intrabar session alignment. G1 must not emit a
derived field until its method and provenance are documented.
