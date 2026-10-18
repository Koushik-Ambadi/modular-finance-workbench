# Roadmap

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-18
Update trigger: priority, scope, or gate state changes.
Source of truth for: planned sequencing and acceptance gates.

## Gate G0 — Agree on the measurement contract

- Status: active
- Goal: agree on the minimal structure inputs, observation semantics, and output boundary before implementation.
- In scope: review the preserved prototypes; choose the first complete structure types and timeframe behavior; define raw metric conventions, provenance, and non-goals.
- Out of scope: implementation, scanner, dashboard, portfolio tracking, decision engine, trade recommendations.
- Deliverables: reviewed project brief, initial contract, architecture decision(s), and G1 acceptance criteria.
- Acceptance evidence: both parties agree that an example input and output communicate the same measurable observations without implicit recommendations.
- Next gate enabled: G1, repository baseline and first vertical slice.

## Candidate future gates

1. Establish the initial code package, deterministic fixtures, and one complete OHLCV evaluation path.
2. Expand structure geometry and evidence metrics by explicit contracts.
3. Add free data-source adapters and robust ingestion after the local evaluation flow is stable.
4. Add multi-timeframe composition and downstream tool interface after output semantics stabilize.
5. Consider scanning, dashboards, portfolio context, and decision integration as separate systems.

These candidates are not commitments; their scope depends on G0 decisions and evidence from earlier gates.
