# Market Structure Evidence Engine

> **Status:** first local calculation path under development. This is not a
> production market-analysis service and does not make trading decisions.

The engine will measure how a supplied market structure relates to declared
OHLCV data and return traceable observations for downstream decision-making.
It does not issue trade decisions or recommendations. See
[`docs/README.md`](docs/README.md) for authoritative project records and
[`reference/legacy/`](reference/legacy/) for non-authoritative prototype
material. The recovered design discussion is archived under
[`reference/discussions/`](reference/discussions/).

## Boundary

- **Input:** a declared instrument, OHLCV series, analysis timeframe(s), and one or more explicitly defined structures.
- **Output:** versioned, machine-readable observations with units, time windows, and calculation provenance.
- **Out of scope for this layer:** structure scanning, macro/news context, portfolio management, trade recommendations, and automated execution.

See [`docs/README.md`](docs/README.md) for authoritative project records and [`docs/roadmap.md`](docs/roadmap.md) for the active planning gate.

## Development

The first calculation package uses only Python's standard library at runtime.
Install the local package in editable mode with `python -m pip install -e .`.
The public Python entry point is `market_structure_evidence_engine.analyze`;
the current input and output objects are documented in
[`src/market_structure_evidence_engine/README.md`](src/market_structure_evidence_engine/README.md).

## Legacy references

- [`reference/legacy/workspace-poc/`](reference/legacy/workspace-poc/) contains files from the original workspace POC.
- [`reference/legacy/structure-eval-python-poc/`](reference/legacy/structure-eval-python-poc/) contains a snapshot of the more developed Python prototype from `D:\structureEval`.

These are historical references, not the new implementation or normative specifications.

## Separate portfolio analytics product

[`portfolio-analytics/`](portfolio-analytics/) is an independently packaged
portfolio facts dashboard requested on 2026-11-05. It shares this Git repository
and the reusable skills checkout, but it does not import this engine, reuse its
domain contracts, or broaden this engine's structure-analysis boundary. Its
authoritative documentation starts at
[`portfolio-analytics/docs/README.md`](portfolio-analytics/docs/README.md).
