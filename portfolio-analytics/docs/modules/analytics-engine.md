# Analytics Engine

## Navigation

- Project index and architecture: [`../README.md`](../README.md),
  [`../architecture.md`](../architecture.md)
- Metric authority: [`../metrics.md`](../metrics.md)
- Verification: [`../testing.md`](../testing.md)

## Responsibility

- Module ID: PA-ANALYTICS
- Status: G2 implementation in progress
- Ownership: construct transaction-aware portfolio series, reuse aligned facts,
  calculate versioned facts/derived metrics, and emit labeled heuristics.
- Non-goals: data download, persistence, UI rendering, prediction, or trade advice.
- Update trigger: formula, series semantics, alignment, or metric response changes.

## Contract and flow

Buy lots, sale events, and normalized adjusted closes enter the series builder.
FIFO accounting derives remaining position cost and realized sale facts without
mutating acquisition history. Buy contributions and withdrawn net sale proceeds
are excluded from daily performance return, so external flows do not masquerade
as performance. The calculation context materializes simple
returns, benchmark alignment, drawdown, rolling volatility, and regression
inputs once. Registry entries then emit values with method IDs, units,
observation counts, and warnings. Heuristics consume the snapshot afterward.

## Maturity and verification

Target maturity is a local production candidate. Deterministic unit fixtures,
alignment tests, missing-data behavior, and cache-reuse evidence are required.
Factor models, intraday data, FX, taxes, and predictions are deferred.

As of 2026-11-05, `tests/test_analytics.py` verifies contribution-adjusted
returns, drawdown, beta/R², fact reuse through cached properties, insufficient
data as null rather than zero, and historical VaR/CVaR loss signs. The full
suite passes under Python 3.13.7; the package contract remains Python 3.12+.

G2 fixtures add FIFO fee allocation, partial-sale remaining cost, sale-flow
return reconciliation, and failed-symbol isolation. A symbol without prices
keeps its open quantity and cost visible while available holdings continue
through the same fact graph.

