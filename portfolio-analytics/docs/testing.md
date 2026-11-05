# Test Strategy

- Unit tests own hand-checkable financial formulas, insufficient-data behavior,
  alignment, and fact reuse.
- Repository tests own portfolio/lot CRUD, constraints, cascades, and market-bar
  upserts in a temporary SQLite database.
- Service tests use a fake market provider to prove cache-first behavior without
  network access.
- API tests own request validation and the primary CRUD/analytics contract.
- Network-backed yfinance checks are opt-in and never required by the default
  deterministic suite.
- Required G1 checks: `ruff check .`, `mypy src`, `pytest`, package import, and a
  local browser/API smoke test.
- Numerical fixtures state periods per year, risk-free convention, confidence,
  price adjustment, and alignment rules.

## Recorded checks — 2026-11-05 12:46+05:30

| Check | Result |
|---|---|
| `ruff format --check .` | Passed |
| `ruff check .` | Passed |
| `mypy src` | Passed in strict mode; 13 source files |
| `pytest --cov=quant_portfolio_analytics --cov-report=term-missing` | 10 passed; 89% statement coverage |
| `pytest` after provider regressions | 13 passed |
| Real Yahoo snapshot | Passed; 3 holdings, 4 lots, benchmark downloaded, repeated request 4/4 cache hits |
| Browser smoke check | Passed in Brave; full 34-method ledger, chart, holdings, lots, heuristic queue, and provenance rendered |

The test client emitted one upstream deprecation warning from FastAPI's
re-exported Starlette `TestClient` concerning a future `httpx2` migration. It
does not affect the application runtime; dependency migration is tracked in
[`known-issues.md`](known-issues.md).

