# Project documentation

This index points to the current owners of project facts. Legacy snapshots are evidence for reconstruction only; they are not authoritative for the new design.

| Area | Authoritative document | Responsibility | Update trigger |
|---|---|---|---|
| Project boundary and entry | [`../README.md`](../README.md) | Purpose, scope, current status | Project boundary changes |
| Architecture | [`engineering/architecture.md`](engineering/architecture.md) | Current components and data flow | A component boundary or dependency changes |
| Roadmap and gates | [`engineering/roadmap.md`](engineering/roadmap.md) | Active and future work | Gate state or sequencing changes |
| Project rules | [`project-rules.md`](project-rules.md) | Durable instructions for this project | Explicit project instruction changes |
| Decisions | [`decisions/`](decisions/) | Binding choices and rationale | A consequential choice is accepted or superseded |
| Metric methodology | [`metrics/README.md`](metrics/README.md) | Formula, units, inputs, windows, assumptions, provenance, and interpretation boundaries for every emitted value | A metric is proposed, changed, or retired |
| Daily history | [`history/daily/`](history/daily/) | Append-only session evidence | Material work event or handoff |
| Legacy evidence | [`../reference/legacy/`](../reference/legacy/) | Read-only historical prototype material | A source snapshot is added or corrected |
| Skills workflow | [`../skills/`](../skills/) | Reusable workflow dependency, maintained in the sibling `skills` repository and pinned here as a Git submodule | Skills reference changes |

## Module coverage

| Responsibility | Local record | Code entry points | Upstream | Downstream | State | Last verified |
|---|---|---|---|---|---|---|
| Input/data contract | Not created; first implementation gate | None | User-supplied structures and OHLCV | Evaluation | Planned | Not applicable |
| Structure geometry and evaluation | Not created; first implementation gate | None | Input/data contract | Observation output | Planned | Not applicable |
| Output contract | Not created; first implementation gate | None | Evaluation | Downstream decision context | Planned | Not applicable |
| Data source adapter | Not created; defer until source choice | None | Free OHLCV provider or local data | Input/data contract | Planned | Not applicable |

Records will be created when implementation establishes real module facts.
