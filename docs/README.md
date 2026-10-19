# Project documentation

Legacy snapshots are historical evidence, not authoritative design. This index
links each current project fact to its owner.

| Area | Authoritative document | Responsibility | Update trigger |
|---|---|---|---|
| Project entry | [`../README.md`](../README.md) | Purpose, boundary, and current status | Scope changes |
| Architecture | [`architecture.md`](architecture.md) | Intended components and data flow | Boundary or dependency changes |
| Decisions | [`decisions.md`](decisions.md) and [`decisions/`](decisions/) | Binding choices and rationale | A decision is accepted or superseded |
| Roadmap | [`roadmap.md`](roadmap.md) | Gates and sequencing | Gate or priority changes |
| Testing | [`testing.md`](testing.md) | Verification strategy and recorded checks | Quality policy or verification changes |
| Known issues | [`known-issues.md`](known-issues.md) | Open/resolved issue index | An issue is found or changes state |
| Evidence | [`evidence.md`](evidence.md) | Technical and responsibility evidence index | Material evidence changes |
| Project rules | [`project-rules.md`](project-rules.md) | Durable local instructions | Explicit project rule changes |
| Metrics | [`metrics/README.md`](metrics/README.md) | Formula and interpretation authority for emitted values | A metric is proposed or changed |
| Daily history | [`history/daily/`](history/daily/) | Timestamped work and stop/resume evidence | Material work event |
| Milestones | [`history/milestones.md`](history/milestones.md) | Verified outcome chronology | A gate completes |
| Legacy evidence | [`../reference/legacy/`](../reference/legacy/) | Read-only prototype material | A snapshot is added or corrected |
| Shared skills | [`../skills/`](../skills/) | Reusable workflow dependency pinned as a submodule | Guidance revision changes |

## Module coverage

| Responsibility | Local record | Code entry points | Upstream | Downstream | State | Last verified |
|---|---|---|---|---|---|---|
| Analysis request and OHLCV contract | Not yet implemented; Gate G1 | None | User request and supplied bars | Evaluation | Planned | 2026-10-19 |
| Structure geometry and evidence evaluation | Not yet implemented; Gate G1 | None | Analysis contract | Evidence result | Planned | 2026-10-19 |
| Evidence result contract | Not yet implemented; Gate G1 | None | Evaluation | Downstream decision context | Planned | 2026-10-19 |
| Market-data adapters | Deferred; local OHLCV first | None | Provider or user file | Analysis contract | Deferred | 2026-10-19 |
