# Market Structure Evidence Engine

> **Status:** planning foundation. No new-engine market-analysis behavior is
> implemented or verified yet.

The engine will measure how a supplied market structure relates to declared
OHLCV data and return traceable observations for downstream decision-making.
It does not issue trade decisions or recommendations. See
[`docs/README.md`](docs/README.md) for authoritative project records and
[`reference/legacy/`](reference/legacy/) for non-authoritative prototype
material.

## Boundary

- **Input:** a declared instrument, OHLCV series, analysis timeframe(s), and one or more explicitly defined structures.
- **Output:** versioned, machine-readable observations with units, time windows, and calculation provenance.
- **Out of scope for this layer:** structure scanning, macro/news context, portfolio management, trade recommendations, and automated execution.

See [`docs/README.md`](docs/README.md) for authoritative project records and [`docs/roadmap.md`](docs/roadmap.md) for the active planning gate.

## Legacy references

- [`reference/legacy/workspace-poc/`](reference/legacy/workspace-poc/) contains files from the original workspace POC.
- [`reference/legacy/structure-eval-python-poc/`](reference/legacy/structure-eval-python-poc/) contains a snapshot of the more developed Python prototype from `D:\structureEval`.

These are historical references, not the new implementation or normative specifications.
