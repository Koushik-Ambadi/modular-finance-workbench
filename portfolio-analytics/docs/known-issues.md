# Known Issues

## PA-ISSUE-001 — TestClient dependency deprecation

- Status: OPEN / low severity
- Observed: 2026-11-05 during the passing deterministic test suite
- Symptom: FastAPI's current `TestClient` re-export emits a Starlette warning
  that `httpx` support is deprecated in favor of a future `httpx2` package.
- Product impact: none; only the test harness imports `TestClient`.
- Current action: retain the supported FastAPI test path and do not suppress the
  warning. Re-evaluate when FastAPI's official testing guidance migrates.
- Closure evidence: tests use the officially supported replacement with no
  warning and the API contract suite still passes.

## Accepted G1 constraints

- SQLite supports one local application worker; multi-process write scaling is
  deferred.
- yfinance is a research/personal-use adapter and is not a guaranteed or
  exchange-grade source.
- G1 entry lots model contributions and unrealized positions. Sells, realized
  P&L, cash, dividends, taxes, and FX translation are not implemented.
- Market-session calendars use a conservative staleness tolerance rather than
  an exchange calendar in G1.

