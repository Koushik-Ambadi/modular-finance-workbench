# Portfolio Analytics documentation

This index is the navigation and ownership map for the portfolio analytics
product. It is a separate runtime and domain from the market-structure engine
that shares this repository.

- Product status: production candidate, local single-user deployment
- Active gate: G2 complete; next finance-kit increment selected from observed daily use
- Shared guidance baseline: refreshed `skills` `origin/main` revision `3d20ce4`
- Skills checkout used: `3d20ce4` on
  `project/market-structure-evidence-engine`

| Area | Authoritative document | Responsibility | Update trigger |
|---|---|---|---|
| Product entry | [`../README.md`](../README.md) | Supported use, setup, and operating boundary | User-facing behavior changes |
| Architecture | [`architecture.md`](architecture.md) | Cross-module structure, flows, and production posture | Boundary or dependency changes |
| Project tree | [`project-tree.md`](project-tree.md) | Material paths, entry points, and dependency direction | Material path or ownership changes |
| Decisions | [`decisions.md`](decisions.md) | Binding choices and reconsideration triggers | A consequential choice changes |
| Roadmap | [`roadmap.md`](roadmap.md) | Active and future gates | Scope, priority, or gate status changes |
| Testing | [`testing.md`](testing.md) | Verification policy and commands | Quality contract changes |
| Evidence | [`evidence.md`](evidence.md) | Gate claims mapped to reproducible evidence | A gate claim or check changes |
| Known issues | [`known-issues.md`](known-issues.md) | Open and resolved defects/constraints | Issue state changes |
| Metrics | [`metrics.md`](metrics.md) | Formula, assumptions, uses, and interpretation limits | A metric is added or changed |
| Legacy inventory | [`legacy-quant-inventory.md`](legacy-quant-inventory.md) | Audited mapping from the earlier project | Legacy adoption status changes |
| Daily history | [`history/daily/2026-11-05.md`](history/daily/2026-11-05.md) | Contemporary session evidence and resume state | Material work event |
| Current umbrella daily history | [`../../docs/history/daily/2026-11-09.md`](../../docs/history/daily/2026-11-09.md) | Cross-product runtime setup and verification | Material work event |
| Milestones | [`history/milestones.md`](history/milestones.md) | Stable gate completion record | A gate closes or reopens |

## Module coverage

| Responsibility | Local record | Code entry point | Upstream -> downstream | State |
|---|---|---|---|---|
| Analytics facts, reusable intermediates, and derived metrics | [`modules/analytics-engine.md`](modules/analytics-engine.md) | `quant_portfolio_analytics.analytics.engine` | normalized prices + ledger -> metric snapshot | G2 verified |
| Portfolio and market-data persistence | [`modules/data-platform.md`](modules/data-platform.md) | `quant_portfolio_analytics.storage`, `market_data` | API requests + Yahoo -> SQLite | G2 verified |
| HTTP API and dashboard | [`modules/application.md`](modules/application.md) | `quant_portfolio_analytics.api:app` | service layer -> browser/API client | G2 verified |

