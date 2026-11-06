# ADR 0007: Modular Finance Analytics Workbench identity

- Status: accepted direction
- Date: 2026-11-07
- Decision owner: project
- Source: project-owner direction in the 2026-11-07 planning conversation.

## Context

The repository began as a market-structure evidence engine and now also
contains a daily-use portfolio analytics product. The owner wants a broader
home for finance capabilities, including structure evaluation, portfolio risk,
and future modules. A monolithic package would blur different data, persistence,
and metric contracts.

## Decision

Use **Modular Finance Analytics Workbench** as the repository/workbench identity.
Keep independently packaged products and their documentation/runtime
boundaries: market-structure evidence under src/market_structure_evidence_engine/
and portfolio analytics under portfolio-analytics/. The root owns navigation,
governance, and sequencing, not product-specific metric logic.

The market-structure product is intended to accept user-declared geometries
(horizontal support/resistance zones, trendlines, parallel channels, regression
channels, and later additional explicitly defined shapes), retrieve/reuse OHLCV
from a free API or local file, and return concise, machine-readable
observations through a small MCP tool surface. It does not make trade
decisions. Implement each geometry and metric only after its input semantics,
method, failure behavior, and verification protocol are documented.

Historical breakout evaluation is an evidence study. It may estimate whether
pre-event measurements are associated with a separately operationalized
future price-path outcome. It cannot establish an objective universal “real
breakout” or prove any single metric trustworthy. Study results must be
time-ordered/out-of-sample, compared with suitable baselines, and report
limitations and uncertainty.

## Alternatives and trade-offs

- Keep a structure-only repository and portfolio product separate: simpler
  product identity, but does not match the owner's wider finance-workbench
  direction.
- Merge all products into one runtime package: simpler top-level product name,
  but mixes unrelated state and contracts, and increases change blast radius;
  rejected while independent ownership is beneficial.
- Build a generic finance framework before multiple stable consumers exist:
  rejected as speculative abstraction. Shared runtime components require
  concrete consumers and an explicit common contract.

## Consequences

- ADR-0001 remains the historical identity decision for the market-structure
  package but is superseded for the repository-level identity.
- The old product-specific Python distribution name and import path remain
  valid for now; changing them would be a public package migration, not a
  cosmetic repo rename.
- Root docs/project-tree.md, roadmap, and project index must describe current
  independent products and planned MCP/structure work accurately.
- The established shared-skills contribution branch retains its historical
  slug for continuity. Revisit that branch naming only if the shared skills
  repository supports a non-disruptive migration.

## Reconsider when

Two products demonstrate a stable shared runtime contract, or the chosen
umbrella name creates material navigation/distribution confusion.
