# Support/resistance zone and interaction methods

Status: living
Created: 2026-10-21
Last reviewed: 2026-10-21
Update trigger: zone calibration, touch semantics, or interaction fields change.
Source of truth for: versioned horizontal S/R zone and episode measurements.
Does not own: decision labels, recommendations, or external data-source policy.
Related: [ADR-0004](../decisions/0004-proposed-sr-zone-calibration.md),
[ADR-0005](../decisions/0005-structure-interaction-evidence-scope.md).

## Input and units

- `anchor`: user-selected price, in the instrument's quote currency per share or
  contract. Resistance uses the selected candle high; support uses its low.
- `timeframe`: one explicit candle interval; each timeframe is calculated and
  reported separately.
- `period`: positive integer ATR lookback in bars of that same timeframe.
- `multiplier`: non-negative, configurable scalar applied to ATR.
- All OHLC inputs and zone bounds use the same price units. The source candle
  and input anchor are preserved as supplied.

## ATR and zone method `sr-zone-atr-wilder-v1`

For bar `t > 0`, true range is:

```text
TR[t] = max(
  high[t] - low[t],
  abs(high[t] - close[t-1]),
  abs(low[t] - close[t-1])
)
```

For the first bar, where no previous close exists, define `TR[0] = high[0] -
low[0]`. Given configured period `n`, initialize the first ATR at index `n-1`
as the arithmetic mean of `TR[0..n-1]`; for later bars use Wilder smoothing:

```text
ATR[n-1] = sum(TR[0..n-1]) / n
ATR[t]   = ((n - 1) * ATR[t-1] + TR[t]) / n, for t >= n
```

For classifying or reporting the zone at candle `t`, use only the ATR from the
prior completed candle:

```text
half_width[t] = multiplier * ATR[t-1]
lower[t]      = anchor - half_width[t]
upper[t]      = anchor + half_width[t]
full_width[t] = upper[t] - lower[t]
```

Thus the baseline multiplier `0.5` makes the full width equal to one prior-bar
ATR. No zone is emitted before the prior-bar ATR exists. The observation must
identify the input candle timestamp and ATR timestamp used. An incomplete
current candle cannot be used as the prior completed bar.

Baseline: `n = 14`, `multiplier = 0.5`. These values are reproducible defaults,
not optimized or empirically validated. Sensitivity candidates discussed are
periods `14, 21, 30` crossed with multipliers `0.25, 0.5, 0.75, 1.0`; do not
present those candidates as an optimized grid or silently emit all variants in
ordinary analysis. When alternatives are requested, give each a configuration
ID and keep results separate.

Worked calculation with `n = 3`: if the first three true ranges are `2, 3, 1`,
then `ATR[2] = 2`. If `TR[3] = 4`, then
`ATR[3] = ((3 - 1) * 2 + 4) / 3 = 2.6667`. For the next candle `t = 4`, a
multiplier of `0.5` yields half-width `1.3333`; an anchor of `100` produces
bounds `[98.6667, 101.3333]` and full width `2.6667`. The ATR is timestamped at
bar 3 and must be complete before bar 4 begins.

The request may supply `warmup_bars` before the declared analysis window.
Warm-up bars contribute to ATR state only; they do not contribute interaction
episodes, morphology output, or the reference close. If no warm-up bars are
provided, early analysis bars can have `prior_atr_warmup_incomplete` and no zone
observation. This implementation does not silently request or add earlier
data.

## Interaction episode method `sr-interaction-episode-v1`

For a zone `[lower[t], upper[t]]` and candle range `[low[t], high[t]]`, the
candle intersects the zone when `high[t] >= lower[t]` and `low[t] <= upper[t]`.
This inclusive interval-overlap rule is independent of candle close or wick
shape.

For example, with a fixed zone `[99, 101]`, bar ranges `[98.8, 100]` and
`[99.5, 101.2]` form one episode. A following range `[101.1, 102]` ends it; a
later range `[100, 102]` starts a new episode. Equality at 99 or 101 remains an
intersection.

- An episode begins on the first intersecting candle after a fully outside
  candle or the start of the available series.
- Consecutive intersecting candle ranges remain one episode, even if they close
  inside or cross the anchor.
- The episode ends when a candle's complete range is strictly below the lower
  boundary or strictly above the upper boundary.
- A later intersecting candle begins a new episode.
- An exact boundary equality is an intersection; it is not an exit.
- A range that approaches but never overlaps the zone is not a touch. A
  separately defined near-approach metric may report distance to the nearest
  boundary; its threshold remains open.
- `close_position` is `below_zone` when close `< lower`, `above_zone` when close
  `> upper`, and `within_zone` otherwise; equality is inside.
- `approach_side` compares the prior completed close to the current candle's
  bounds: below lower is `from_below`, above upper is `from_above`, otherwise
  null. It is not emitted when prior ATR is unavailable.
- `starts_at_available_boundary` is true only when the episode begins at the
  first candle for which a prior-bar ATR makes a zone observable. Such an
  episode may be left-truncated because pre-roll or earlier interaction data
  was unavailable.
- The episode exit timestamp identifies the first candle whose entire range is
  outside the applicable bounds. If the series ends during an episode, exit is
  null and the last intersecting timestamp is retained.

Because the zone width varies with prior-bar ATR, episode grouping must use the
zone bounds applicable to each candle. Whether a moving boundary that expands
over a candle retroactively joins a prior episode is not settled; the first
implementation should use only same-bar bounds and record this limitation.

The current episode record contains start/last-intersection/exit timestamps,
intersecting candle count, whether it begins at the first available zone
observation, and the approach side when observable. Per-candle bounds and close
positions live in the matching configuration's observation series and can be
joined by timestamp. Penetration and subsequent outcomes are not emitted yet.
Their horizons and maximum favorable/adverse excursion definitions remain open
until separately specified.

## Observation-only boundary and context

Record whether a candle closed below, within, or above the zone. For subsequent
candles, report the same states and return/re-entry behavior over declared
windows. Do not name an event a confirmed breakout, rejection, or trade signal
unless the output explicitly identifies it as a descriptive convention and
the corresponding method has been approved.

Volume, liquidity/spread, capitalization, sector/index movement, benchmark
relative volatility, and earlier reactions are separate evidence/context
fields. They do not alter the baseline zone width. Recency is reported alongside
raw episode evidence; any weighted summaries must preserve raw values and name
their configured half-life and method version.

## Interpretation limits and pending work

ATR reflects recent price movement, not the precision or validity of the
user-selected anchor. The method does not establish that the level is
meaningful or predict future interaction. Candidate periods and widths can
change touch membership mechanically; sensitivity output is essential before
choosing a preferred configuration.

Still open: near-approach threshold, gap handling, minimum meaningful exit,
event horizon, excursion formulas, recency-decay function/half-life, time-varying
zone/episode boundary behavior, and benchmark/index/sector/liquidity data
contracts. These must be settled before corresponding output fields are
implemented.
