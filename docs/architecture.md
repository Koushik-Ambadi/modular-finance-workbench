# Architecture

Status: living
Created: 2026-10-18
Last reviewed: 2026-11-07
Update trigger: a component boundary, data flow, or dependency changes.
Source of truth for: current system boundaries.
Does not own: metric definitions, output field details, or binding rationale (see decisions and future contracts).

## Workbench and current products

The repository identity is **Modular Finance Analytics Workbench** per
[ADR-0007](decisions/0007-finance-workbench-identity.md). It contains separate
market-structure evidence and portfolio-analytics products. The root owns
navigation and sequencing; neither product depends on the other's runtime
contracts. Future common code requires a demonstrated shared contract.

The initial in-memory calculation package exists under `src/market_structure_evidence_engine/`; its runtime imports and MCP transport are verified, while its calculation behavior still lacks the complete deterministic suite required by G1. Its boundary is a standalone evaluator that receives declared structures and OHLCV data and returns observations. The intended core flow adds replaceable API and local-file sources, reusable persisted OHLCV, candle/timeframe normalization, structure calculations, evidence calculations, and machine-readable output. The current package does not yet implement acquisition, local-file parsing, persistence, timeframe transforms, or the broader evidence catalog. See [market-data ingestion and reuse](data-ingestion.md) for the source/cache boundary and [metric owners](metrics/README.md) for evidence scope.

Expected conceptual flow:

```text
API/local file → reusable OHLCV store → canonical candle series
                  |
                  v
         timeframe normalization
                  |
                  v
     supplied structure + evidence calculations
                  |
                  v
   machine-readable observations + provenance
                  |
                  v
        downstream consumer (outside this boundary)
```

The structure package currently implements only the in-memory primary-timeframe S/R path, raw candle anatomy, and a thin MCP adapter over stdio or Streamable HTTP. No API/local-file adapter, persisted cache, timeframe transformation, extended touch-outcome catalog, scanner, or structure-level dashboard exists. Portfolio analytics is implemented separately. No trading decision logic exists in either product.

The repository also contains an independently packaged product under
[`portfolio-analytics/`](../portfolio-analytics/). It has its own domain,
dependencies, persistence, API, tests, and documentation. It is not part of the
market-structure engine described in this document and no runtime dependency is
allowed in either direction; see project rule PRJ-006.

## Workbench product direction

The repository is the umbrella for an incrementally developed personal finance
and market analytics workbench. Portfolio analytics and market-structure
evaluation are the current runtime products. The structure product's target
includes user-supplied horizontal levels/zones, trendlines, parallel channels,
regression channels, and additional explicitly defined geometry, analyzed for
separate price/volume/candle/timeframe observations and exposed through one
concise MCP tool. Future reminders, targets, strategy/backtest records, event
journals, technical/fundamental evidence, market context, sentiment, policy,
and additional asset classes remain separate roadmap concepts. The umbrella
does not erase independent packages, state, contracts, or release boundaries.

## Analysis request shape (agreed direction)

An analysis request identifies the instrument, a supplied structure, a date window, and a primary candle timeframe. It may request additional perspective timeframes over the declared window when data is available. The primary timeframe remains explicit; additional perspectives are not silently mixed into it. Any derived/resampled candle series records its source interval and transformation method. Expanding the date window for context must also be explicit.

For risk/reward-style observations, the latest close in the declared series is the default reference entry, with its timestamp included. Such output describes a hypothetical scenario for downstream review, not an executable fill or a trade recommendation. A user-supplied benchmark is required for relative-strength comparisons in the initial scope.

Support and resistance are evaluated as zones. The user supplies the structure identity and exact anchor (resistance from a selected high; support from a selected low). The initial zone uses configurable prior-bar ATR period and multiplier, with baseline 14 and 0.5. Optional nested widths expose sensitivity. Interaction episodes, approaches, closes beyond the zone, candle anatomy, and contextual measures remain separate evidence fields. See [ADR-0004](decisions/0004-proposed-sr-zone-calibration.md), [ADR-0005](decisions/0005-structure-interaction-evidence-scope.md), and the versioned metric owners.

For a selected primary interval such as daily candles, lower-timeframe candles may later provide a distinct intrabar view when session-aligned. Their events and counts are not merged into the primary-timeframe observations. Each as-of report must exclude lower-timeframe bars that had not completed at its observation time.

## Legacy material

Two prototypes are kept under `reference/legacy/`. They are evidence for behavior and prior design exploration. Their names, thresholds, APIs, and score semantics are not adopted unless a future decision explicitly accepts them.

## Intended maturity

Prototype. The initial calculation path is authored but not executed or verified. Scope is an internal/personal-use baseline; scalability is an architectural quality goal, not a reason to introduce distributed infrastructure before local behavior is stable.

## Technology and conventions

- Python `>=3.12` is declared in `pyproject.toml`; setup, tests, and both local services were verified on Python 3.13.7.
- Keep market calculations deterministic and independent from provider/file adapters.
- Keep timeframes and metric provenance explicit in input and output contracts.
- Follow canonical records and naming in [`docs/README.md`](README.md).
- The project pins reusable development guidance as the `skills/` Git submodule; this is not a runtime dependency.

## Planned analysis boundaries

- MCP is a thin adapter over callable market-structure business logic, not the
  calculation engine or a second source of metric definitions.
- Stdio is the default MCP subprocess transport. Streamable HTTP uses
  environment-configured host/port settings, defaults to loopback port 8765,
  and can bind to `0.0.0.0` later inside a reviewed container deployment.
- **Zone calibration:** configurable ATR parameters around the exact supplied anchor.
- **Interaction evidence:** touch episodes, approach side, recurrence interval, time in/away from zone, boundary crossings, returns/retests, and subsequent price paths, with each field separately defined and no verdict labels.
- **Candle morphology:** raw OHLC-derived measures first; versioned pattern labels only after thresholds and context rules are specified.
- **Reaction evidence:** report price excursion magnitudes and elapsed bars/time to reach them, breach/return/revisit observations, and history/recency behavior while retaining raw events; formula, horizon, censoring, and decay remain to be specified.
- **Volume and market context:** OHLCV volume measures, user-supplied benchmark relative strength, momentum, and volatility are separate observations. Liquidity requires a declared proxy or additional spread/quote data and must not be fabricated from OHLCV.
- **Scenario geometry:** entry-relative distances and risk/reward arithmetic require explicit scenario inputs and provenance; output remains descriptive and is not a trade decision.
