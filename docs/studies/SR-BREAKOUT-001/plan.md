# Study plan SR-BREAKOUT-001: breakout and return evidence

- Status: planned; no empirical result exists
- Question: do pre-event structure measurements distinguish pre-defined
  forward price paths better than simple, time-matched baselines?
- Study type: event-based historical evaluation, not strategy validation
- Owner: project
- Update trigger: dataset/method frozen, experiment run, interpretation or
  limitation changes
- Related: metric catalog, data-ingestion contract, ADR-0007

## Claim boundary

Price data has no intrinsic label for a “real breakout.” The study must define
an operational future-path outcome before looking at results. It evaluates
whether measurements available before or at a crossing are associated with
that outcome; it does not prove the structure is causally meaningful, that an
event is universally a breakout, or that a trading rule is profitable.

## Proposed event-label candidates (not selected)

For a boundary zone, possible future outcomes after a first completed close
outside are:

- outside-close persistence for k completed bars;
- maximum continuation beyond the far zone edge, in pre-event ATR units, within
  horizon H;
- return/re-entry into the zone within H and elapsed bars to return;
- crossing back through the opposite zone boundary within H;
- maximum adverse excursion from the cross close, in pre-event ATR units.

Values of k, H, ATR source timestamp, whether a wick can trigger an event,
zone buffer, re-entry tolerance, overlapping-event handling, and intrabar tie
handling are unresolved choices. Choose and freeze one label protocol and
reasonable sensitivity candidates before looking at results. Do not title the
result a ground-truth breakout label; call it the defined forward outcome.

## Design requirements

1. Freeze source, symbol universe, listing/inception coverage, corporate-action
   adjustment, timezone/session treatment, interval, structures and event
   definition. Record data identity and code/method revisions.
2. Build each event with only geometry, ATR, volume, candles and context
   available at that timestamp. Enforce a forward horizon and mark events near
   the series end as censored rather than dropping or counting as failures.
3. Compare metric bins/distributions and preregistered simple models against
   a base event rate plus time-matched, same-symbol or suitable shuffled/placebo
   comparisons. Keep all metric components separate; never optimize a composite
   score as a substitute for the requested evidence.
4. Split chronologically into development and untouched evaluation periods;
   use walk-forward folds for repeated choices. Purge/embargo overlapping
   forward labels. Record every tried threshold/window and correct for the
   family of comparisons or clearly limit claims to exploration.
5. Report event counts, rates, effect sizes, uncertainty intervals, calibration
   when probabilities are estimated, and performance by asset, timeframe,
   direction and volatility/trend regime where sample sizes permit. A metric
   with small or unstable subgroups is inconclusive.
6. Treat a profitable strategy claim as a separate later study requiring
   explicit entry/exit, slippage, fees, liquidity, corporate actions, position
   sizing, portfolio overlap, and benchmark rules. This event study alone does
   not establish net returns.

## Data and failure risks

Free daily OHLCV can test daily-bar events but cannot resolve intrabar ordering,
order-book liquidity, survivorship, delisted securities, or reliable historical
point-in-time index membership unless the dataset provides them. Broad market
or cross-sectional claims require suitable point-in-time universe data; a few
hand-selected symbols produce case studies only. Market regimes, asset class,
data vendor, interval, zone width, and event horizon can change results.

Potential failures include look-ahead via full-series ATR/normalization, using
future structure anchors, survivorship and selection bias, overlapping event
windows, multiple-comparison/data-snooping effects, unmodeled costs, boundary
ambiguity in OHLC bars, price-adjustment mismatch, stale/incomplete cached data,
and post-hoc event thresholds. The legacy POC contains an observed
future-suffix/latest-ATR issue; its scores cannot be used as an independent
validation baseline.

## Report schema

The frozen study report should record question/hypotheses, sources and hashes,
universe, code/method revision, parameters and tried variants, event and censor
counts, split/fold design, baselines, per-metric results, uncertainty,
sensitivity, failure analyses, reproducibility command, and scope of valid
inference. No study result exists yet; do not present this plan as evidence.

## Research context

- Chung and Bellotti study one heuristic support/resistance discovery and
  report temporary bounce behavior in selected series; they also state that
  the level definition is not universal. This motivates testable event
  definitions, not adoption of their method or a general-market claim:
  https://arxiv.org/abs/2101.07410
- A stock-market out-of-sample study reports little/no predictive evidence for
  several familiar rules on its fresh sample, illustrating that in-sample
  findings may not transport:
  https://www.sciencedirect.com/science/article/pii/S1058330013000396
- Backtest selection bias is a material risk when many variants are tried;
  the PBO/CSCV framework is one candidate sensitivity diagnostic, not a
  universal mandatory estimator:
  https://papers.ssrn.com/abstract=2326253
