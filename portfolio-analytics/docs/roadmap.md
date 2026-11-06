# Roadmap

## Gate G1 — Transaction-aware facts dashboard

- Status: complete on 2026-11-05
- Goal: a lean end-to-end dashboard for multiple editable portfolios and dated
  entry lots, backed by reusable cached market data and documented metrics.
- In scope: portfolio/lot CRUD, dummy portfolio, yfinance refresh with cache
  reuse, benchmark comparison, portfolio and holding metrics, fact/derived/
  heuristic separation, OpenAPI, tests, and operating documentation.
- Out of scope: prediction, recommendations, order execution, tax accounting,
  dividends/cash ledger, authentication, multi-user tenancy, and paid feeds.
- Acceptance evidence: deterministic metric fixtures; repository/API tests;
  cache-hit test proving no duplicate provider call; browser smoke check; all
  emitted metrics mapped to `metrics.md`.
- Stop condition: supported flows pass and remaining production dimensions are
  explicit.
- Closure: deterministic gates passed, real Yahoo refresh and cache reuse were
  observed, and the composed dashboard was inspected in a browser. See
  [`evidence.md`](evidence.md) and
  [`history/milestones.md`](history/milestones.md).

## Candidate gates

1. Corporate actions, dividends, sells, cash balance, and realized/FIFO tax lots.
2. Configurable benchmarks, risk-free curves, factor models, and sector/factor
   exposure with licensed reference data.
3. Authentication, PostgreSQL, migrations, background refresh, observability,
   backups, and deployed TLS.
4. Walk-forward prediction/evaluation as a separate evidence-producing system.

## Gate G2 — Daily-use transaction ledger and resilient analysis

- Status: complete on 2026-11-06
- Goal: make the portfolio product reliable for daily entry, averaging, partial
  sales, realized P&L review, and per-stock investigation even when one market
  symbol is unavailable.
- In scope: optional stock display name and expanded buy thesis note; repeat buy
  lots; timestamped partial/full sales; FIFO cost realization; all-time,
  current-quarter, current-fiscal-year, and custom-date realized P&L; per-stock
  metric detail; DD/MM/YYYY display and typed-plus-calendar entry; asynchronous
  portfolio switching; isolated symbol failures with visible warnings.
- Accounting boundary: buys are external contributions and sale proceeds are
  external withdrawals for time-weighted daily returns. Cash retained after a
  sale, dividends, taxes, corporate-action lots, shorts, and alternative lot
  selection are deferred until a cash ledger exists.
- Acceptance evidence: repository/API tests for averaging, oversell rejection,
  FIFO partial realization, period filtering, schema migration, and one failed
  ticker alongside successful holdings; full static gates; live `MOREALTY.NS`
  provider check; browser verification of buy, sale, switching, dates, and
  stock-detail surfaces.
- Stop condition: all supported ledger paths reconcile and one unavailable
  ticker no longer prevents the remaining portfolio from rendering.
- Closure: 20 deterministic tests and static gates passed; live provider and
  real six-holding portfolio checks passed; `MOREALTY.NS` used its valid
  post-inception cache and emitted all stock methods; the composed dashboard was
  inspected in a browser. See `evidence.md` and `history/milestones.md`.

## Finance-kit direction after G2

Future gates may add cross-portfolio groups and combined/attribution analytics;
cash/dividend/tax and corporate-action accounting; strategies, backtests, and
event journals; reminders and targets; fundamentals and technical evidence;
news, market/investor sentiment, institution and policy context; and additional
asset classes. Bonds may first enter as macro/rate context before direct bond
portfolio support. Each capability needs its own evidence contract and should
be added from observed daily-use needs rather than as an all-at-once platform.

