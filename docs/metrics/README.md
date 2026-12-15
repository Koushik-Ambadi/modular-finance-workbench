# Metric methodology

Status: living
Created: 2026-10-18
Last reviewed: 2026-12-01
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

- [Structure evidence catalog and method status](structure-evidence-catalog.md):
  requested metric inventory, legacy method audit, geometry scope, and
  per-metric documentation/trust requirements.

- [Zone calibration and interaction episodes](sr-zones-and-interactions.md):
  prior-bar ATR zones, configurable periods/multipliers, episode grouping,
  boundary observations, and remaining method questions.
- [Candle morphology](candle-morphology.md):
  raw wick/body/range measures, gap/ATR ratios, compression flags, and price streaks.
- [Technical indicators, range extrema, and volume activity proxies](indicators-and-activity.md):
  composable `price_trend`, `momentum_volatility`, `activity_volume`, `relative_cross_asset`, breakout, and macro cycle methods.
- [Conditional excursions, cross-market parity, and payoff ladder](excursions-parity-payoff.md):
  de-clustered MFE/MAE, First-Hit Race, landed commodity parity, Chandelier trailing stop, and SL-L buffer methods.

## Intended evidence catalog

The current compact output fields and their formula/window/null behavior are
owned by [compact-summary.md](compact-summary.md).

The intended catalog is a set of separate measured observations rather than a
single weighted score or categorical strength. It includes:

- structure anchor, zone bounds/width, ATR, and any geometry-specific measures;
- touch episode count/duration, approach side, spacing between episodes, time
  away from zone, and exact interaction candles;
- close/breach side, subsequent continuation/return, retests, time-to-return,
  and descriptive support/resistance role changes after crossings;
- favorable/adverse price excursion and time to reach observed extremes after
  an interaction, on declared horizons;
- candle anatomy/pattern shape at interactions and relevant subsequent candles;
- volume at an event and against a declared baseline;
- volatility, momentum, and relative performance against a user-supplied
  benchmark;
- scenario distances from the latest close (reference entry) to explicitly
  supplied targets/invalidation levels;
- separately reported timeframes and optional aligned lower-timeframe path;
- raw history plus separately configured recency/change summaries.

These are requested observations, not yet all defined formulas. For each field
the owning method must specify units, direction, horizon/lookback, baseline,
as-of and candle-completion rules, missing/insufficient-data behavior,
censoring, method version, and interpretation limits before implementation.
Terms such as “gap widening”, “reaction strength/decay”, “break”, “retest”,
“time to come back”, and “support becomes resistance” need operational event
definitions. Avoid naming the result “strong/weak” or emitting a combined
strength score. Report measured quantities and their basis.

Liquidity cannot be inferred as a fact from OHLCV alone. If no spread, quote,
order-book, or other documented liquidity input is available, report the field
as unavailable/not requested rather than inventing an OHLCV-only measure.
Volume-based proxies, if later adopted, must be named and documented as
proxies, not as measured liquidity.

Unimplemented fields remain unimplemented until their exact windows, baselines,
alignment, missing-data behavior, and interpretation limits are documented. No
single weighted strength score or categorical trade decision belongs in this
contract. The latest completed close in the selected analysis window remains
the reference entry for hypothetical distance/RR arithmetic; it is not an
execution price, and scenario levels must be explicit inputs.

## Open method questions

Still open: near-approach threshold, interaction gap behavior, reaction
horizons and excursion formulas, break/return/retest definitions, time-to-event
censoring, time away and episode spacing, “gap widening” semantics, role-change
evidence, volume baseline, target/invalidation inputs, benchmark-relative
calculation, momentum and volatility windows, candle-pattern definitions,
recency/decay function and half-life, and intrabar/session alignment. A field
must not be emitted until its method and provenance are documented.
