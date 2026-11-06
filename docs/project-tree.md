# Project Tree

- Workbench identity: Modular Finance Analytics Workbench (ADR-0007).
- Skills revision consulted: 3d20ce48017b3f254c5658c3bdde335f7115876b, local
  origin/main reference. Fetch failed for missing Git credentials. See
  docs/README.md for conformance status and branch compatibility mapping.
- Planned market-structure MCP adapter: thin protocol boundary, owned by
  docs/mcp-server.md; no runtime implementation exists yet.
- Planned breakout evidence study: docs/studies/SR-BREAKOUT-001/plan.md; no
  study runner or empirical results exist yet.

- Status: living
- Last verified: 2026-11-07
- Responsibility: material repository paths, entry points, and direct
  dependency direction.

| Path / key file | Responsibility | Entry point / public interface | Direct upstream -> downstream | Owning record |
|---|---|---|---|---|
| Planned MCP adapter | Thin market-structure protocol boundary; no runtime implementation yet | evaluate_market_structure (planned) | MCP host -> core -> evidence | docs/mcp-server.md |
| docs/studies/SR-BREAKOUT-001/ | Evaluation protocol; no runner or empirical results | Study runner (planned) | frozen OHLCV outcomes -> report | docs/studies/SR-BREAKOUT-001/plan.md |
| `src/market_structure_evidence_engine/` | Market-structure evidence package | `market_structure_evidence_engine.analyze` | declared structure/OHLCV -> observations | [`src/market_structure_evidence_engine/README.md`](../src/market_structure_evidence_engine/README.md) |
| `src/market_structure_evidence_engine/mcp_server.py` | Optional stdio MCP adapter | `market-structure-mcp` | MCP caller OHLCV -> typed core -> compact summary | [`docs/mcp-server.md`](mcp-server.md) |
| `src/market_structure_evidence_engine/summary.py` | Compact observation aggregates | `summarize` | analysis result + request -> compact evidence object | [`docs/metrics/compact-summary.md`](metrics/compact-summary.md) |
| `docs/metrics/` | Structure metric methodology | metric IDs linked from results | formulas -> engine outputs | [`metrics/README.md`](metrics/README.md) |
| `reference/legacy/` | Non-authoritative structure prototypes | none | historical snapshots -> design evidence | [`../reference/legacy/README.md`](../reference/legacy/README.md) |
| `portfolio-analytics/` | Separate portfolio analytics product | `quant_portfolio_analytics.api:app` | portfolio lots + Yahoo -> API/dashboard | [`../portfolio-analytics/docs/README.md`](../portfolio-analytics/docs/README.md) |
| `skills/` | Shared project workflow dependency | `skills/README.md` | approved shared guidance -> project conventions | [`../skills/README.md`](../skills/README.md) |
| `pyproject.toml` | Structure engine package configuration | editable install/build | package metadata -> build backend | [`architecture.md`](architecture.md) |

The two runtime products have no import or persistence dependency. Their only
shared paths are repository-level Git history, root instructions, and `skills/`.
