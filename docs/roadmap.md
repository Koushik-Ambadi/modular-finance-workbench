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

## Gate G1 — Primary-timeframe S/R evidence path

- Status: active
- Goal: implement one deterministic horizontal S/R evaluation using user-supplied OHLCV, configurable prior-bar ATR zones, continuous interaction episodes, boundary-close observations, and raw candle anatomy.
- In scope: explicit symbol/history window/timeframe; resistance-high or support-low anchor; baseline period 14 and multiplier 0.5 as configurable defaults; requested nested-width sensitivity; continuous interaction episodes; OHLC candle anatomy; versioned result evidence and provenance.
- Out of scope: near-approach events until their threshold is defined, automated structure discovery, trade decisions, single weighted score, provider ingestion, complete pattern catalog until rules are documented, intrabar enrichment, time-decay summaries, sector/index/liquidity context, target and invalidation scenario evaluation.
- Deliverables: input/result contract, calculation modules, method documentation, and reproducible evidence examples.
- Acceptance evidence: outputs can be traced to source candles and configuration; continuous candles are one episode; exact-boundary intersections are consistent; no future ATR is used for a prior candle; no decision-shaped output is emitted.
- Next gate enabled: G2, secondary/intrabar and contextual evidence after the primary path's semantics stabilize.

## Candidate future gates

1. Add deterministic, versioned candle-pattern labels after rule thresholds and context semantics are accepted.
2. Add optional lower-timeframe intrabar analysis with session/time alignment and separate parent/child events.
3. Add configurable historical recency and behavior-change summaries while retaining raw episodes.
4. Add benchmark/index, sector, volume-baseline, spread/liquidity, and relative-volatility context using declared sources.
5. Add free data-source adapters and robust ingestion after the local evaluation flow is stable.
6. Add remaining structure geometry and downstream interface after output semantics stabilize.
7. Consider scanning, dashboards, portfolio context, and decision integration as separate systems.

These candidates are not commitments; their scope depends on G0 decisions and evidence from earlier gates.
