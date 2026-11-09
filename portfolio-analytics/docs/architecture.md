# Architecture

- Status: living
- Intended maturity: production candidate for a trusted, local, single-user deployment
- Last reviewed: 2026-11-05

## Boundary

The product manages multiple portfolios, dated buy lots and sale events per
symbol, reusable adjusted daily market data, and explainable facts/metrics. It surfaces
deterministic investigation candidates but does not recommend trades or claim
predictive power. Forecasting, order execution, authentication, and multi-user
tenancy are outside G1.

```text
browser dashboard / OpenAPI client
              |
          FastAPI routes
              |
       application services
        /               \
portfolio repository   cached market-data service
        |               /                 \
        |         SQLite bars          yfinance adapter
        \               /
         transaction-aware series builder
                       |
             reusable fact graph
                       |
      primitive facts -> derived metrics -> heuristics
                       |
              versioned JSON snapshot
```

## Authority and separation

- Portfolio names, benchmark, currency, buy lots, sale events, and notes are authoritative user
  state in SQLite.
- Stored OHLCV rows are provider observations with symbol, interval,
  adjustment mode, source, and fetch timestamp.
- Price/return series are reusable derived facts. Metrics depend on those
  facts and never fetch or persist data themselves.
- Derived ratios reuse one calculation context per instrument/snapshot.
- Investigation flags consume metric results through a separate heuristic
  layer; they are not facts and are labeled accordingly.

## Stack

| Technology | Responsibility | Why selected | Production boundary |
|---|---|---|---|
| Python 3.12+ | Runtime and numerical orchestration | Existing project language and quant ecosystem | G1 verified on the available Python runtime |
| FastAPI + Pydantic | Typed HTTP contracts and OpenAPI | Small API surface with explicit validation | TLS/auth belong to deployment/multi-user gate |
| SQLite (`sqlite3`) | Portfolios, lots, and cached bars | Atomic local persistence with no service dependency | Move behind the repository protocol for multi-user writes |
| pandas + NumPy + SciPy | Time alignment and financial/statistical calculations | Auditable vector operations and stable statistics | Metric methods remain project-owned and versioned |
| yfinance | Yahoo historical price adapter | Requested, broad free symbol coverage | Research/personal-use source; not an exchange-grade feed |
| HTML/CSS/JavaScript | Lean dashboard | No frontend build chain or CDN runtime dependency | Progressive enhancement; API remains independently usable |

## Operational posture

SQLite WAL, foreign keys, request-scoped connections, explicit transactions,
and idempotent upserts protect the local data path. Market downloads happen
only when compatible coverage is absent or stale. The service exposes health,
cache provenance, and calculation warnings. A single worker is the supported
SQLite deployment for G1; PostgreSQL, authentication, TLS termination,
scheduled refresh, and distributed workers are later production gates.
The process entry reads `QPA_HOST` and `QPA_PORT`, with a loopback-only default
of `127.0.0.1:8766`, and the database remains independently located through
`QPA_DB_PATH`. These same settings permit later container binding and a mounted
database volume without changing the application or sharing runtime state with
the Structure product.

G2 adds a deterministic FIFO accounting layer between the user ledger and the
series builder. It derives remaining units/cost and realized sale facts without
rewriting acquisition history. Market acquisition is isolated per symbol and
performed concurrently; a failure becomes explicit provenance while available
holdings continue. A later history start is accepted and labeled because ETFs
and other instruments may not exist for the full requested lookback.

