# Market data ingestion and reuse

Status: planned contract; no source adapter or store is implemented.
Created: 2026-10-21
Last reviewed: 2026-10-21
Update trigger: a provider, local-file schema, canonical bar representation,
storage format, freshness rule, or transformation method changes.
Source of truth for: data-source boundary and OHLCV reuse behavior.
Does not own: market metric formulas or trade decisions.
Related: [ADR-0006](decisions/0006-market-data-sources-and-reuse.md),
[architecture](architecture.md), and [metric methods](metrics/README.md).

## Intended responsibility

Accept OHLCV from either a free API (the existing POC used yfinance; the
production adapter is not selected) or a user-provided local file. Normalize
both to a source-independent candle representation, retain source and
transformation provenance, and make compatible stored candle data reusable
for multiple structures or analysis requests. The analysis calculations must
not depend on which adapter supplied the bars.

```text
API adapter ─────┐
                 ├─> canonical OHLCV series ─> local persistent store ─┐
local-file adapter┘                                                     ├─> analysis request
                         timeframe transformation ──────────────────────┘
```

The standalone core returns evidence observations. It does not place orders,
recommend trades, discover structures, scan markets, or combine external macro
and news context.

## Initial assumptions and guardrails

- Initial scope uses available free data and local files; a provider is a
  replaceable adapter, not a dependency of calculation modules.
- A downloaded/imported candle series is reused for multiple structures and
  compatible analysis windows/timeframes instead of reacquired per structure.
- Reuse requires an explicit compatibility identity: instrument identity,
  source/provider, source interval, requested time coverage, price-adjustment
  convention, and relevant provider parameters. The exact storage/key schema
  remains to be designed.
- Because current/latest bars can change and vendors may revise history, a
  stored series must not be silently treated as fresh. Cache freshness,
  refresh/invalidation, and provider revision policy must be defined before
  persisted data drives reports.
- Keep raw/source identity and normalized series identity distinguishable.
  Reports record provider or file identity, retrieval/import time, source
  interval, requested range, price-adjustment policy, transformation version,
  and the actual candle range used when available.
- A file's schema is an explicit input contract. The first supported local
  format may be a simple OHLCV CSV, but column names, timezone/timestamp
  format, interval declaration, symbol, and adjustment semantics have not yet
  been selected.
- The first flow may assume provider/file rows are otherwise clean, as scoped
  by the project owner. It still requires basic parseability and the domain
  invariants needed to calculate OHLC safely; comprehensive gap repair,
  exchange-calendar validation, corporate-action reconciliation, retry
  policy, and source-quality scoring are later hardening work.
- A failed or incomplete retrieval must not be confused with a complete cached
  interval. Completeness/freshness metadata is part of the store contract.

## Timeframes and candle transformation

The requested history window and analysis interval are explicit. Data can be
read directly at that interval or transformed from a declared finer interval
when a deterministic aggregation rule and session/calendar boundary are
available. Each resulting candle identifies its source bars or at minimum its
source interval, transformation method/version, and as-of boundary. Daily,
weekly, and intraday candles must not be blended into one event stream.

Open decisions before implementation:

- whether source is fetched at requested interval or at a canonical finer
  interval for later aggregation;
- OHLCV aggregation conventions (first open, maximum high, minimum low, last
  close, summed volume are candidates, not yet approved methods);
- exchange session, timezone, extended-hours, holiday, and partial-candle
  treatment;
- treatment of provider adjustment modes and corporate actions;
- cache backend, key schema, freshness windows, refresh behavior, and how
  manually supplied files are versioned/identified;
- stable free source selection and its current interval/history limitations.

These details affect comparability and correctness and are not delegated to
implicit adapter defaults.

## Current implementation state

No provider adapter, local-file reader, persistent store, candle builder, or
timeframe transformation exists. `AnalysisRequest` accepts already-created
`OHLCVBar` objects in memory. See the [core module record](../src/market_structure_evidence_engine/README.md).
