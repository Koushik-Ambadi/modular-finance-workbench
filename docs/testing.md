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

The complete calculation package still lacks the hand-checkable behavioral
suite required to close its G1 gate. The 2026-11-09 runtime increment added and
passed six host/port/transport configuration checks, Ruff checks for affected
Python files, PowerShell parser checks for both Windows scripts, and a live
Streamable HTTP MCP handshake on `127.0.0.1:8765` that listed
`evaluate_market_structure`. These operational checks do not verify the metric
calculations.
