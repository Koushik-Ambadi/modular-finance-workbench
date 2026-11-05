# Project Tree

- Status: living
- Last verified: 2026-11-05
- Responsibility: material repository paths, entry points, and direct
  dependency direction.

| Path / key file | Responsibility | Entry point / public interface | Direct upstream -> downstream | Owning record |
|---|---|---|---|---|
| `src/market_structure_evidence_engine/` | Market-structure evidence package | `market_structure_evidence_engine.analyze` | declared structure/OHLCV -> observations | [`src/market_structure_evidence_engine/README.md`](../src/market_structure_evidence_engine/README.md) |
| `docs/metrics/` | Structure metric methodology | metric IDs linked from results | formulas -> engine outputs | [`metrics/README.md`](metrics/README.md) |
| `reference/legacy/` | Non-authoritative structure prototypes | none | historical snapshots -> design evidence | [`../reference/legacy/README.md`](../reference/legacy/README.md) |
| `portfolio-analytics/` | Separate portfolio analytics product | `quant_portfolio_analytics.api:app` | portfolio lots + Yahoo -> API/dashboard | [`../portfolio-analytics/docs/README.md`](../portfolio-analytics/docs/README.md) |
| `skills/` | Shared project workflow dependency | `skills/README.md` | approved shared guidance -> project conventions | [`../skills/README.md`](../skills/README.md) |
| `pyproject.toml` | Structure engine package configuration | editable install/build | package metadata -> build backend | [`architecture.md`](architecture.md) |

The two runtime products have no import or persistence dependency. Their only
shared paths are repository-level Git history, root instructions, and `skills/`.
