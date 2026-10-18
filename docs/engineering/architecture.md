# Architecture

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-18
Update trigger: a component boundary, data flow, or dependency changes.
Source of truth for: current system boundaries.
Does not own: metric definitions, output field details, or binding rationale (see decisions and future contracts).

## Current system

The new engine has not been implemented. Its intended boundary is a standalone evaluator that receives declared structures and OHLCV data and returns observations. Data acquisition, structure definition and zone derivation, evaluation, metric methodology, and serialization should be separable where they have independent change or replacement needs.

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

Support and resistance are evaluated as zones. The user supplies the structure identity/anchor and the engine derives a zone width from declared evidence and a documented method. The width, derivation inputs, and calibration window must be exposed; the exact calculation and its as-of behavior remain G0 contract work.

## Legacy material

Two prototypes are kept under `reference/legacy/`. They are evidence for behavior and prior design exploration. Their names, thresholds, APIs, and score semantics are not adopted unless a future decision explicitly accepts them.

## Intended maturity

Planning foundation. No analysis capability has been verified in the new project. Scope includes an internal/personal-use baseline; scalability is an architectural quality goal, not a reason to introduce distributed infrastructure before a working local flow exists.
