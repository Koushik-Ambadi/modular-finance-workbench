# Structure evidence catalog and method status

Status: living implementation and methodology index; method fields must be
completed before code emits them.
Created: 2026-11-07
Updated: 2026-11-16
Update trigger: a metric is defined, implemented, evaluated, changed, or retired.
Source of truth for: structure-evidence families, trust claims, failure modes,
and method lifecycle.
Does not own: MCP transport/schema (see ../mcp-server.md).

## Contract and status vocabulary

The result contains separately named measurements, counts, timestamps, units,
sample sizes, and method references. No global weighted score, hidden
confidence score, structure verdict, “good/bad” label, or trade decision is
emitted. A metric can be useful as descriptive evidence without being
predictive. “Trust” is supported by traceable inputs, deterministic formulas,
independent numerical checks, and empirical stability studies—not by an
arbitrary confidence scalar.

- Current: in package code; covered by automated deterministic unit tests and backtest harness.
- Defined: method documentation exists; not necessarily implemented.
- Candidate: owner requested the observation, but event or formula semantics remain open.
- Unavailable from OHLCV: requires another source or an explicitly named proxy.

## Requested evidence inventory

| Family | Separate measurements requested | Why a downstream consumer may use them | Status and constraints |
|---|---|---|---|
| Geometry/zone | Exact user anchor points; timestamped line/band bounds; zone width and width/ATR; boundary slope; channel width; regression residual dispersion/fit diagnostics where applicable | Show where the structure lies over time and how much tolerance/fit error surrounds it; enable normalized cross-window comparisons. | Implemented and verified (`multi-geometry-evidence-v1`): horizontal ATR zone, 2-point trendline, parallel channel, OLS linear regression channel, and fixed price zones. |
| ATR/volatility | Wilder ATR, ATR percent, realized return volatility over named window; optional range-based estimators after comparison | Provide local movement scale to interpret distances/excursions and distinguish raw price units from volatility-normalized units. | Implemented and verified (`sr-zone-atr-wilder-v1`). Pre-event ATR strictly used to prevent look-ahead bias. |
| Interactions | Episode count; candles/bars and elapsed duration per episode; approach from above/below/inside; touch/wick/body distinctions; time between episodes; gap/time away; near-boundary distance | Describe how often and from which side price meets the supplied geometry, how long events last, and how interactions are spaced. | Implemented and verified (`sr-interaction-episode-v1`). Episode grouping and gap metrics fully tested. |
| Reaction path | Favorable/adverse excursion in price, percent, and pre-event ATR units; time/bars to excursion; directional reaction returns at 1, 3, 5 bars; favorable bounce ratio | Quantify observed movement after an interaction and how long the movement took, without labeling it a good or bad reaction. | Implemented and verified (`reaction-excursion-v1`). Uses fixed forward horizons (1, 3, 5 bars) with pre-event ATR normalization. Censored at series end. |
| Boundary crossing | Wick penetration vs closing breach; run lengths of consecutive breaches; false breakout count (cross and return within 1-3 bars); hold rate | Separate a wick probe from a confirmed close beyond boundary, so downstream can inspect each stage. | Implemented and verified. Hold rate = `(touches - close_breaches) / touches`. |
| Candle behavior | Body, range, upper/lower wick, body/wick ratios, close location, rejection wick ratio | Show the candle shapes and rejection defense observed at the event without hiding raw anatomy in a label. | Implemented and verified (`candle-morphology-v1`). Rejection wick ratio captures lower wick for support, upper wick for resistance. |
| Volume/activity | Raw volume, volume vs trailing 20-bar baseline at touch, breach, and latest bar | Show observed activity and whether it differs from the trailing baseline at an event. | Implemented and verified. Baseline uses up to 20 prior completed candles. |
| Trajectory (Strengthening vs Weakening) | Reaction return delta, rejection wick delta, test gap delta, penetration depth delta | Compare recent interactions against historical interactions to provide mathematical facts on whether defense is expanding or decaying. | Implemented and verified (`trajectory-evidence-v1`). Outputs signed differences; requires >= 3 touches. |
| Cross-structure confluence | Proximity sorting, nearest support, nearest resistance, confluence clusters within 0.5 ATR | Present a multi-structural level map showing overlapping zones across timeframes or types. | Implemented and verified (`cross-structure-confluence-v1`). |

## Implemented Method Records

### Method: `multi-geometry-evidence-v1`
- **Supported Geometries**:
  1. `HorizontalStructure`: Constant anchor price $P$, dynamic boundary $P \pm k \times \text{ATR}_{t-1}$.
  2. `TrendlineStructure`: Interpolated/extrapolated line $P(i) = m \times i + c$ anchored by points $A(t_A, p_A)$ and $B(t_B, p_B)$. Slope $m = (p_B - p_A) / (i_B - i_A)$. Boundary tolerance $k \times \text{ATR}_{t-1}$.
  3. `ParallelChannelStructure`: Baseline $P_{base}(i) = m \times i + c_{base}$, parallel rail $P_{opp}(i) = m \times i + c_{opp}$, midline $M(i) = (P_{base} + P_{opp}) / 2$, channel width $W = |c_{opp} - c_{base}|$.
  4. `RegressionChannelStructure`: OLS linear regression over lookback window $K$:
     $$\bar{x} = \frac{1}{K}\sum x, \quad \bar{y} = \frac{1}{K}\sum y$$
     $$m = \frac{\sum (x - \bar{x})(y - \bar{y})}{\sum (x - \bar{x})^2}, \quad c = \bar{y} - m\bar{x}$$
     Standard error $s_e = \sqrt{\frac{\sum e^2}{K - 2}}$. Upper/lower bands: $m \cdot i + c \pm \text{mult} \times s_e$. $R^2 = 1 - \frac{\text{SSR}}{\text{SST}}$.
  5. `ZoneStructure`: Constant horizontal band $[P_{low}, P_{high}]$, midpoint $(P_{low} + P_{high}) / 2$, width $P_{high} - P_{low}$.
- **Input Constraints**: Timezone-aware timestamps, chronological order, non-zero bar count.

### Method: `reaction-excursion-v1`
- **Equation**:
  For touch bar $i$ and horizon $h \in \{1, 3, 5\}$:
  $$\Delta P_h = C_{i+h} - C_i$$
  $$\text{Return}_h = \frac{\Delta P_h}{C_i} \times 100\%$$
  $$\text{Directional Return} = \begin{cases} +\text{Return}_h & \text{if Support} \\ -\text{Return}_h & \text{if Resistance} \end{cases}$$
  $$\text{ATR Excursion} = \frac{\Delta P_h}{\text{ATR}_{i-1}}$$
- **Normalization**: Pre-event ATR ($\text{ATR}_{i-1}$) is strictly used to eliminate look-ahead bias.
- **Censoring**: If $i + h \ge N$, return is recorded as `None` (censored due to series termination).
- **Favorable Bounce Ratio**: Fraction of valid touch reactions with positive 3-bar directional return.

### Method: `trajectory-evidence-v1`
- **Equation**:
  Partitions touches $M \ge 3$ into recent group (last $K = \min(3, M // 2)$ touches) and historical group (earlier touches).
  $$\Delta \text{reaction} = \text{median}(\text{recent 3-bar returns}) - \text{median}(\text{historical 3-bar returns})$$
  $$\Delta \text{wick} = \text{median}(\text{recent rejection wicks}) - \text{median}(\text{historical rejection wicks})$$
  $$\Delta \text{gap} = \text{median}(\text{recent bar intervals}) - \text{median}(\text{historical bar intervals})$$
  $$\Delta \text{depth} = \text{median}(\text{recent penetration depths}) - \text{median}(\text{historical penetration depths})$$
- **Interpretation**: Strictly mathematical deltas. A positive reaction delta and positive wick delta indicate expanding bounces and defense; negative reaction delta and deeper penetration indicate diminishing bounce reaction and absorption.

### Method: `cross-structure-confluence-v1`
- **Clustering Rule**: Identifies structures whose reference levels at the latest bar fall within $0.5 \times \text{ATR}$ (or 0.75% price distance) of each other.
- **Output**: Reports cluster price range $[\min(L), \max(L)]$, mean level, distance to reference price, and member structure IDs. Identifies nearest support and resistance relative to reference close.

---

## 7. Parametric Structural Diagnostics & Configurable Thresholds

In accordance with PRJ-001, the engine does not emit qualitative, pejorative, or opinionated labels (no "falling knife", "chasing", or "bad trade" heuristics). All lookback windows, moving average periods, and threshold levels are fully parameterized and configurable via `DiagnosticConfig`.

### Configurable Parameters
- `range_windows`: Bar count windows for high-low range percentiles (default: `[20, 60, 252]`).
- `momentum_windows`: Bar count windows for percentage return calculation (default: `[5, 20, 60]`).
- `sma_periods`: Moving average periods (default: `[20, 50, 200]`).
- `volume_baseline_period`: Window for trailing average volume baseline (default: `20`).
- `upper_range_threshold`: Threshold for upper-range location test (default: `80.0%`).
- `lower_range_threshold`: Threshold for lower-range location test (default: `20.0%`).
- `momentum_negative_threshold`: Directional rate-of-change threshold (default: `0.0%`).
- `wick_defense_threshold`: Rejection wick ratio threshold (default: `0.35`).
- `volume_expansion_threshold`: Volume expansion multiple vs baseline (default: `1.3x`).
- `structure_proximity_atr_threshold`: Distance in ATR multiples to consider near structure (default: `1.0`).

### Continuous Measurements
- `range_positions`: Exact percentile within range $[0\% = \text{low}, 100\% = \text{high}]$ for every configured window.
- `sma_values` & `sma_distances_percent`: Absolute price and percentage distance from each configured moving average.
- `trend_alignment`: Moving average stack ordering (`bullish_stacked`, `bearish_stacked`, `pullback_above_200_sma`, `rally_below_200_sma`, `mixed_alignment`).
- `momentum_percent`: Directional return over each configured momentum window.
- `intrabar_close_location`: Candle close position within total bar range $[0.0 = \text{low}, 1.0 = \text{high}]$.
- `lower_wick_ratio`, `upper_wick_ratio`, `body_ratio`: Anatomy ratios relative to candle range.
- `volume_ratio_vs_baseline`: Ratio of evaluation bar volume to trailing baseline average.
- `threshold_exceedances`: Factual boolean evaluation of caller-configured thresholds without moralizing or categorical decisions.

