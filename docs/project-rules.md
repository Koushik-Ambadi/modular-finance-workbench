# Project-Specific Rules

- Status: living
- Project identity: Modular Finance Analytics Workbench (`modular-finance-workbench` umbrella); independent market-structure MCP and portfolio Web UI/API products
- Last reviewed: 2026-12-15
- Higher-priority instructions: system, developer, and repository-host instructions take precedence.
- Reset policy: preserve this project's rules only for this project; review explicitly when its identity changes.

## Active rules

### PRJ-001 — Application strictly mathematical facts; LLM synthesis boundary

- Status: active
- Added: 2026-10-18T17:15:00+05:30
- Updated: 2026-12-01T11:47:00+05:30
- Source: user project brief, 2026-10-18; user directive on mathematical facts, 2026-11-18; user clarification on application vs. LLM synthesis boundary, 2026-12-01
- Applies to: engine contracts, MCP tools, REST APIs, glossary explainers, and UI presentations (excluding conversational LLM advisory synthesis)
- Rule: the software layer (engine, MCP tools, APIs, and UI) returns raw, explainable, mathematically verified observations and metrics about supplied market data, structures, and portfolios. It must strictly refrain from emitting categorical trade decisions, price targets, or qualitative value judgments (e.g., "good", "bad", "positive"/"negative" as quality ratings, "buy", "sell", "hold", "healthy", "constructive", "strong", "weak", "favorable", "mediocre", "stellar"). All software outputs, tool descriptions, and UI explainers must state only verified mathematical facts, ratios, distributions, boundaries, and empirical frequencies. Conversational or downstream LLM layers synthesizing these verified facts with macro, micro, company-specific, and global context are explicitly permitted to offer `buy`/`sell`/`hold` recommendations, fallback-vs-breakout probabilities, and risk/reward evaluations backed by cited evidence.
- Rationale: keep deterministic software measurement purely empirical and free from subjective bias while allowing LLM reasoning layers to combine verified facts with broader macro/micro context for user decision support.
- Verification: review engine/API output schemas, tool metadata, UI glossary hints, and tests for absence of qualitative adjectives, price targets, or categorical decision labels.
- Related: `AGENTS.md`, `docs/architecture.md`, `docs/roadmap.md`, `src/market_structure_evidence_engine/mcp_server.py`

### PRJ-002 — Incremental, modular development

- Status: active
- Added: 2026-10-18T17:15:00+05:30
- Source: user project brief, 2026-10-18
- Applies to: project implementation and documentation
- Rule: establish a small stable end-to-end flow first; document explicit assumptions and defer non-core edge hardening until that flow is understood. Keep separable responsibilities modular without creating abstractions that have no current use.
- Rationale: deliver the core measurement path before expanding operational scope.
- Verification: review gate scope and module boundaries against actual change needs.
- Related: `docs/roadmap.md`

### PRJ-003 — Preserve and distinguish prototype evidence

- Status: active
- Added: 2026-10-18T17:15:00+05:30
- Source: user project brief, 2026-10-18
- Applies to: legacy snapshots and new implementation
- Rule: retain old POC materials for reference, but treat them as non-authoritative until their behavior and assumptions are reviewed and explicitly adopted.
- Rationale: restart the project cleanly without losing prior work.
- Verification: legacy references are labeled and excluded from the new package's runtime imports.
- Related: `reference/legacy/`, `docs/architecture.md`

### PRJ-004 — Document every derived value

- Status: active
- Added: 2026-10-18T17:50:00+05:30
- Source: user project brief and clarification, 2026-10-18
- Applies to: every computed output field and metric
- Rule: each derived value must have an authoritative methodology record covering its formula or algorithm, input fields and units, timeframe and lookback/window, alignment/as-of behavior, parameters, missing-data behavior, output units, provenance/version, a worked example or fixture, and interpretation limits. Downstream output must identify the applicable method version or reference. Undocumented derived values must not be emitted.
- Rationale: downstream users need to inspect and reason from how each observation was produced.
- Verification: every output field maps to a metric-methodology entry and a reproducible calculation check.
- Related: `docs/metrics/README.md`, `docs/roadmap.md`

### PRJ-005 — Reuse market data with explicit provenance

- Status: active
- Added: 2026-10-21T11:27:09+05:30
- Source: project-owner clarification, 2026-10-21
- Applies to: API/local-file ingestion, stored OHLCV, timeframe transformations, and evidence provenance
- Rule: free API and local-file sources normalize into a source-independent OHLCV contract. Reuse stored bars across compatible analyses, but compatibility, source identity, coverage, price-adjustment convention, and freshness must be explicit. Do not silently reuse stale/incomplete data or lose source/transformation provenance.
- Rationale: repeated structure/timeframe requests should reuse the same known series and be reproducible.
- Verification: review data-store selection and output provenance against `docs/data-ingestion.md` and ADR-0006.
- Related: `docs/data-ingestion.md`, `docs/architecture.md`, `docs/roadmap.md`

### PRJ-006 — Keep portfolio analytics separate from structure analysis

- Status: active
- Added: 2026-11-05T11:43:00+05:30
- Source: project-owner request, 2026-11-05
- Applies to: `portfolio-analytics/`, `src/market_structure_evidence_engine/`,
  runtime dependencies, data contracts, persistence, tests, and documentation
- Rule: portfolio analytics is an independently packaged product. Neither
  product imports the other or silently reuses the other's domain contracts,
  data, configuration, metrics, or roadmap. Repository-level navigation may
  link both products.
- Rationale: the portfolio system has independent state, users, metrics,
  dependencies, and future prediction work and must not dilute the evidence
  engine's structure-analysis boundary.
- Verification: package import tests and architecture review confirm no runtime
  dependency in either direction.
- Related: `portfolio-analytics/docs/README.md`, `docs/architecture.md`

### PRJ-007 — Evolve as a modular finance kit

- Status: active
- Added: 2026-11-06T11:38:00+05:30
- Source: project-owner direction, 2026-11-06
- Applies to: repository architecture, product roadmaps, shared domain boundaries,
  and future finance capabilities
- Rule: this repository is the evolving home of the Modular Finance Analytics
  Workbench, a modular personal finance and market analytics kit.
  Portfolio analytics and market-structure evaluation are the current daily-use
  products. Future gates may add reminders, targets, strategy definitions and
  backtests, event/decision journals, pattern and mistake learning, technical and
  fundamental evidence, news/sentiment/institution/policy context, additional
  markets, and macro use of bonds or other instruments. Add capabilities only
  through explicit gates and independently owned modules; do not merge current
  product contracts or introduce speculative shared abstractions merely because
  a future suite is planned.
- Rationale: preserve a coherent long-term product direction while allowing the
  current MVPs to evolve from real daily use and measured gaps.
- Verification: root navigation and roadmaps identify product ownership; each
  implemented capability has an explicit contract, evidence, and dependency
  direction; structure and portfolio packages remain runtime-independent until
  a reviewed shared foundation has at least two real consumers.
- Related: `docs/architecture.md`, `docs/roadmap.md`,
  `portfolio-analytics/docs/roadmap.md`

### PRJ-008 — Keep MCP evidence concise and auditable

- Status: active
- Added: 2026-11-07
- Source: project-owner direction, 2026-11-07
- Applies to: market-structure MCP tool contracts and returned evidence
- Rule: expose the analysis through a small number of purpose-named MCP tools. Return one compact nested result with the requested observation groups, relevant values, data/timeframe provenance, method references, and only applicable limitations. Do not duplicate the result as several competing machine-readable formats or emit verbose narrative for every metric. Metric definitions remain in project documentation; all inputs and observations must remain traceable.
- Rationale: downstream agents need complete but concise evidence that can be inspected and passed onward.
- Verification: inspect MCP schemas and representative payloads for field ownership, provenance, compactness, and absence of decision labels.
- Related: `docs/mcp-server.md`, `docs/metrics/structure-evidence-catalog.md`

### PRJ-009 — Separate service layers from external tunnel & reverse-proxy routing

- Status: active
- Added: 2026-12-15T22:46:00+05:30
- Source: project-owner direction on reverse-proxy/tunnel separation and endpoint standardization, 2026-12-15
- Applies to: `src/market_structure_evidence_engine/mcp_server.py`, `portfolio-analytics/`, `config/`, `scripts/`, and launchers
- Rule: keep the MCP layer (`127.0.0.1:8765`, `/mcp`, `/health`) and Web UI + REST API layer (`127.0.0.1:8785`, `/`, `/static/*`, `/api/*`, `/health`) strictly independent from external public tunnel or reverse-proxy routing. Services must never hardcode gateway-specific prefixes (such as `/finance/*`) in FastAPI mounts, MCP docs, or frontend JavaScript; support optional explicit `QPA_ROOT_PATH`, `QPA_PROXY_HEADERS`, `MSEE_MCP_PATH`, `MSEE_ALLOWED_HOSTS`, and `MSEE_ALLOWED_ORIGINS` env configuration instead. Default ports, launcher titles, `.env.example`, and documentation must remain synchronized.
- Rationale: a dedicated external project owns public tunneling and reverse-proxy routing (`127.0.0.1:8766`); decoupling services keeps local loopback operation, container deployments, and proxy routing clean and portable.
- Verification: verify `GET /health` on both services, default port `8765` / `8785` consistency, dynamic root resolution in `*.bat` launchers, and absence of hardcoded gateway prefixes in source files.
- Related: `config/runtime.env.example`, `docs/mcp-server.md`, `skills/project-lifecycle-governance/references/engineering/service-endpoints-and-proxy-boundaries.md`
