# Application and Dashboard

## Responsibility

- Module ID: PA-APP
- Status: verified for G2
- Ownership: compose repositories/services, expose typed HTTP routes, and render
  the dependency-free dashboard.
- Entry points: `quant_portfolio_analytics.api:app`, `/`, `/docs`, `/api/*`.
- Non-goals: formula ownership, direct SQL, provider-specific calculations, or
  predictive narratives.

The API returns one analytics snapshot used by all dashboard panels so tiles,
tables, and charts cannot silently calculate different versions of a metric.
The UI labels facts, derived metrics, and heuristics separately, displays data
as-of/source/warnings, and supports portfolio/lot create, edit, and delete flows.

G2 exposes stock-name/thesis-aware buy and averaging entry, partial/full sale
entry, FIFO realized-period summaries, complete per-stock metric ledgers, and
sale/buy audit lists. Dates display as `DD/MM/YYYY` (compact chart labels use
`DD/MM/YY`); buy and sale forms pair a typed date with a native calendar picker.
Portfolio changes launch an asynchronous snapshot request with a generation
guard so a slower prior selection cannot overwrite the current portfolio.
Unavailable symbols remain visible with errors while healthy holdings render.

The console entry point reads `QPA_HOST` and `QPA_PORT`, defaulting to the
loopback-only `127.0.0.1:8766`. `QPA_DB_PATH` continues to own the persistence
location. The root Windows launcher supervises the process with bounded restart
backoff and creates no service or privileged operating-system configuration.
The same environment contract supports later container binding to `0.0.0.0`
and an explicit database volume without coupling this product to Structure.

Target maturity is a trusted local production candidate. Deployment behind TLS,
authentication, authorization, CSRF protection for cookie-based sessions, and
multi-tenant isolation are explicitly outside the G1 safe boundary.

`tests/test_api.py` verifies the metric catalog, seeded multi-entry portfolio,
analytics snapshot, second-request cache reuse, and lot CRUD with a fake
provider. A 2026-11-05 browser smoke check verified the composed page with the
real cached four-symbol dataset, including all 34 methods, performance chart,
holdings, dated lots, heuristic queue, and provenance.

On 2026-11-06, the API suite additionally verified sale CRUD/FIFO output,
oversell rejection, partial-symbol snapshots, and the new static UI contract.
The browser rendered the G2 stock selector, realized-period summary, buy/sale
lists, date formatting, and provenance against the migrated local database.

