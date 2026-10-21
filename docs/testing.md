# Testing and verification

Status: living. The initial calculation package is authored. No behavioral
test suite has been added and no checks have been run for this implementation;
therefore no passing behavior is claimed.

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

No code checks have been run for the new engine at this checkpoint. The
calculation package and its method documentation require verification before
the G1 gate can be considered complete.
