# Project evidence

Compact factual index; authoritative details belong in linked records and Git
history. Unknown choices remain unknown until evidenced.

## Technical inventory

| Technology / version | Purpose and location | Owner | State |
|---|---|---|---|
| Python >=3.12 (declared) | Intended implementation runtime; no engine package exists yet | [Architecture](architecture.md), `pyproject.toml` | Declared, not runtime-verified |
| Pytest configuration | `testpaths = ["tests"]`; no test suite exists yet | [Testing](testing.md), `pyproject.toml` | Configured, not exercised |
| Git submodule | Shared development guidance at `skills/` | [ADR-0002](decisions/0002-skills-repository-link.md) | Pinned locally to `9011fb1` |

## Work and responsibility evidence

| Work type | Responsibility | Contribution activity | Evidence | Result / boundary |
|---|---|---|---|---|
| Project framing | Define evidence-only analysis boundary and preserve POC history | Framed, documented | [ADR-0001](decisions/0001-project-identity-and-legacy-boundary.md), [ADR-0003](decisions/0003-analysis-inputs-and-evidence-boundary.md) | Planning foundation; no runtime capability claimed |
| Project governance | Integrate reusable lifecycle guidance | Configured, documented | [AGENTS.md](../AGENTS.md), [ADR-0002](decisions/0002-skills-repository-link.md) | Guidance checkout only |
