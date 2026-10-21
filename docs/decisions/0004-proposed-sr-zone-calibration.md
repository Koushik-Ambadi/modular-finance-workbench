# ADR 0004: Configurable ATR-based S/R zone baseline

- Status: accepted direction; baseline parameters are not optimized
- Date: 2026-10-21 (confirmed from saved discussion dated 2026-10-19)
- Decision owner: project
- Source: [saved zone-calculation and features discussion](../../reference/discussions/2026-10-19-structure-analysis-zone-calculation-and-features.html), user turns 5, 7, and 9.

## Problem

The user supplies a support or resistance anchor, but interactions are evaluated
against a zone. A reproducible width is needed, and historical observations
must not use volatility information from after the observed candle.

## Decision

Use the supplied support/resistance anchor and a configurable ATR period and
multiplier as the initial reproducible zone-calibration method. The baseline
configuration is Wilder ATR period 14 and multiplier 0.5. For candle `t`, use
only the volatility estimate available from the prior completed candle. Define
`half_width[t] = multiplier * ATR_period[t-1]`, with zone bounds
`[anchor - half_width[t], anchor + half_width[t]]` and full width
`2 * half_width[t]`.

ATR period and multiplier are configurable. The baseline is a starting
measurement convention, not an empirically optimal setting. Support multiple
nested widths for sensitivity analysis, with one designated baseline and
separate results per configuration. Preserve the original anchor exactly;
never move it to improve historical fit.

This derives a volatility-scaled tolerance around an anchor. It does not infer
the anchor from history, predict a bounce, determine whether a structure is
valid, or make a trade decision. ATR initialization, warm-up, units, and
reporting behavior are specified in
[`../metrics/sr-zones-and-interactions.md`](../metrics/sr-zones-and-interactions.md).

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
make earlier observations depend on later volatility. This decision uses
prior-bar ATR to avoid that specific look-ahead path; it does not establish
that 0.5 is the best tolerance.

## Alternatives

- User-supplied fixed width: simple and interpretable but requires another
  input and does not adapt to scale/volatility; retain as a possible later
  comparison.
- Calibrate width from historical reactions: potentially data-adaptive, but
  requires a calibration window, anti-overfit policy, and leakage controls that
  are not established; defer.
- Full-window median ATR: present in a legacy prototype; rejected for
  time-local historical observations because future volatility can affect past
  zone membership.

## Consequences

- ATR definition, Wilder smoothing, initialization, warm-up, units, and
  timeframe behavior must be added to the metric methodology before code emits
  zone bounds.
- Each time frame has its own ATR series and remains separately reported.
- Width sensitivity must be visible in output or an explicit analysis; never
  select a configuration solely because it increases rejection counts.
- Volume, liquidity/spread, market capitalization, sector/index moves, and
  previous reactions are measured separately as context. They do not change
  zone width in the baseline unless a later experiment supports that behavior.

## Reconsider when

Deterministic examples, sensitivity analysis, or out-of-sample evidence show
that this baseline is unstable, unhelpful, or systematically misclassifies the
structure interactions users intend to measure.
