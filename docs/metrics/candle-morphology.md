# Candle morphology and pattern evidence

Status: living
Created: 2026-10-21
Last reviewed: 2026-12-01
Update trigger: OHLC candle features or pattern definitions change.
Source of truth for: price-derived candle anatomy and contextual pattern labels.
Does not own: interaction episodes, volume methods, or trade interpretations.
Related: [ADR-0005](../decisions/0005-structure-interaction-evidence-scope.md),
[S/R interaction methods](sr-zones-and-interactions.md).

## Raw candle measures — method `candle-morphology-v1`

For open `O`, high `H`, low `L`, and close `C`, in the instrument's price
units:

```text
body         = abs(C - O)
upper_wick   = H - max(O, C)
lower_wick   = min(O, C) - L
range        = H - L
body_ratio   = body / range
upper_ratio  = upper_wick / range
lower_ratio  = lower_wick / range
close_location = (C - L) / range
```

The implementation requires `L <= min(O,C) <= max(O,C) <= H`. When `range = 0`,
absolute lengths are zero and all ratios and close location are undefined
(`null` with a reason); do not divide by zero or fabricate a pattern. Ratios
are dimensionless and lie in `[0,1]` for valid OHLC. Output the raw lengths as
well as ratios where applicable.

Calculate raw anatomy for each candle in the requested series. Reports should
surface these fields for candles in or adjacent to an interaction episode and
for closes beyond a zone boundary, without hiding the underlying measurements
behind a pattern name.

Worked example: for `O=10`, `H=14`, `L=8`, `C=12`, body is `2`, upper wick is
`2`, lower wick is `2`, and range is `6`. The three range ratios are each
`1/3`; close location is `(12 - 8) / 6 = 2/3`.

## Pattern labels

Candidate labels include hammer, hanging man, shooting star, inverted hammer,
doji, engulfing, and pin bar. Classification rules need explicit thresholds
for wick/body proportions, candle range, preceding trend/context, multi-candle
lookback, ambiguity, and as-of alignment. Those rules are not yet specified;
therefore no pattern label may be emitted until its deterministic method and
version are documented here.

Labels are descriptive shape/context observations. They do not establish a
reversal, a valid support/resistance level, or a trade decision. Any
context-dependent label may use only data available at the labeled candle's
timestamp. Preserve the underlying ratios and any ambiguity flags so a
downstream consumer can inspect the basis.

## Extended Candle, Compression & Streak Features (`candles_compression` group)

Implemented in `calculations/candles.py` and exposed via `query_market_metrics`:

- **`candle_anatomy` (`candle-anatomy-v2`)**:
  - `gap_pct`: `((open_t - close_{t-1}) / close_{t-1}) * 100` (`null` on bar 0 or `close_{t-1} <= 0`).
  - `gap_filled`: `True` if an upward gap has `low_t <= close_{t-1}` or a downward gap has `high_t >= close_{t-1}`.
  - `range_atr_ratio`: `TR_t / ATR_{t-1}` (`null` when prior Wilder ATR is `null` or zero, e.g. flat NAV bars).
  - `wick_asymmetry`: `(lower_wick - upper_wick) / range` in `[-1, 1]` (`null` when `range == 0`).
- **`inside_bars` (`inside-bars-v1`)**:
  - Bar `t` is an inside bar when `high_t <= high_{t-1}` and `low_t >= low_{t-1}`.
  - Reports `is_latest_inside`, `inside_bar_count` over trailing `lookback` (default `20`), and `consecutive_inside_bars`.
- **`narrow_range` (`narrow-range-v1`)**:
  - `nr_windows` (default `[4, 7]`): `nr_k = True` when `range_t == min(range_{t-k+1..t})` and `range_t > 0`.
  - Flat zero-range NAV series return `False` and `undefined_reason="zero_range_bar"`.
- **`price_streaks` (`price-streaks-v1`)**:
  - `hh_hl_streak`: consecutive bars with `high_t > high_{t-1}` and `low_t > low_{t-1}`.
  - `lh_ll_streak`: consecutive bars with `high_t < high_{t-1}` and `low_t < low_{t-1}`.
  - `up_close_streak` / `down_close_streak`: consecutive bars with `close_t > close_{t-1}` / `close_t < close_{t-1}`.

## Interpretation limits

The same shape can receive different conventional names depending on preceding
trend and chart context. OHLC bars do not reveal the path within a candle; a
lower-timeframe view can enrich the path only when separately supplied,
session-aligned, and reported as a distinct timeframe.
