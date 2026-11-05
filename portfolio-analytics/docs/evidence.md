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
| Composed UI renders the same backend facts | Brave inspection showed the summary, chart, 34-method ledger, queue, holdings, four lots, and provenance; server logged successful root/static/API requests | run `portfolio-dashboard`, open `http://127.0.0.1:8000` |
| Static quality gates pass | Ruff format/lint, strict mypy over 13 source files, and 13 tests | commands in `docs/testing.md` |

Known production boundaries—including single-worker SQLite, no authentication,
and personal/research Yahoo use—remain explicit in `known-issues.md` and are not
silently promoted to closed capabilities.

## Shared-skill conformance

- Checked revision: skills proposal `cb93030` on
  `project/market-structure-evidence-engine`; approved shared-main baseline
  remains `094606f` until the proposal is reviewed.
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
