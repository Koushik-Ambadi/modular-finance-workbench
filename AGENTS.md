# Repository Guidance & Core Governance

## Core Rule: Application Pure Mathematical Facts Only vs. LLM Synthesis Boundary

All application-layer metrics, calculations, evidence, summaries, REST API payloads, MCP tool schemas/outputs, and UI explainers across this repository MUST be strictly mathematical, empirical, verified facts.
- **Application Prohibited Outputs**: The engine, MCP tools, APIs, and UI must NEVER emit, signal, or imply categorical trade decisions, price targets, or subjective value judgments (e.g., `good`, `bad`, `positive`/`negative` as qualitative evaluations, `buy`, `sell`, `hold`, `healthy`, `constructive`, `strong`, `weak`, `favorable`, `mediocre`, `stellar`).
- **Empirical Measurement Standard**: Application outputs must state only verified, proved mathematical and statistical facts, empirical counts, ratios, boundaries, distributions, and formulas (e.g., `close > level`, `consecutive_closes = 3`, `drawdown = -12.4%`, `sortino_ratio = 1.45`, `variance_ratio`, `percentile_rank = 0.82`, `directional_return = +2.3%`).
- **Separation of Evidence and Decision Synthesis**: Measurement in the software is strictly decoupled from decision authority. The engine and tools calculate and present reproducible quantitative evidence; an **LLM reasoning layer** (or human user) synthesizing that evidence alongside macro, micro, company-specific, and global context IS permitted to provide `buy`/`sell`/`hold` recommendations, target/risk trade-offs, and fallback-vs-breakout probabilities, provided every claim cites supporting factual evidence.

## Skills Checkout & Repository Workflow

Before project work, refresh the `skills/` checkout safely and resume this
project's persistent `project/market-structure-evidence-engine` branch there.
Use `skills/README.md` to select relevant guidance and load only the selected
`SKILL.md` plus task-triggered references. Use
`skills/project-lifecycle-governance/` for canonical project records,
incremental commits, and evidence standards. After material work, check for
generalizable lessons on the same skills branch; keep project-only rules in
this repository. Project-specific durable rules live in `docs/project-rules.md`.

When shared skills materially govern work, record the skills revision and run a
scoped conformance check on affected project conventions. Repair safe drift or
record an explicit compatibility mapping, migration owner, and revisit trigger.
Contribute reusable discrepancies through the persistent skills branch rather
than creating a competing project convention.
