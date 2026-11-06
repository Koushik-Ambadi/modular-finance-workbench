# Data Platform

## Responsibility

- Module ID: PA-DATA
- Status: G2 verified
- Ownership: validate and persist portfolios/buy lots/sale events, normalize provider bars, and
  satisfy date coverage from compatible cache before network download.
- Public boundary: repositories plus `CachedMarketDataService`.
- Invariants: positive buy/sale quantity and price, timezone-aware sale
  timestamps, no sale beyond eligible units, ISO storage dates, uppercase symbols,
  foreign-key cascades, unique bar identity `(symbol, interval, adjusted, date)`.

SQLite uses request-scoped connections, foreign keys, WAL, explicit
transactions, and parameterized SQL. Provider failures preserve existing cache
and surface a typed error; partial downloads are upserted atomically. The Yahoo
adapter uses adjusted daily OHLC, an inclusive requested start, and converts
the provider's exclusive end convention explicitly.

Target maturity is a local single-user production candidate. Authentication,
encrypted secrets, server database migrations, and distributed locks are not
needed for the no-secret G1 local boundary and are deferred to deployment work.

G2 adds an additive startup migration for optional lot display names and a
separate sale-event table. Buy history is never overwritten to represent a
sale. Ledger validation runs before sale creation/update and before a buy edit
or deletion that could invalidate later sales. One empty Yahoo response is
retried once; acquisition failures are isolated per symbol by the service.
Normal cache reads extend a missing tail but accept and label a later available
start instead of repeatedly requesting a likely pre-inception head gap. An
explicit force refresh re-requests the full interval when older coverage is
actually needed.

`tests/test_storage_and_cache.py` verifies independent portfolios, multiple
entries for one symbol, update/delete/cascade-facing repository behavior, a
zero-download compatible cache hit, missing-tail-only extension, schema
migration, and bounded empty-response retry.

