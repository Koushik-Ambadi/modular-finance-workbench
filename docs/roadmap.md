# Roadmap

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-21
Update trigger: priority, scope, or gate state changes.
Source of truth for: planned sequencing and acceptance gates.

## Gate G0 — Agree on the measurement contract

- Status: complete
- Goal: agree on the minimal structure inputs, observation semantics, and output boundary before implementation.
- In scope: horizontal S/R anchors, configurable ATR zone baseline, observation-only output, touch/near-approach separation, candle evidence direction, explicit timeframe boundaries, and versioned metric provenance.
- Out of scope: implementation, scanner, dashboard, portfolio tracking, decision engine, trade recommendations.
- Deliverables: project boundary, accepted measurement direction, preserved source conversation, and detailed method-owner records for the baseline zone and raw candle anatomy.
- Acceptance evidence: ADR-0004 and ADR-0005 capture user-approved direction; metric owners state exact current methods and remaining open formulas; no recommendation or aggregate strength score is implied.
- Next gate enabled: G1, first primary-timeframe local OHLCV evaluation path.

## Gate G1 — Reusable OHLCV to primary-timeframe evidence path

- Status: active
- Goal: deliver a standalone end-to-end path from a free market-data API or local file through reusable OHLCV storage, canonical candle series, user-supplied structure analysis, and a versioned machine-readable evidence response.
- In scope: source adapters isolated from calculations; reuse stored data across structures and analysis requests when source, symbol, interval, price-adjustment, and requested coverage are compatible; explicit source/timeframe/history provenance; baseline configurable prior-bar ATR zones; interaction episodes; raw candle anatomy; and independently named evidence fields with formula owners.
- Out of scope for the first stable slice: automated structure discovery, trade decisions or a single weighted score, exhaustive input repair/data-quality policy, nonfree paid feeds, web/MCP/dashboard/scanner/portfolio systems, and any evidence field whose method is undocumented.
- Deliverables: provider/local-file boundary and reuse contract; canonical data representation; core request/result contract; first reproducible evidence catalog; derivation documentation; implementation verification; and sample machine-readable output.
- Acceptance evidence: the same compatible stored candle series can serve multiple structure/timeframe analyses without redundant source acquisition; source and transformation provenance are visible; outputs trace to exact bars/configurations/method versions; and evidence fields remain separate without verdict language.
- Sequence within G1: (1) settle minimal request, local-file schema, cache identity/freshness and candle transformation rules; (2) implement source ingestion and reuse; (3) keep calculation logic source-independent; (4) add touch/reaction/volume/candle observations one documented method at a time; (5) stabilize the output contract.
- Next gate enabled: G2, broadened timeframe, benchmark, liquidity, decay, and additional-structure evidence after the reusable primary flow is stable.

## Candidate future gates

1. Define deterministic, versioned candle-pattern labels after rule thresholds and context semantics are accepted.
2. Add optional lower-timeframe path evidence with session/time alignment and separate parent/child events.
3. Add reaction excursion, time-to-event, revisit, break/return, and behavior-change measures with explicit horizons and censoring.
4. Add volume baselines, user-supplied benchmark relative performance, and liquidity observations only where required source fields are available.
5. Add historical recency/decay summaries while retaining unweighted raw episode evidence.
6. Add remaining structure geometries and downstream interface after output semantics stabilize.
7. Consider scanning, dashboards, portfolio context, MCP integration, and decision integration as separate systems.

The portfolio dashboard requested on 2026-11-05 is being implemented as the
separate [`portfolio-analytics/`](../portfolio-analytics/) product. Its roadmap
does not change this engine's G1 scope or make portfolio behavior part of the
structure-analysis package.

At repository level, both products now sit inside the modular finance-kit
direction recorded by project rule PRJ-007. Likely future product gates include
strategy definitions and backtests, reminders/targets, decision and event
journals, technical/fundamental context, news/sentiment/policy evidence,
cross-portfolio analysis, and additional markets or macro series. These remain
uncommitted until current daily-use products expose a concrete need and an
acceptance contract.

These candidates are not commitments; their scope depends on G0 decisions and evidence from earlier gates.
