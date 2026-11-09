# Project documentation

Legacy snapshots are historical evidence, not authoritative design. This index
links each current project fact to its owner.

Shared-skill conformance was reviewed on 2026-10-23 against proposal commit
`b3a619d2ae6347d64433b60bd80e7037df308555` on
`project/skills-repository`. This project already follows the canonical indexed
hybrid: `docs/decisions.md` is the entry point and substantial ADRs live under
`docs/decisions/`. Recheck the mapping when the pinned skills revision or
decision ownership changes.

Skills baseline consulted for the 2026-11-09 runtime increment:
3d20ce48017b3f254c5658c3bdde335f7115876b, fetched as the current
`origin/main` and checked out on the established project contribution branch,
which also matches its upstream. The clone's local `main` ref remains stale but
is not used as the baseline. Scoped conformance: runtime entry points remain
thin leaves; the independent product boundary, canonical documentation index,
project-tree owner, verification records, and continuous history remain intact.
The established skills branch keeps its old market-structure slug as a
compatibility mapping, owned by the repository maintainer and revisited if a
non-disruptive shared-branch rename is supported. Recheck after a skills or
product-boundary change.

| Area | Authoritative document | Responsibility | Update trigger |
|---|---|---|---|
| Structure evidence catalog | [metrics/structure-evidence-catalog.md](metrics/structure-evidence-catalog.md) | Requested metrics, status, trust limits and legacy audit | Metric method/status changes |
| Compact summary methods | [metrics/compact-summary.md](metrics/compact-summary.md) | Definitions of the current emitted summary fields | Summary output changes |
| MCP tool contract | [mcp-server.md](mcp-server.md) | Tool boundary and compact request/result shape | Tool interface changes |
| Breakout evidence study | [studies/SR-BREAKOUT-001/plan.md](studies/SR-BREAKOUT-001/plan.md) | Event-label candidates and out-of-sample evaluation protocol | Study is frozen, run, or interpreted |
| Project entry | [`../README.md`](../README.md) | Purpose, boundary, and current status | Scope changes |
| Architecture | [`architecture.md`](architecture.md) | Intended components and data flow | Boundary or dependency changes |
| Project tree | [`project-tree.md`](project-tree.md) | Material repository paths, entry points, and dependency direction | Material path, entry point, or ownership changes |
| Market-data ingestion and reuse | [`data-ingestion.md`](data-ingestion.md) | Provider/local-file inputs, canonical bars, cache reuse and freshness contract | Source, normalization, or persistence behavior changes |
| Decisions | [`decisions.md`](decisions.md) and [`decisions/`](decisions/) | Binding choices and rationale | A decision is accepted or superseded |
| Roadmap | [`roadmap.md`](roadmap.md) | Gates and sequencing | Gate or priority changes |
| Testing | [`testing.md`](testing.md) | Verification strategy and recorded checks | Quality policy or verification changes |
| Known issues | [`known-issues.md`](known-issues.md) | Open/resolved issue index | An issue is found or changes state |
| Evidence | [`evidence.md`](evidence.md) | Technical and responsibility evidence index | Material evidence changes |
| Project rules | [`project-rules.md`](project-rules.md) | Durable local instructions | Explicit project rule changes |
| Metrics | [`metrics/README.md`](metrics/README.md) | Formula and interpretation authority for emitted values | A metric is proposed or changed |
| Saved discussions | [`../reference/discussions/`](../reference/discussions/) | Immutable source conversations; current facts are extracted into decisions and methodology | A project discussion is imported or corrected |
| Daily history | [`history/daily/`](history/daily/) | Timestamped work and stop/resume evidence | Material work event |
| Milestones | [`history/milestones.md`](history/milestones.md) | Verified outcome chronology | A gate completes |
| Legacy evidence | [`../reference/legacy/`](../reference/legacy/) | Read-only prototype material | A snapshot is added or corrected |
| Shared skills | [`../skills/`](../skills/) | Reusable workflow dependency pinned as a submodule | Guidance revision changes |
| Separate portfolio product | [`../portfolio-analytics/docs/README.md`](../portfolio-analytics/docs/README.md) | Independent portfolio-analytics runtime and its product records | Portfolio product contract changes |

## Module coverage

| Responsibility | Local record | Code entry points | Upstream | Downstream | State | Last verified |
|---|---|---|---|---|---|---|
| Structure evidence metrics | [metrics/structure-evidence-catalog.md](metrics/structure-evidence-catalog.md) | Existing horizontal ATR/touch/candle functions; wider catalog planned | OHLCV + supplied geometry | Evidence result and study events | Partial; unverified | 2026-11-07 |
| MCP adapter | [mcp-server.md](mcp-server.md) | `market_structure_evidence_engine.mcp_server` | MCP host -> analysis core | Compact evidence result | Implemented; stdio and local Streamable HTTP verified | 2026-11-09 |
| Analysis request and OHLCV contract | [`src/market_structure_evidence_engine/README.md`](../src/market_structure_evidence_engine/README.md) | `models.AnalysisRequest`, `models.OHLCVBar` | User-supplied bars and structure | Evaluation | Implemented; unverified | 2026-10-21 |
| Structure geometry and evidence evaluation | [`src/market_structure_evidence_engine/README.md`](../src/market_structure_evidence_engine/README.md) | `evaluation.analyze`, `calculations.atr.wilder_atr` | Analysis request | Evidence result | Implemented; unverified | 2026-10-21 |
| Candle morphology and result serialization | [`src/market_structure_evidence_engine/README.md`](../src/market_structure_evidence_engine/README.md) | `calculations.candles.candle_morphology`, `AnalysisResult.to_dict` | OHLC bars and evidence result | Downstream consumer | Implemented; unverified | 2026-10-21 |
| Market-data adapters and reusable OHLCV | [`data-ingestion.md`](data-ingestion.md) | None | Free API or user file | Canonical candle series and analysis request | Planned; not implemented | 2026-10-21 |
| Portfolio analytics product boundary | [`../portfolio-analytics/docs/README.md`](../portfolio-analytics/docs/README.md) | `portfolio-analytics/src/quant_portfolio_analytics/` | Portfolio users and Yahoo adapter | Separate portfolio API/dashboard | Separate product; G2 complete | 2026-11-06 |
