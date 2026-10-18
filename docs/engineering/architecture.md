# Architecture

Status: living
Created: 2026-10-18
Last reviewed: 2026-10-18
Update trigger: a component boundary, data flow, or dependency changes.
Source of truth for: current system boundaries.
Does not own: metric definitions, output field details, or binding rationale (see decisions and future contracts).

## Current system

The new engine has not been implemented. Its intended boundary is a standalone evaluator that receives declared structures and OHLCV data and returns observations. Data acquisition, structure definition, evaluation, and serialization should be separable where they have independent change or replacement needs.

Expected conceptual flow:

```text
structure definitions + OHLCV bars
                  |
                  v
         validation / normalization
                  |
                  v
     geometry and feature calculations
                  |
                  v
          evidence observations
                  |
                  v
        versioned machine output
```

This is a planning model, not an implemented architecture. No web service, dashboard, scanner, portfolio service, or trading decision logic exists in the new project.

## Legacy material

Two prototypes are kept under `reference/legacy/`. They are evidence for behavior and prior design exploration. Their names, thresholds, APIs, and score semantics are not adopted unless a future decision explicitly accepts them.

## Intended maturity

Planning foundation. No analysis capability has been verified in the new project. Scope includes an internal/personal-use baseline; scalability is an architectural quality goal, not a reason to introduce distributed infrastructure before a working local flow exists.
