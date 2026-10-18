# Market Structure Evidence Engine

A personal analysis engine that measures how OHLCV price data behaves around user-supplied market structures. It returns traceable observations and metrics for a downstream decision process; it does not make trade decisions.

## Current status

Project foundation and scope are being established. The previous prototypes are retained under [`reference/legacy/`](reference/legacy/). No production analysis API has been selected or implemented yet.

## Boundary

- **Input:** a declared instrument, OHLCV series, analysis timeframe(s), and one or more explicitly defined structures.
- **Output:** versioned, machine-readable observations with units, time windows, and calculation provenance.
- **Out of scope for this layer:** structure scanning, macro/news context, portfolio management, trade recommendations, and automated execution.

See [`docs/README.md`](docs/README.md) for authoritative project records and [`docs/engineering/roadmap.md`](docs/engineering/roadmap.md) for the active planning gate.

## Legacy references

- [`reference/legacy/workspace-poc/`](reference/legacy/workspace-poc/) contains files from the original workspace POC.
- [`reference/legacy/structure-eval-python-poc/`](reference/legacy/structure-eval-python-poc/) contains a snapshot of the more developed Python prototype from `D:\structureEval`.

These are historical references, not the new implementation or normative specifications.
