# Architecture

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-21
Update trigger: a component boundary, data flow, or dependency changes.
Source of truth for: current system boundaries.
Does not own: metric definitions, output field details, or binding rationale (see decisions and future contracts).

## Current system

The initial in-memory calculation package exists under `src/market_structure_evidence_engine/`; it is not yet runtime-verified. Its boundary is a standalone evaluator that receives declared structures and OHLCV data and returns observations. Data acquisition, request validation, zone calibration, interaction-episode detection, candle morphology, contextual evidence, and result serialization are separated where they have independent change or replacement needs. The first end-to-end slice does not require a provider adapter.

Expected conceptual flow:

```text
structure definitions + OHLCV bars
                  |
                  v
         validation / normalization
                  |
                  v
     structure-zone and metric calculations
                  |
                  v
          evidence observations
                  |
                  v
        versioned output + derivation references
```

The code currently implements only the in-memory primary-timeframe S/R path and raw candle anatomy. No web service, dashboard, scanner, portfolio service, provider adapter, or trading decision logic exists in the new project.

## Analysis request shape (agreed direction)

An analysis request identifies the instrument, a supplied structure, a date window, and a primary candle timeframe. It may request additional perspective timeframes over the declared window when data is available. The primary timeframe remains explicit; additional perspectives are not silently resampled or mixed into it. Expanding the date window for context must also be explicit.

For risk/reward-style observations, the latest close in the declared series is the default reference entry, with its timestamp included. Such output describes a hypothetical scenario for downstream review, not an executable fill or a trade recommendation. A user-supplied benchmark is required for relative-strength comparisons in the initial scope.

Support and resistance are evaluated as zones. The user supplies the structure identity and exact anchor (resistance from a selected high; support from a selected low). The initial zone uses configurable prior-bar ATR period and multiplier, with baseline 14 and 0.5. Optional nested widths expose sensitivity. Interaction episodes, approaches, closes beyond the zone, candle anatomy, and contextual measures remain separate evidence fields. See [ADR-0004](decisions/0004-proposed-sr-zone-calibration.md), [ADR-0005](decisions/0005-structure-interaction-evidence-scope.md), and the versioned metric owners.

For a selected primary interval such as daily candles, lower-timeframe candles may later provide a distinct intrabar view when session-aligned. Their events and counts are not merged into the primary-timeframe observations. Each as-of report must exclude lower-timeframe bars that had not completed at its observation time.

## Legacy material

Two prototypes are kept under `reference/legacy/`. They are evidence for behavior and prior design exploration. Their names, thresholds, APIs, and score semantics are not adopted unless a future decision explicitly accepts them.

## Intended maturity

Prototype. The initial calculation path is authored but not executed or verified. Scope is an internal/personal-use baseline; scalability is an architectural quality goal, not a reason to introduce distributed infrastructure before local behavior is stable.

## Technology and conventions

- Python `>=3.12` is declared in `pyproject.toml`; runtime compatibility has not yet been verified.
- Keep market calculations deterministic and independent from provider/file adapters.
- Keep timeframes and metric provenance explicit in input and output contracts.
- Follow canonical records and naming in [`docs/README.md`](README.md).
- The project pins reusable development guidance as the `skills/` Git submodule; this is not a runtime dependency.

## Planned analysis boundaries

- **Zone calibration:** configurable ATR parameters around the exact supplied anchor.
- **Interaction evidence:** episode grouping and near-approach reporting, separated from outcome observations.
- **Candle morphology:** raw OHLC-derived measures first; versioned pattern labels only after thresholds and context rules are specified.
- **Historical context:** preserve raw reactions; recency and change summaries do not replace episode evidence.
- **External context:** volume, liquidity, sector, index, and market-cap observations remain separate from zone width unless later evidence supports a different method.
