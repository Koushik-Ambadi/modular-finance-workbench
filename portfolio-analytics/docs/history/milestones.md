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

## G2 — Daily-use transaction ledger and resilient analysis

- Completed: 2026-11-06
- Product revisions: `7d81c18` (gate/direction), `14c11df` (ledger and
  accounting), and `66b6491` (daily-use UI, ETF resilience, and closure)
- Scope delivered: stock-name/thesis-aware buy and average entries; timezone-
  aware partial/full sale events; FIFO realized P&L and period selection;
  sale-adjusted time-weighted returns; full per-stock metric UI; consistent
  dates; asynchronous portfolio switching; isolated and concurrent symbol
  acquisition; later-inception/cache fallback behavior.
- Evidence: 20 deterministic tests, Ruff, strict mypy, JavaScript syntax check,
  live Yahoo verification, real `koushikGroww` six-holding snapshot, and
  composed browser inspection.
- Defect closure: PA-ISSUE-005 records the `MOREALTY.NS` reproduction, root
  cause, regression tests, and real closure evidence.
- Shared contribution: post-inception coverage, stale-cache fallback, and
  per-symbol isolation guidance validated and published as skills `da217fb`.
- Accepted boundaries: sales are FIFO withdrawals; no retained cash, dividends,
  tax accounting, corporate actions, shorts, or alternative lot selection.
- Next decision: select a later finance-kit gate from observed daily use;
  cross-portfolio grouping is documented but not yet implemented.
