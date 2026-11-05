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

