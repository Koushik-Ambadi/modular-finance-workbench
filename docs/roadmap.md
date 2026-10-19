# Roadmap

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-18
Update trigger: priority, scope, or gate state changes.
Source of truth for: planned sequencing and acceptance gates.

## Gate G0 — Agree on the measurement contract

- Status: substantially framed; zone calibration awaiting review
- Goal: agree on the minimal structure inputs, observation semantics, and output boundary before implementation.
- In scope: the first complete structure type (support/resistance zones), primary timeframe and evaluation date window, optional perspective timeframes, evidence-based zone derivation, latest-close reference entry behavior, user-supplied benchmark for relative strength, and raw metric provenance.
- Out of scope: implementation, scanner, dashboard, portfolio tracking, decision engine, trade recommendations.
- Deliverables: project contract, documented metric-methodology requirements, reviewed initial zone method, and G1 acceptance criteria.
- Acceptance evidence: an example request/result can be specified with a user-supplied S/R structure, OHLCV window, primary timeframe, optional context timeframes, reference entry timestamp, and calculation references, without implicit recommendations. The zone calibration proposal in ADR-0004 is accepted, changed, or deferred explicitly.
- Next gate enabled: G1, repository baseline and first vertical slice.

## Candidate future gates

1. Establish the initial code package, input/result contract, deterministic examples, and one complete OHLCV evaluation path for an S/R zone on a primary timeframe; accept optional perspective timeframes only when explicitly requested and available.
2. Expand structure geometry and evidence metrics by explicit contracts.
3. Add free data-source adapters and robust ingestion after the local evaluation flow is stable.
4. Add multi-timeframe composition and downstream tool interface after output semantics stabilize.
5. Consider scanning, dashboards, portfolio context, and decision integration as separate systems.

These candidates are not commitments; their scope depends on G0 decisions and evidence from earlier gates.
