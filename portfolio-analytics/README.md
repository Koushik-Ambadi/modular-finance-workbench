# Portfolio Analytics Dashboard

A separate facts-first portfolio analytics product for multiple editable
portfolios, dated buy lots, partial/full sale events, and FIFO realized P&L. It
compares each portfolio and holding with a configurable benchmark, reuses
locally cached Yahoo market data, and keeps facts, derived metrics, and
investigation heuristics explicit.

This is analysis software, not investment advice, a recommendation engine, or
an execution system. Yahoo data accessed through yfinance is intended for
research/personal use under the applicable Yahoo terms.

## Run locally

From the repository root on Windows, run `setup-apps.bat` once and then
`start-portfolio.bat`. The copy-anywhere launcher uses the shared repository
`.venv`, restarts after abnormal exits, and does not request administrator
permissions.

The equivalent package-level development setup remains:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\portfolio-dashboard.exe
```

Open <http://127.0.0.1:8785>. OpenAPI is at
<http://127.0.0.1:8785/docs>. The default database is
`data/portfolio-analytics.sqlite3`; override it with `QPA_DB_PATH`.
Override the bind address and port with `QPA_HOST` and `QPA_PORT`. Keep
`127.0.0.1` for local use; use `0.0.0.0` only inside the intended container or
trusted deployment boundary.

The first start creates an editable Indian-market dummy portfolio with two
dated `RELIANCE.NS` entries plus `ICICIBANK.NS` and `SUNPHARMA.NS`, benchmarked
against `^NSEI`. Analytics requests check compatible stored bars before any
download. Use the Refresh action to request current coverage.

## Supported daily-use flow

- create, rename, configure, and delete multiple portfolios;
- add, edit, remove, and duplicate dated buy/average lots with thesis notes;
- record timestamped partial/full sales with FIFO realized P&L and all-time,
  quarter, fiscal-year, or custom-date review;
- obtain adjusted daily OHLCV through a cache-first yfinance adapter;
- calculate portfolio and per-holding performance, risk, benchmark, tail, and
  distribution metrics from one reusable fact graph;
- inspect calculation methods, data provenance, warnings, and separately
  labeled investigation flags.
- inspect the complete metric ledger for every stock in a portfolio;
- continue with a partial, explicitly labeled snapshot if one ticker is
  unavailable or has shorter post-inception history.

See [`docs/README.md`](docs/README.md) for architecture, metric formulas,
verification, current constraints, and the roadmap.

