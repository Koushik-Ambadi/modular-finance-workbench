# Data Platform

## Responsibility

- Module ID: PA-DATA
- Status: implemented and deterministically verified
- Ownership: validate and persist portfolios/lots, normalize provider bars, and
  satisfy date coverage from compatible cache before network download.
- Public boundary: repositories plus `CachedMarketDataService`.
- Invariants: positive lot quantity/price, ISO dates, uppercase symbols,
  foreign-key cascades, unique bar identity `(symbol, interval, adjusted, date)`.

SQLite uses request-scoped connections, foreign keys, WAL, explicit
transactions, and parameterized SQL. Provider failures preserve existing cache
and surface a typed error; partial downloads are upserted atomically. The Yahoo
adapter uses adjusted daily OHLC, an inclusive requested start, and converts
the provider's exclusive end convention explicitly.

Target maturity is a local single-user production candidate. Authentication,
encrypted secrets, server database migrations, and distributed locks are not
needed for the no-secret G1 local boundary and are deferred to deployment work.

`tests/test_storage_and_cache.py` verifies independent portfolios, multiple
entries for one symbol, update/delete/cascade-facing repository behavior, a
zero-download compatible cache hit, and missing-tail-only extension.

