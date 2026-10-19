# Testing and verification

Status: living. The project has no active analysis implementation yet, so no
behavioral test suite or passing checks are claimed.

## Strategy

- Derivation methods will need deterministic examples with hand-checkable
  expected values; fixtures must identify timeframe, units, and method version.
- Verify domain calculations independently from file/provider I/O.
- Verify the serialized evidence contract separately from calculation logic.
- Include boundary behavior (warm-up, insufficient bars, exact zone edges,
  missing benchmark alignment) when those behaviors are defined.
- Keep verification proportional to the active roadmap gate; do not describe
  unrun checks as passing.

## Current checks

No code checks have been run for the new engine. The current work is project
contract and documentation preparation only.
