# Portfolio Analytics Dashboard

A separate facts-first portfolio analytics product for multiple editable
portfolios and multiple dated entry lots per stock. It compares each portfolio
and holding with a configurable benchmark, reuses locally cached Yahoo market
data, and keeps facts, derived metrics, and investigation heuristics explicit.

This is analysis software, not investment advice, a recommendation engine, or
an execution system. Yahoo data accessed through yfinance is intended for
research/personal use under the applicable Yahoo terms.

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\portfolio-dashboard.exe
```

Open <http://127.0.0.1:8000>. OpenAPI is at
<http://127.0.0.1:8000/docs>. The default database is
`data/portfolio-analytics.sqlite3`; override it with `QPA_DB_PATH`.

The first start creates an editable Indian-market dummy portfolio with two
dated `RELIANCE.NS` entries plus `ICICIBANK.NS` and `SUNPHARMA.NS`, benchmarked
against `^NSEI`. Analytics requests check compatible stored bars before any
download. Use the Refresh action to request current coverage.

## Supported G1 flow

- create, rename, configure, and delete multiple portfolios;
- add, edit, remove, and duplicate dated entry lots;
- obtain adjusted daily OHLCV through a cache-first yfinance adapter;
- calculate portfolio and per-holding performance, risk, benchmark, tail, and
  distribution metrics from one reusable fact graph;
- inspect calculation methods, data provenance, warnings, and separately
  labeled investigation flags.

See [`docs/README.md`](docs/README.md) for architecture, metric formulas,
verification, current constraints, and the roadmap.

