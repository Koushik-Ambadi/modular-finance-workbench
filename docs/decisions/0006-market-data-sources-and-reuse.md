# ADR 0006: API/local-file market data and reusable OHLCV

- Status: accepted direction; provider, cache policy, and file schema remain open
- Date: 2026-10-21
- Decision owner: project
- Source: project-owner clarification in the 2026-10-21 planning conversation.

## Context

The first implementation accepts OHLCV bars already created by its caller.
The intended standalone project must also obtain data from free APIs (the
earlier POC used yfinance) and local files. The same instrument and candle
series may be analyzed repeatedly for different structures, windows, or
timeframes. Re-fetching on each request is unnecessary and can make results
less reproducible.

## Decision

1. Support market data from a free API adapter and a local-file adapter. The
   provider and first file schema are not selected by this decision.
2. Normalize inputs into one canonical OHLCV representation consumed by
   source-independent analysis calculations.
3. Persist/reuse compatible candle data across analysis requests. Compatibility
   must account for instrument, source identity, interval, coverage,
   price-adjustment convention, and relevant source parameters.
4. Keep source provenance, requested versus actual time coverage, and any
   timeframe-transformation method/version available to the evidence result.
5. Do not silently trust stale or incomplete stored data. Define freshness,
   refresh/invalidation, and completeness semantics before the store is used by
   analysis reports.
6. Keep ingestion resilience and comprehensive data-quality repair outside
   the first functional path. Basic parsing and OHLC invariants remain necessary
   to avoid invalid calculations; validation gaps and assumptions are recorded.
7. The core returns evidence only. Data acquisition does not imply structure
   discovery, a trade recommendation, or automated execution.

## Alternatives and trade-offs

- Re-fetching for each analysis is simpler but wastes requests, adds latency,
  and can produce inconsistent source snapshots across structures.
- A single hard-coded provider is initially simple but couples behavior to
  provider availability, limits, and data semantics; use a replaceable adapter.
- Treating any local file as self-describing is convenient but cannot safely
  determine symbol, interval, timezone, or adjustment conventions; require
  explicit metadata or request parameters.
- Resampling every requested interval without preserving source interval and
  method loses provenance and can change candle/session semantics; preserve
  transformation lineage and report timeframes separately.

## Consequences and unresolved method/operation choices

The next implementation planning work must define a minimal local OHLCV file
contract, instrument identity, adjustment policy, cache identity and freshness,
partial-coverage behavior, storage backend, and candle aggregation/session
rules. Select an initial free provider based on current availability and
document its limitations at implementation time. The provider adapter may
initially assume mostly clean data but must not bypass the canonical OHLCV
invariants required by calculations.

## Reconsider when

Observed provider revisions, stale-data reuse, source incompatibility, or
timeframe/session mismatches show that the cache identity, refresh policy, or
normalization contract fails to preserve reproducible evidence.
