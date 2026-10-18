# Project-Specific Rules

- Status: living
- Project identity: Market Structure Evidence Engine
- Last reviewed: 2026-10-18
- Higher-priority instructions: system, developer, and repository-host instructions take precedence.
- Reset policy: preserve this project's rules only for this project; review explicitly when its identity changes.

## Active rules

### PRJ-001 — Evidence output, no trade decisions

- Status: active
- Added: 2026-10-18T17:15:00+05:30
- Source: user project brief, 2026-10-18
- Applies to: engine contracts and outputs
- Rule: this layer returns raw, explainable observations and metrics about supplied structures and market data. It must not make trade decisions or present its output as a recommendation. Downstream systems or a human may combine the evidence with other context.
- Rationale: keep measurement separate from decision authority.
- Verification: review output schemas and examples for recommendations or hidden decision labels.
- Related: `docs/engineering/architecture.md`, `docs/engineering/roadmap.md`

### PRJ-002 — Incremental, modular development

- Status: active
- Added: 2026-10-18T17:15:00+05:30
- Source: user project brief, 2026-10-18
- Applies to: project implementation and documentation
- Rule: establish a small stable end-to-end flow first; document explicit assumptions and defer non-core edge hardening until that flow is understood. Keep separable responsibilities modular without creating abstractions that have no current use.
- Rationale: deliver the core measurement path before expanding operational scope.
- Verification: review gate scope and module boundaries against actual change needs.
- Related: `docs/engineering/roadmap.md`

### PRJ-003 — Preserve and distinguish prototype evidence

- Status: active
- Added: 2026-10-18T17:15:00+05:30
- Source: user project brief, 2026-10-18
- Applies to: legacy snapshots and new implementation
- Rule: retain old POC materials for reference, but treat them as non-authoritative until their behavior and assumptions are reviewed and explicitly adopted.
- Rationale: restart the project cleanly without losing prior work.
- Verification: legacy references are labeled and excluded from the new package's runtime imports.
- Related: `reference/legacy/`, `docs/engineering/architecture.md`

### PRJ-004 — Document every derived value

- Status: active
- Added: 2026-10-18T17:50:00+05:30
- Source: user project brief and clarification, 2026-10-18
- Applies to: every computed output field and metric
- Rule: each derived value must have an authoritative methodology record covering its formula or algorithm, input fields and units, timeframe and lookback/window, alignment/as-of behavior, parameters, missing-data behavior, output units, provenance/version, a worked example or fixture, and interpretation limits. Downstream output must identify the applicable method version or reference. Undocumented derived values must not be emitted.
- Rationale: downstream users need to inspect and reason from how each observation was produced.
- Verification: every output field maps to a metric-methodology entry and a reproducible calculation check.
- Related: `docs/metrics/README.md`, `docs/engineering/roadmap.md`
