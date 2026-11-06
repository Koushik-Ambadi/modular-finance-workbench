# Structure evidence catalog and method status

Status: living implementation and methodology index; method fields must be
completed before code emits them.
Created: 2026-11-07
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

- Current: in package code; not yet verified as of the last recorded code review.
- Defined: method documentation exists; not necessarily implemented.
- Candidate: owner requested the observation, but event or formula semantics remain open.
- Unavailable from OHLCV: requires another source or an explicitly named proxy.

## Requested evidence inventory

| Family | Separate measurements requested | Why a downstream consumer may use them | Status and constraints |
|---|---|---|
| Geometry/zone | Exact user anchor points; timestamped line/band bounds; zone width and width/ATR; boundary slope; channel width; regression residual dispersion/fit diagnostics where applicable | Show where the structure lies over time and how much tolerance/fit error surrounds it; enable normalized cross-window comparisons. | Horizontal ATR zone is documented and implemented but unverified. Other geometry/width methods remain candidates; no automated discovery. |
| ATR/volatility | Wilder ATR, ATR percent, realized return volatility over named window; optional range-based estimators after comparison | Provide local movement scale to interpret distances/excursions and distinguish raw price units from volatility-normalized units. | ATR implementation exists, unverified. Each timeframe and as-of value must remain separate; window/estimator choice changes values. |
| Interactions | Episode count; candles/bars and elapsed duration per episode; approach from above/below/inside; touch/wick/body distinctions; time between episodes; gap/time away; near-boundary distance; touch distribution across structure boundaries | Describe how often and from which side price meets the supplied geometry, how long events last, and how interactions are spaced. | Episode semantics documented, code unverified. Near approach, gap and duration semantics remain open; define edge inclusivity and moving-zone behavior. |
| Reaction path | Favorable/adverse excursion in price, percent, and pre-event ATR units; time/bars to excursion; return distance and time; post-touch extrema; reaction direction; sample count and censored count | Quantify observed movement after an interaction and how long the movement took, without labeling it a good or bad reaction. | Candidate. Must use a fixed, declared forward horizon and pre-event normalization. OHLC may not reveal intrabar event ordering; represent ties/ambiguity. |
| Boundary crossing | Wick penetration and close beyond zone; outside-close count/run length; continuation distance/time; return/re-entry; retest count, side and delay; subsequent interaction from opposite side (role-change evidence) | Separate a wick probe, a closing crossing, time outside, continuation, and later return/retest so downstream can inspect each stage. | Candidate descriptive events, not “confirmed breakout”, “rejection”, or permanent role change. Event thresholds/horizons remain open. |
| Candle behavior | Body, range, upper/lower wick, body/wick ratios, close location; event candle count and descriptive pattern labels after definitions | Show the candle shapes and closes observed at the event without hiding the raw OHLC anatomy in a label. | Raw anatomy defined and implemented, unverified. Pattern names need versioned context thresholds; OHLC alone does not reveal path. |
| Volume/activity | Raw volume, dollar-volume proxy, volume versus trailing baseline at touch/crossing and reaction horizon | Show observed activity and whether it differs from the declared trailing baseline at an event. | Candidate. Baseline window, adjustment, units and zero-volume behavior open. A volume proxy is not order-book liquidity. |
| Liquidity | Quoted spread/depth/turnover only when source provides those data; separately named OHLCV-based dollar-turnover proxy if chosen | Describe trading frictions/available depth only when the source actually measures them, or clearly label a turnover proxy. | Not directly observable from OHLCV; source and proxy validity must be declared. Never emit false precision. |
| Momentum/relative strength | Named price return/momentum windows; relative return or relative-price series against user-selected benchmark; later an explicit benchmark selector | Place the structure interaction in the context of recent instrument movement and user-selected benchmark-relative performance. | Candidate. Use aligned observations and common dates. “Relative strength” is not automatically RSI. |
| Scenario geometry | Distance from latest completed close (reference entry) to explicit target/stop/invalidation; arithmetic reward/risk ratio for user-supplied direction and levels | Give downstream a reproducible distance calculation under supplied levels and the agreed current-close reference. | Candidate, requires all scenario inputs. It is arithmetic only, not a recommendation; no executable-fill assumption. |
| Cross-timeframe | Same observations by requested candle interval; optional child-bar path under parent event; compare direction/geometry without merging counts | Reveal whether separate timeframe views agree or differ while preserving their own candle counts and context. | Candidate. Session/calendar alignment and as-of cutoffs are mandatory. |
| Historical change | Raw episode chronology, time-since-last interaction, intervals, changing excursions/volume; optional separately named recency summaries | Let a downstream consumer inspect whether observed event intervals and measurements changed through the declared history. | Raw time series first. No decay weight/half-life selected. |

Definitions of “gap widening”, “touch strength”, “reaction decay”, “structure
break”, “retest”, “support turns to resistance”, and “reaction back” remain
ambiguous unless expressed as event rules over price boundaries and time. The
first version reports measurements that directly support those questions and
does not invent a common strength scale.

## Failure modes to surface

- Manual anchors/geometry encode the user's selection. Their quality is not
  measured by counting later contacts, and retrospectively selected geometry
  cannot be treated as an unbiased historical discovery.
- ATR-zone width and all touch counts depend on ATR length/multiplier. Report
  the chosen configuration and keep sensitivity variants separate.
- Candle ranges do not show intrabar order. If both boundaries/thresholds are
  crossed in one OHLC bar, event ordering is ambiguous unless lower-timeframe
  data resolves it.
- Forward reaction windows at the end of the input are censored; a short
  observed excursion is not a zero/failure outcome.
- Ratio metrics can be undefined with zero denominators or insufficient bars;
  preserve null plus reason and sample count.
- Historical tests can overstate value through look-ahead, survivorship,
  post-hoc thresholds, overlapping windows, multiple comparisons, regime shifts,
  source revisions, unmodeled costs and repeated metric/window searches.
- Vendor volume, adjustment conventions, timezone/session rules, benchmark
  calendars and free-feed history limitations can make similar series
  non-comparable.

## Geometry coverage

Planned user-supplied geometry types are:

1. horizontal support/resistance zone (current code: only implemented type);
2. one manually defined trendline, with its anchor times/prices and tested side;
3. manually defined parallel channel (upper/lower lines or one line plus
   explicit offset);
4. regression channel (declared fit window, regressor, centerline and a
   separately selected/documented residual-width method);
5. horizontal price range, followed by other shapes only after a geometry
   contract defines boundaries over time.

Do not treat two fitting algorithms with different anchor semantics as one
structure ID. Geometry construction/fit and subsequent price-interaction
evidence are separate result sections. The first MCP surface may accept
multiple structures over the same cached candle set, but each structure keeps
its own timeframe, geometry and observations.

## Method record required per emitted field

Every metric owner states: method ID/version; equation; price/volume units and
sign; input source and bar timestamps; timeframe/window/horizon; use of only
information available as-of the event; parameter rationale/candidates and the
selected method; missing/short-sample/censored and tie behavior; worked values;
deterministic implementation checks; empirical evaluation status; known
failure regimes; what it measures and does not establish; and the reason it is
useful to a downstream consumer. Null plus a reason represents unavailable
evidence; zero means a measured zero only.

## Legacy candidate audit

The preserved Python POC exposes ATR, reaction strength, breakout strength,
rejection strength, respect count, touch quality, and ATR volatility context.
It is a discovery inventory, not a validated method list. In particular,
engine/calculations/touch_analysis.py evaluates the entire suffix after each
touch and reaction_strength.py normalizes by the latest full-series ATR.
Thus historical touch outputs can use future data, have unequal forward
horizons, and select a direction from the largest eventual move. The POC's
breakout_strength.py, rejection_strength.py, and touch_quality.py mix
arbitrary weighted terms and threshold-derived confidence. Those scores are
not adopted. Reimplement only the constituent measurements under fixed
event-time windows and evaluate them against separately defined outcomes.

The workspace POC also records support/resistance, trendlines, channels,
Fibonacci levels and 1D/1W/5W/1M perspectives. Its scored/grouped output and
Fibonacci semantics are not accepted by this catalog without a dedicated
method decision.
