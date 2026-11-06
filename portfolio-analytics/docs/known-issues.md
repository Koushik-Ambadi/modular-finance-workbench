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

## PA-ISSUE-002 — yfinance default cache path was not writable

- Status: RESOLVED on 2026-11-05
- Symptom: the first real-provider smoke check failed with yfinance/Peewee
  `OperationalError: unable to open database file`, followed by an empty
  download for `ICICIBANK.NS`.
- Root cause: yfinance attempted to create its own timezone/cookie SQLite cache
  under a default user location unavailable to the managed runtime.
- Resolution: the Yahoo adapter now receives a product-owned writable cache
  directory beside the configured application database and configures
  yfinance's cache before download.
- Closure evidence: `test_yahoo_provider_places_its_internal_cache_in_writable_product_data`
  plus the 2026-11-05 repeated real-provider smoke check, which returned the
  complete four-symbol snapshot and then served every symbol from cache.

## PA-ISSUE-003 — yfinance repair mode introduced an undeclared optional dependency

- Status: RESOLVED on 2026-11-05
- Symptom: after the writable-cache fix, a real `^NSEI` download failed because
  yfinance 1.8.0 repair mode attempted to import uninstalled `sklearn`.
- Root cause: `repair=True` expands the adapter's dependency/behavior beyond
  ordinary adjusted OHLC retrieval, but scikit-learn is not declared by
  yfinance as a required dependency for the base download path.
- Resolution: keep `repair=False` for the lean deterministic adapter. Suspicious
  units/data quality must be surfaced and handled through an explicit audited
  repair gate rather than a hidden provider-side model.
- Regression evidence: `test_yahoo_download_avoids_optional_repair_dependency`.
  The corrected real-provider smoke check downloaded the previously missing
  benchmark successfully.

## PA-ISSUE-004 — Cache attempted to fill a non-trading head gap

- Status: RESOLVED on 2026-11-05
- Symptom: the corrected real-provider run tried to download 2021-11-05 through
  2021-11-07 before an existing series beginning 2021-11-08; Yahoo returned no
  bars for that holiday/weekend-only interval.
- Root cause: tail freshness allowed a non-trading-day tolerance, but head
  coverage attempted to fill every calendar gap.
- Resolution: apply the same configured calendar-day tolerance at both coverage
  edges. A gap inside the tolerance is a compatible cache hit; a larger gap is
  still downloaded and validated.
- Regression evidence: `test_cache_accepts_non_trading_day_gap_at_requested_start`.
  The corrected real-provider smoke check treated all four compatible series as
  cache hits on its second run.

## PA-ISSUE-005 — Post-inception ETF history aborted the portfolio

- Status: RESOLVED on 2026-11-06
- Reported symptom: adding `MOREALTY.NS` produced “Yahoo returned no daily data”
  and prevented the other portfolio entries from rendering.
- Independent reproduction: live yfinance returned 651 adjusted daily rows from
  18/03/2024 through 06/11/2026. The product later requested the missing
  06/11/2021–17/03/2024 head interval before the ETF existed; Yahoo correctly
  returned no observations for that interval and the all-or-nothing service
  promoted it to a whole-portfolio failure.
- Root cause: cache coverage treated every requested head gap as required and
  service orchestration did not isolate per-symbol acquisition failures.
- Resolution: ordinary cache reads reuse later-starting history and label the
  shorter range; only explicit force refresh re-requests the full interval.
  Existing cache remains usable when a fill fails. Symbol acquisitions are
  isolated and bounded concurrently, and failed holdings remain visible with
  error provenance while other analytics continue.
- Regression evidence:
  `test_cached_post_inception_history_survives_unfillable_head_gap` and
  `test_one_failed_symbol_keeps_available_portfolio_analytics`.
- Closure evidence: the real `koushikGroww` portfolio returned six holdings,
  zero symbol errors, and a non-partial snapshot. `MOREALTY.NS` used 651 cached
  sessions from 18/03/2024, valued 110 units, and emitted all 34 stock methods.

## Accepted G1/G2 constraints

- SQLite supports one local application worker; multi-process write scaling is
  deferred.
- yfinance is a research/personal-use adapter and is not a guaranteed or
  exchange-grade source.
- G2 records sales and FIFO realized P&L. Retained cash, dividends, taxes,
  corporate actions, alternative lot selection, shorts, and FX translation are
  not implemented.
- Market-session calendars use a conservative staleness tolerance rather than
  an exchange calendar in G1.

