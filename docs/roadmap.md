# Roadmap

Status: living
Created: 2026-10-18
Last reviewed: 2026-11-07
Update trigger: priority, scope, or gate state changes.
Source of truth for: planned sequencing and acceptance gates.

## Gate G0 — Agree on the measurement contract

- Status: complete
- Goal: agree on the minimal structure inputs, observation semantics, and output boundary before implementation.
- In scope: horizontal S/R anchors, configurable ATR zone baseline, observation-only output, touch/near-approach separation, candle evidence direction, explicit timeframe boundaries, and versioned metric provenance.
- Out of scope: implementation, scanner, dashboard, portfolio tracking, decision engine, trade recommendations.
- Deliverables: project boundary, accepted measurement direction, preserved source conversation, and detailed method-owner records for the baseline zone and raw candle anatomy.
- Acceptance evidence: ADR-0004 and ADR-0005 capture user-approved direction; metric owners state exact current methods and remaining open formulas; no recommendation or aggregate strength score is implied.
- Next gate enabled: G1, reusable market data to compact structure-evidence MCP tool.

## Gate G1 — Reusable OHLCV to primary-timeframe evidence path

- Status: active; initial compact horizontal-zone MCP slice implemented, not yet verified
- Goal: provide an end-to-end call from free API/local file through reusable OHLCV to concise per-structure observations exposed by one MCP tool.
- In scope: source-independent core, explicit cached-series identity/provenance, user-supplied geometry, timestamped candle/ATR/interaction facts, fixed-horizon reaction and boundary observations, compact method-versioned output.
- Out of scope: automatic structure discovery, trade decisions or single weighted score, hidden confidence/probability labels, robust data-repair promises, paid data, dashboards/scanners, and undocumented output fields.
- Deliverables: canonical source/local-file contract and reuse behavior; first exact metric methods; stable request/result contract; an MCP adapter calling the same core; deterministic checks and representative evidence.
- Acceptance evidence: compatible bars are reused; every returned value is traceable to bars, configuration and method ID; same input gives same output; partial/censored data is visible; no decision-shaped output.
- Sequence: G1a choose minimal data and event contracts; G1b implement ingestion/cache and horizontal S/R methods; G1c expose the first compact MCP tool; add metrics only as each method owner and check is ready.
- Next gate enabled: G2, additional user-supplied geometry and separately defined multi-timeframe evidence.

## Gate G2 — Structure geometry and event evidence

- Status: planned
- Goal: calculate the same separately documented interaction evidence for manual trendlines, parallel channels and regression channels, with geometry method/parameters visible.
- Candidate additions: touch/retest/return event paths, wick/body anatomy and optional pattern labels, volume against a frozen baseline, momentum/volatility, user-supplied benchmark relative performance, explicit scenario distances.
- Stop condition: do not call a geometry supported until deterministic fixtures cover boundary time, width, interaction side, and transformations.

## Gate G3 — Breakout outcome evaluation

- Status: planned; no empirical results
- Goal: evaluate whether measurements available at a declared crossing are associated with an independently defined forward price path.
- Requirements: pre-register outcome labels/horizons, avoid look-ahead, use chronological holdout/walk-forward and suitable time-matched baselines, account for censoring/overlap/multiple comparisons, report uncertainty and limitations.
- See study plan SR-BREAKOUT-001. The study can find no reliable association; that is a valid result.

## Gate G4 — Extend observations from evidence

- Status: planned
- Scope candidates: additional timeframe/session evidence, historical decay/change summaries, liquidity fields only with a suitable source, more geometry types and explicit user-provided scenarios.
- Add only methods with defined formulas and concrete downstream use.

## Future product gates

Structure scanning, chart UI, portfolio integration, strategy/backtesting tools,
decision journals, MCP resources/prompts beyond the analysis tool, and broader
finance capabilities remain separate product gates. The portfolio dashboard
is an independently owned product; this roadmap does not move its accounting
or risk metrics into the structure package.


At repository level, both products sit inside the Modular Finance Analytics
Workbench direction recorded by ADR-0007 and PRJ-007. Likely future product
gates include
strategy definitions and backtests, reminders/targets, decision and event
journals, technical/fundamental context, news/sentiment/policy evidence,
cross-portfolio analysis, and additional markets or macro series. These remain
uncommitted until current daily-use products expose a concrete need and an
acceptance contract.

These candidates are not commitments; their scope depends on G0 decisions and evidence from earlier gates.
