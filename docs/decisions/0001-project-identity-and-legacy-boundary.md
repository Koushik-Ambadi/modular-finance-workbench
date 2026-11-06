# ADR 0001: Separate project identity from POC implementations

- Status: superseded by ADR-0007 for umbrella identity; retained for original market-structure package boundary
- Date: 2026-10-18
- Decision owner: project

## Context

The workspace contains two prior implementations with different layouts and partly conflicting metric semantics. The project is restarting with a broader evidence-only scope and needs a clean development baseline while retaining reference material.

## Decision

At the time, name the new market-structure product **Market Structure Evidence Engine** (`market-structure-evidence-engine`). Keep the new root as the active project, preserve both prototypes under `reference/legacy/`, and do not import legacy implementation code into the new runtime package without reviewing its contract and behavior. The market-structure package identity remains valid; the repository is now an umbrella for multiple finance products under ADR-0007.

## Alternatives considered

- Continue development directly in either POC: rejected because existing implementation boundaries and metric semantics do not yet match the agreed project boundary.
- Delete old prototypes: rejected because the user asked to retain useful material for later reference.

## Consequences

- Existing prototype files remain available and visibly non-authoritative.
- The active package can be designed against the new measurement contract.
- Historical implementation behavior must be traced to the snapshot when consulted.

## Reconsider when

A reviewed legacy component has a stable contract and adoption is lower risk than a fresh implementation.
