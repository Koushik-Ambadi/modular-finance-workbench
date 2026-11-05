# Milestones

## G1 — Transaction-aware facts dashboard

- Completed: 2026-11-05
- Product revisions: `68918e9` (vertical slice), `3494716`
  (provider hardening and gate closure), and `32c46ad` (shared-skill conformance)
- Scope delivered: independent portfolio product; multiple portfolios and
  dated entry lots; cache-first adjusted Yahoo history; versioned facts and
  derived metrics; separate heuristics; typed API; dependency-free dashboard;
  formula, architecture, operations, testing, and provenance documentation.
- Evidence: 13 deterministic tests, strict mypy, Ruff, real Yahoo snapshot and
  second-run cache hits, and composed Brave browser inspection.
- Accepted boundaries: trusted local single user, one SQLite worker, no trade
  recommendation or prediction layer, and no sell/cash/dividend/tax ledger.
- Reopen triggers: a supported flow fails, a metric changes without a method
  version, provider semantics drift, or the accepted deployment boundary grows.
- Shared contribution: quantitative portfolio analytics guidance committed and
  published as skills proposal revision `cb93030`.
