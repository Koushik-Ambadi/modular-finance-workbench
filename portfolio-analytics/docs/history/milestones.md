# Milestones

## G1 — Transaction-aware facts dashboard

- Completed: 2026-11-05
- Product revision: `68918e9` plus the immediately following provider-hardening
  and gate-closure commit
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
