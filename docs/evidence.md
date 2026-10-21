# Project evidence

Compact factual index; authoritative details belong in linked records and Git
history. Unknown choices remain unknown until evidenced.

## Technical inventory

| Technology / version | Purpose and location | Owner | State |
|---|---|---|---|
| Python >=3.12 | Initial implementation under `src/market_structure_evidence_engine/`; standard-library runtime code | [Module record](../src/market_structure_evidence_engine/README.md), [Architecture](architecture.md), `pyproject.toml` | Authored, not runtime-verified |
| Pytest configuration | `testpaths = ["tests"]`; no test suite exists yet | [Testing](testing.md), `pyproject.toml` | Configured, not exercised |
| Setuptools packaging | Builds the `src/` package declared in `pyproject.toml` | [Module record](../src/market_structure_evidence_engine/README.md), `pyproject.toml` | Configured, not exercised |
| Planned market-data boundary | Free API/local file, canonical OHLCV reuse and timeframe provenance | [Data ingestion](data-ingestion.md), [ADR-0006](decisions/0006-market-data-sources-and-reuse.md) | Direction recorded; no adapter or persistence implemented |
| Git submodule | Shared development guidance at `skills/` | [ADR-0002](decisions/0002-skills-repository-link.md) | Project branch advanced to `53d8657`; shared `main` remains `9011fb1` |

## Work and responsibility evidence

| Work type | Responsibility | Contribution activity | Evidence | Result / boundary |
|---|---|---|---|---|
| Project framing | Define evidence-only analysis boundary and preserve POC and discussion history | Framed, documented | [ADR-0001](decisions/0001-project-identity-and-legacy-boundary.md), [ADR-0003](decisions/0003-analysis-inputs-and-evidence-boundary.md), [ADR-0005](decisions/0005-structure-interaction-evidence-scope.md) | Initial code authored; no runtime capability claimed |
| Python calculation module | Implement ATR zones, touch episodes, candle anatomy, and evidence serialization | Implemented, documented | [Module record](../src/market_structure_evidence_engine/README.md), [metrics](metrics/README.md) | Implementation not yet runtime-verified |
| Project governance | Integrate reusable lifecycle guidance | Configured, documented | [AGENTS.md](../AGENTS.md), [ADR-0002](decisions/0002-skills-repository-link.md) | Guidance checkout only |
