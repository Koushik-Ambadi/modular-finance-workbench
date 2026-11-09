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

G2 adds deterministic sale-ledger, migration, partial-symbol, later-inception,
provider-retry, and UI-contract coverage. Browser JavaScript receives an
independent syntax check with `node --check`.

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

## Recorded checks — 2026-11-06 12:08+05:30

| Check | Result |
|---|---|
| `ruff format --check .` | Passed; 35 files |
| `ruff check .` | Passed |
| `mypy src` | Passed in strict mode; 14 source files |
| `pytest` | 20 passed; one unchanged PA-ISSUE-001 warning |
| `node --check src/quant_portfolio_analytics/static/app.js` | Passed |
| Live `MOREALTY.NS` download | 651 rows; 18/03/2024–06/11/2026 |
| Real `koushikGroww` snapshot | Passed; 6 holdings, 0 errors, non-partial; `MOREALTY.NS` 110 units and 34 methods |
| Browser composed page | Passed; buy/sale entry surfaces, DD/MM dates, stock ledger, realized selector, transaction lists, and provenance rendered |

## Recorded checks — 2026-11-09

| Check | Result |
|---|---|
| Focused Ruff format/lint | Passed for changed Structure and Portfolio runtime/configuration tests |
| Portfolio `pytest` | 25 passed; one unchanged upstream Starlette/httpx deprecation warning |
| PowerShell parser | Passed for setup and supervisor scripts |
| Live local health smoke | `GET http://127.0.0.1:8766/api/health` returned status `ok`, version `0.1.0` |

