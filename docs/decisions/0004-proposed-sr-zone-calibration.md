# ADR 0004: Proposed S/R zone calibration for the first slice

- Status: proposed; not approved for implementation
- Date: 2026-10-19
- Decision owner: project

## Problem

The user supplies a support or resistance anchor, but interactions are evaluated
against a zone. A reproducible width is needed, and historical observations
must not use volatility information from after the observed candle.

## Proposal for review

For each candle timeframe, calculate Wilder ATR(14). For candle `t`, use only
the ATR known at the prior completed candle, `ATR14[t-1]`. Define a symmetric
half-width as `0.5 * ATR14[t-1]` and the zone as
`[anchor - half_width, anchor + half_width]`. Return the anchor, bounds, full
width, prior ATR, multiplier, timestamp, timeframe, and method version with
each observation. Do not calculate observations before the ATR warm-up is
complete; exact insufficient-history representation belongs in the output
contract.

This proposes a volatility-scaled tolerance around the supplied anchor. It does
not claim the multiplier is empirically optimal, estimate a probability of a
bounce, or turn the result into a trade decision. A later sensitivity report
can show how alternative multipliers change touch and reaction membership.

## Evidence and limits

Research supports studying support/resistance interactions, but does not
establish one universal zone-width formula. The New York Fed study concerns
foreign-exchange order clustering; the tick-clustering paper studies EUR/USD;
the equity-market paper studies Fibonacci retracements specifically. These are
relevant context, not validation of the proposed ATR multiplier. See the
[New York Fed report](https://www.newyorkfed.org/research/staff_reports/sr125.html),
[currency-market clustering paper](https://www.aimspress.com/article/doi/10.3934/NAR.2020021),
and [Fibonacci retracement study](https://www.sciencedirect.com/science/article/pii/S0957417421012495).

The legacy Python POC used a 0.5 ATR zone buffer, but estimated it from a
full-series median ATR. That reference does not validate the parameter and can
make earlier observations depend on later volatility. This proposal uses
prior-bar ATR to avoid that specific look-ahead path; it does not establish
that 0.5 is the best tolerance.

## Alternatives

- User-supplied fixed width: simple and interpretable but requires another
  input and does not adapt to scale/volatility.
- Calibrate width from historical reactions: potentially data-adaptive, but
  requires a calibration window, anti-overfit policy, and leakage controls that
  are not established.
- Full-window median ATR: present in a legacy prototype; rejected for
  time-local historical observations because future volatility can affect past
  zone membership.

## Consequences if accepted

- ATR definition, Wilder smoothing, initialization, warm-up, units, and
  timeframe behavior must be added to the metric methodology before code emits
  zone bounds.
- Each time frame has its own ATR series and remains separately reported.
- Multiplier sensitivity and touch-event semantics remain explicit follow-up
  work rather than hidden tuning.

## Reconsider when

Deterministic examples, sensitivity analysis, or out-of-sample evidence show
that this width is unstable, unhelpful, or systematically misclassifies the
structure interactions users intend to measure.
