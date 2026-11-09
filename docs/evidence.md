# Project evidence

Compact factual index; authoritative details belong in linked records and Git
history. Unknown choices remain unknown until evidenced.

## Technical inventory

| Technology / version | Purpose and location | Owner | State |
|---|---|---|---|
| Python >=3.12 | Initial implementation under `src/market_structure_evidence_engine/`; optional MCP runtime | [Module record](../src/market_structure_evidence_engine/README.md), [Architecture](architecture.md), `pyproject.toml` | Python 3.13.7 setup/import and transport verified; calculation suite remains incomplete |
| Pytest configuration | `testpaths = ["tests"]`; runtime configuration tests | [Testing](testing.md), `pyproject.toml` | Six tests passed on 2026-11-09 |
| Setuptools packaging | Builds the `src/` package declared in `pyproject.toml` | [Module record](../src/market_structure_evidence_engine/README.md), `pyproject.toml` | Editable install exercised on 2026-11-09 |
| MCP Python SDK 1.30.0 | Optional stdio and Streamable HTTP adapter | [MCP contract](mcp-server.md), `mcp_server.py` | Local HTTP handshake and tool listing passed |
| Planned market-data boundary | Free API/local file, canonical OHLCV reuse and timeframe provenance | [Data ingestion](data-ingestion.md), [ADR-0006](decisions/0006-market-data-sources-and-reuse.md) | Direction recorded; no adapter or persistence implemented |
| Git submodule | Shared development guidance at `skills/` | [ADR-0002](decisions/0002-skills-repository-link.md) | Project branch and refreshed `origin/main` match at `3d20ce4`; local `main` ref remains stale and unused |

## Work and responsibility evidence

| Work type | Responsibility | Contribution activity | Evidence | Result / boundary |
|---|---|---|---|---|
| Project framing | Define evidence-only analysis boundary and preserve POC and discussion history | Framed, documented | [ADR-0001](decisions/0001-project-identity-and-legacy-boundary.md), [ADR-0003](decisions/0003-analysis-inputs-and-evidence-boundary.md), [ADR-0005](decisions/0005-structure-interaction-evidence-scope.md) | Initial code authored; no runtime capability claimed |
| Python calculation module | Implement ATR zones, touch episodes, candle anatomy, and evidence serialization | Implemented, documented | [Module record](../src/market_structure_evidence_engine/README.md), [metrics](metrics/README.md) | Imports/runtime verified; calculation behavior not yet fully verified |
| Local application operations | Configure and supervise two independent product processes without elevation | Implemented, documented, smoke-tested | [Root setup](../README.md), [daily evidence](history/daily/2026-11-09.md) | Structure MCP on 8765 and Portfolio health on 8766 verified |
| Project governance | Integrate reusable lifecycle guidance | Configured, documented | [AGENTS.md](../AGENTS.md), [ADR-0002](decisions/0002-skills-repository-link.md) | Guidance checkout only |
