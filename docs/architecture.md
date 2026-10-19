# Architecture

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-19
Update trigger: a component boundary, data flow, or dependency changes.
Source of truth for: current system boundaries.
Does not own: metric definitions, output field details, or binding rationale (see decisions and future contracts).

## Current system

The new engine has not been implemented. Its intended boundary is a standalone evaluator that receives declared structures and OHLCV data and returns observations. Data acquisition, request validation, structure-zone derivation, metric evaluation, and result serialization should be separate responsibilities where they have independent change or replacement needs. The first end-to-end slice will be a local Python package; no provider adapter is required to prove the calculation path.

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

This is a planning model, not an implemented architecture. No web service, dashboard, scanner, portfolio service, or trading decision logic exists in the new project.

## Analysis request shape (agreed direction)

An analysis request identifies the instrument, a supplied structure, a date window, and a primary candle timeframe. It may request additional perspective timeframes over the declared window when data is available. The primary timeframe remains explicit; additional perspectives are not silently resampled or mixed into it. Expanding the date window for context must also be explicit.

For risk/reward-style observations, the latest close in the declared series is the default reference entry, with its timestamp included. Such output describes a hypothetical scenario for downstream review, not an executable fill or a trade recommendation. A user-supplied benchmark is required for relative-strength comparisons in the initial scope.

Support and resistance are evaluated as zones. The user supplies the structure identity/anchor and the engine derives a zone width from declared evidence and a documented method. The width, derivation inputs, and as-of behavior must be exposed. A prior-bar ATR calibration is proposed in [ADR-0004](decisions/0004-proposed-sr-zone-calibration.md), but is not accepted yet.

## Legacy material

Two prototypes are kept under `reference/legacy/`. They are evidence for behavior and prior design exploration. Their names, thresholds, APIs, and score semantics are not adopted unless a future decision explicitly accepts them.

## Intended maturity

Planning foundation. No analysis capability has been verified in the new project. Scope includes an internal/personal-use baseline; scalability is an architectural quality goal, not a reason to introduce distributed infrastructure before a working local flow exists.

## Technology and conventions

- Python `>=3.12` is declared in `pyproject.toml`; runtime compatibility has not yet been verified.
- Keep market calculations deterministic and independent from provider/file adapters.
- Keep timeframes and metric provenance explicit in input and output contracts.
- Follow canonical records and naming in [`docs/README.md`](README.md).
- The project pins reusable development guidance as the `skills/` Git submodule; this is not a runtime dependency.
