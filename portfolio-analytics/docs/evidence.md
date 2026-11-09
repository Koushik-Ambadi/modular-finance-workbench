# G1 Evidence

This record maps the completed gate claims to durable, reproducible evidence.
Market values are time-sensitive; the evidence claim is that the documented
pipeline produced a coherent snapshot, not that a quoted value remains current.

| Claim | Evidence | Reproduction |
|---|---|---|
| Multiple portfolios and dated entry lots are first-class | SQLite repository and API contract tests, including create/update/delete and two entries in one symbol | `pytest tests/test_storage_and_cache.py tests/test_api.py` |
| Metrics reuse one fact graph | cached-property unit fixture and the single analytics snapshot consumed by every panel | `pytest tests/test_metrics.py` |
| Formula and classification contracts are explicit | 34 emitted methods map to facts or derived metrics in `metrics.md`; heuristics are separately labeled | `GET /api/metrics`; inspect `docs/metrics.md` |
| Market data is cache-first and source-scoped | deterministic extension/hit tests plus a real repeat snapshot with 4/4 cache hits | `pytest tests/test_storage_and_cache.py`; run the README smoke workflow twice |
| Real provider integration works | 2026-11-05 Yahoo run returned the three-stock demo and `^NSEI`, with 1,235 benchmark rows downloaded on the first successful pass | daily log and PA-ISSUE-002..004 closure evidence |
| Composed UI renders the same backend facts | Brave inspection showed the summary, chart, 34-method ledger, queue, holdings, four lots, and provenance; server logged successful root/static/API requests | run `portfolio-dashboard`, open `http://127.0.0.1:8766` |
| Static quality gates pass | Ruff format/lint, strict mypy over 13 source files, and 13 tests | commands in `docs/testing.md` |

Known production boundaries—including single-worker SQLite, no authentication,
and personal/research Yahoo use—remain explicit in `known-issues.md` and are not
silently promoted to closed capabilities.

## Shared-skill conformance

- Checked revision for the runtime increment: refreshed shared-main and project
  branch revision `3d20ce4`; the earlier quantitative proposal has been adopted
  into shared main.
- Conformant conventions: immutable dated lots, contribution-adjusted return
  construction, provider normalization, two-edge cache coverage, emitted
  provenance, one reusable fact graph, fact/derived/heuristic classification,
  method versions, null reasons, and backend-owned UI values.
- Compatibility mapping: G1 stores daily adjusted INR/Yahoo bars under a source
  identifier that encodes provider and adjustment mode. Interval and currency
  are product invariants rather than independent cache-key columns.
- Migration owner and trigger: the data-platform module must expand the cache
  identity before supporting another provider, interval, adjustment mode, or
  currency-conversion policy.

## G2 evidence — 2026-11-06

| Claim | Evidence | Reproduction |
|---|---|---|
| Repeated buys remain auditable and partial sales reconcile | Separate buy/sale tables, FIFO accounting module, fee-aware hand fixture, and oversell rejection | `pytest tests/test_analytics.py tests/test_api.py` |
| Realized P&L supports useful periods without duplicate formulas | One realized-event ledger feeds all-time and selected all/quarter/FY/custom summaries | API test plus `docs/metrics.md` |
| One bad symbol cannot erase healthy holdings | Per-symbol acquisition isolation and unavailable holding/provenance rows | `test_one_failed_symbol_keeps_available_portfolio_analytics` |
| Later-inception ETF history is usable | Cache regression plus live `MOREALTY.NS` and real six-holding portfolio checks | `test_cached_post_inception_history_survives_unfillable_head_gap`; PA-ISSUE-005 |
| Individual stock facts are visible | Browser rendered selector, position summary, and complete 34-method ledger from the shared backend snapshot | 2026-11-06 browser tree |
| Dates and daily-use forms are consistent | Browser rendered DD/MM/YYYY transaction/provenance dates; buy and sale dialogs provide text plus native date controls | HTML contract test, JavaScript syntax check, browser inspection |

The G2 conformance check against quantitative-portfolio skill `cb93030` found
one reusable refinement: a cache must distinguish valid post-inception history
from an acquisition failure and should not repeatedly request a known-unfillable
head gap. The validated proposal was committed and published as skills revision
`da217fb`. Product behavior conforms: requested/available ranges and partial
status are explicit, failed symbols remain visible, compatible cache survives
fill failure, and real closure evidence covers the observed ETF case.
