# Decisions

## D001 — Isolate portfolio analytics as a separate product

- Date: 2026-11-05
- Status: accepted
- Context: the containing repository owns a market-structure evidence engine;
  the requested portfolio system has different state, users, dependencies, and
  release concerns.
- Decision: use the self-contained `portfolio-analytics/` product root with its
  own package, runtime dependencies, database, tests, and documentation.
- Consequence: no portfolio module imports the structure engine, and neither
  product's data contracts are silently reused.
- Reconsideration trigger: extraction to a dedicated repository is authorized.

## D002 — Separate facts, derived metrics, and heuristics

- Date: 2026-11-05
- Status: accepted
- Decision: one per-series calculation context owns reusable aligned returns,
  drawdowns, and benchmark relations; metric functions consume these facts;
  investigation flags live in a separate heuristic module and carry their rule
  identity.
- Rejected alternative: calculating each dashboard tile independently, because
  it repeats alignment/return calculations and obscures semantic consistency.
- Reconsideration trigger: a persisted feature store or distributed calculation
  service becomes necessary.

## D003 — Use SQLite repositories and a yfinance cache adapter

- Date: 2026-11-05
- Status: accepted for G1
- Decision: persist portfolios, lots, and normalized adjusted daily bars in one
  local SQLite database. Query compatible coverage before calling yfinance and
  upsert only missing/stale ranges.
- Consequence: local use is lean and restart-safe; one application worker is the
  supported write topology.
- Reconsideration trigger: concurrent multi-user writes, remote deployment, or
  exchange-grade data obligations.

## D004 — Defer legacy ARIMA forecasting

- Date: 2026-11-05
- Status: accepted
- Decision: retain the earlier project's ARIMA implementation in the legacy
  inventory but exclude it from G1. The dashboard is facts-focused and must not
  mix historical risk facts with unvalidated predictions.
- Reconsideration trigger: a separate prediction gate defines baselines,
  leakage controls, walk-forward evaluation, calibration, and model monitoring.

## D005 — Record sales separately and realize cost with FIFO

- Date: 2026-11-06
- Status: accepted for G2
- Context: repeated buys must remain independently auditable while partial sales
  need deterministic realized P&L without mutating acquisition history.
- Decision: retain buy lots as acquisition facts and add immutable sale events.
  Match each sale to eligible remaining buy units in entry-date/creation order.
  Allocate buy and sale fees proportionally, persist the sale event, and derive
  FIFO matches and realized P&L from the ledger.
- Consequence: edits remain possible in the local MVP, but every update triggers
  complete symbol-ledger validation; a sale cannot exceed units available at its
  timestamp. Daily performance treats net sale proceeds as an external
  withdrawal because G2 does not yet keep a cash balance.
- Reconsideration trigger: specific-lot selection, tax accounting, intraday
  valuation, or retained-cash accounting enters scope.

## D006 — Degrade per symbol instead of failing the portfolio

- Date: 2026-11-06
- Status: accepted
- Context: a valid but temporarily unavailable ETF prevented all otherwise
  usable portfolio metrics from loading.
- Decision: isolate market-data acquisition by symbol, return explicit error
  provenance for failures, and calculate a partial snapshot from available
  holdings. A benchmark failure disables benchmark-dependent outputs; it does
  not suppress standalone portfolio facts.
- Consequence: aggregate value and P&L are explicitly labeled partial whenever
  a tracked position lacks usable prices. No failed symbol is silently omitted.
- Reconsideration trigger: a second provider or governed manual-price fallback
  is introduced.

