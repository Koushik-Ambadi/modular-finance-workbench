# Application and Dashboard

## Responsibility

- Module ID: PA-APP
- Status: verified for G1
- Ownership: compose repositories/services, expose typed HTTP routes, and render
  the dependency-free dashboard.
- Entry points: `quant_portfolio_analytics.api:app`, `/`, `/docs`, `/api/*`.
- Non-goals: formula ownership, direct SQL, provider-specific calculations, or
  predictive narratives.

The API returns one analytics snapshot used by all dashboard panels so tiles,
tables, and charts cannot silently calculate different versions of a metric.
The UI labels facts, derived metrics, and heuristics separately, displays data
as-of/source/warnings, and supports portfolio/lot create, edit, and delete flows.

Target maturity is a trusted local production candidate. Deployment behind TLS,
authentication, authorization, CSRF protection for cookie-based sessions, and
multi-tenant isolation are explicitly outside the G1 safe boundary.

`tests/test_api.py` verifies the metric catalog, seeded multi-entry portfolio,
analytics snapshot, second-request cache reuse, and lot CRUD with a fake
provider. A 2026-11-05 browser smoke check verified the composed page with the
real cached four-symbol dataset, including all 34 methods, performance chart,
holdings, dated lots, heuristic queue, and provenance.

