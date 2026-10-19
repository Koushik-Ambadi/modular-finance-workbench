# structureEval — Restart Context

**Purpose:** Product-level specification for restarting `structureEval`. This describes what the system evaluates, expected metrics, normalization, inputs, outputs, and boundaries—not implementation code.

## 1. Product purpose

`structureEval` evaluates a user-defined market structure and produces quantitative, interpretable evidence about its behavior and strength. It starts as a standalone local web app and later becomes a tool used by an agent.

The user supplies the structure type and anchor points. The engine projects the structure over market candles, detects touches, analyzes what happens after each touch, calculates metrics, and returns a JSON-ready report.

## 2. Responsibilities and boundaries

**Owned here**
- Load OHLCV candles (Yahoo Finance was the only source previously implemented).
- Interpret user-defined geometry from anchor points.
- Detect/group touches against the structure.
- Analyze reaction, respect, rejection, and breakout behavior.
- Calculate normalized metrics and actionable explanations.
- Return a report for the Web UI and future LLM consumption.

**Outside scope**
- Automatically discovering candidate structures from charts.
- Cross-sectional ranking of many stocks (separate batch module).
- Trade decisions/execution.
- EMA/DMA and blended multi-timeframe analysis for V1.
- Production-grade multi-user infrastructure.

## 3. User workflow

1. Select symbol.
2. Select candle timeframe and evaluation history/period.
3. Select structure type.
4. Enter anchor points as date/time + price.
5. Use defaults or configure touch tolerance/confirmation settings.
6. Engine loads candles, constructs geometry, detects/group touches, analyzes outcomes, calculates metrics, and returns a report.
7. UI displays summary, metrics, per-touch evidence, and raw JSON.
8. Real examples/results are shared with the master agent to refine formulas and identify missing signals.

**Key requirement:** users enter anchors, not every touch. The engine detects touches automatically.

## 4. Market data and timeframe

- OHLCV fields: timestamp, open, high, low, close, volume.
- Yahoo Finance ingestion and conversion to internal market data were previously implemented; empty responses and Yahoo Finance MultiIndex columns were handled.
- **Candle timeframe** (daily/weekly/hourly if supported) is separate from **evaluation period** (e.g. 3 months, 1 year).
- Both must be explicit in the request and report.
- Weekly candles consolidate daily sessions; touch counts and candle anatomy therefore differ by timeframe. Evaluate consistently using the selected candle series.
- Do not silently mix timeframes or count lower-timeframe candles as extra touches.
- V1 evaluates one timeframe per run. Multi-timeframe blended views are deferred.
- Anchor timestamps and candle timestamps must use consistent timezone/session semantics. Verify exact rules and supported Yahoo intervals against the data source implementation.

## 5. Structures and anchors

### Horizontal support/resistance
- User selects support or resistance and provides a price level.
- One price defines a horizontal line.

### Trendline
- User supplies at least two timestamp/price anchors.
- Engine projects the line through the selected candle history.
- Engine does not discover the line automatically.

### Parallel channel
- User intent: each parallel line is anchored by two points (four points total).
- Upper/lower roles must be explicit.

### Zone
- An area with upper/lower boundaries, not a single price.
- Planned behavior includes candle-overlap detection and supply/demand-area handling; do not assume this is implemented.

### Identity
- `structure_id` identifies the structure.
- `evaluation_id` identifies a specific evaluation run.
- Keep them separate to allow the same structure to be evaluated over different histories/timeframes later.

## 6. Geometry, touch detection, and confirmation

Conceptual flow:

Structure anchors + market data → geometry projection → touch detection → group consecutive contacts → annotate touches → analyze outcomes → metrics → report.

- Horizontal level: compare candle high/low and body range to the level.
- Trendline: project line value at each candle timestamp, then compare candle range/body against it.
- Zone: eventually detect candle overlap with zone boundaries.
- A configurable, scale-aware tolerance may be needed; exact formula/default remains open.
- Touch confirmation is an objective annotation, not itself a subjective strength score.

### Grouping consecutive contacts
- Several consecutive candles lingering at/crossing the structure should normally count as one logical touch.
- A new touch generally requires price to exit and later re-enter the tolerance region, or another explicitly defined separation rule.
- Exact exit/re-entry gap and grouping policy are open decisions; do not hide an arbitrary hardcoded threshold.
- This matters especially on weekly candles and when comparing different candle timeframes.

### Touch evidence
Record enough evidence for auditing and later metric refinement:
- timestamp/candle index
- representative price and/or structure price at touch
- confirmation type (wick/body/close; final taxonomy open)
- candle anatomy (upper/lower wick, body size, wick/body ratios where meaningful)
- candles grouped into the logical touch
- structure identity and relevant geometry context

Keep touch confirmation, reaction direction, and breakout direction distinct.

## 7. Normalization

Cross-symbol comparability is a core requirement: a 5-point move can be large for one instrument and negligible for another.

- Do not score strength using raw price-point magnitudes alone.
- Prefer ATR-relative movement and ratios.
- Normalize reaction distance, breakout distance, and similar movements using ATR where appropriate.
- Use ratios/proportions for touch rates, candle anatomy, and consistency where appropriate.
- Preserve raw price movement as supporting evidence when useful, but base comparable strength metrics on normalized values.
- Wilder ATR with configurable period and default 14 was implemented previously.
- ATR depends on candle timeframe; do not compare ATR values across timeframes as interchangeable.
- If history is insufficient or ATR unavailable, report the limitation rather than a misleading score.

## 8. Metrics previously reported as implemented

These were reported in the old codebase. Their existence does not mean formulas are validated or final; inspect the code and test against real charts after restarting.

### `volatility_context`
Describes recent volatility context using ATR. Previously returned an ATR-related value, confidence, summary, and details. Exact baseline for “high/low volatility” was not finalized.

### `reaction_strength`
Quantifies movement away from a structure after touch. Previously reported:
- average ATR-normalized reaction
- reactions per touch
- strongest/weakest reaction
- average bars to peak

Known caveat: reaction window, return-to-structure behavior, and breakout/rejection handling need refinement.

### `touch_quality`
Scores the quality of individual contacts using:
- touch confirmation
- candle anatomy/wick behavior
- whether the structure was broken (`broke_structure`)

Previously returned average score and individual touch scores. A shared `calculate_touch_quality_score()` helper was added. Weights/thresholds are not final.

### `respect_count`
Previously defined respect as a valid/confirmed touch where the structure was not broken. Returned:
- `total_respects`
- `total_touches`
- `respect_ratio`
- `respected_touch_indices`

This is a simple first definition; later refinement may distinguish weak reactions, penetration, and confirmed breaks.

### `rejection_strength`
Scores rejection using:
- reaction ATR multiple
- rejection speed (`bars_to_peak`)
- touch quality
- respect outcome

Previously returned average, strongest, weakest, and individual rejection scores. Formula and direction semantics require validation.

### `breakout_strength`
Previously evaluated touches where `broke_structure == true`, using:
- breakout ATR multiple
- follow-through
- breakout speed
- breakout direction

Previously returned average breakout strength, breakout count, strongest breakout, and individual breakout scores. Confirmation, false-breakout, retest, and follow-through-window logic require refinement.

## 9. Shared touch analysis

The old codebase added a `TouchAnalysis` model/calculation so all metrics can use a consistent per-touch interpretation rather than independently scanning candles.

Fields discussed/reported:
- touch index
- reaction distance and ATR multiple
- bars to peak
- returned to structure
- broke structure
- reaction direction
- breakout direction
- maximum favorable move
- maximum adverse move

Semantic rules:
- Reaction direction = direction price moved in response to the touch.
- Breakout direction = direction price crossed/broke the structure.
- These are not interchangeable.
- Favorable/adverse movement should be defined consistently relative to the reaction direction.
- Previously, breakout direction was changed to use structure type (support/resistance) rather than simply the largest price move. Validate this for trendlines/channels; geometric crossing direction may be needed.
- Per-evaluation TouchAnalysis caching was identified as necessary so metrics reuse the same results; completion was not confirmed.

## 10. Important behavior to evaluate

- **Reaction window:** how many candles are examined after a touch, or event-based stopping condition.
- **Return to structure:** whether price returns after initially reacting.
- **Breakout confirmation:** wick penetration is evidence, not automatically a confirmed breakout. Distinguish wick, close/body crossing, sustained close, and follow-through.
- **False breakout:** a break that fails and returns across/inside the structure within a defined window.
- **Retest:** later return to a broken structure and whether it holds/fails.
- **Follow-through:** continuation after confirmed breakout, normalized by ATR and measured over a clear window.
- **Reaction speed:** `bars_to_peak`; interpret relative to timeframe (3 daily bars differ from 3 weekly bars).
- **Favorable/adverse excursion:** maximum move in and against the intended reaction direction.
- **Structure age/time span:** anchor dates and evaluation history provide useful context; exact age metric was not finalized.

## 11. Report requirements

The report is consumed by a human and an LLM. The LLM should interpret metrics, not recalculate them from candles.

Include:
- evaluation ID and timestamp
- symbol, candle timeframe, selected history/period
- structure ID/type/anchors and geometry settings
- data coverage and warnings
- each metric's name, value, units/normalization, confidence if justified, summary, and supporting details
- touch count and per-touch evidence
- reaction/rejection/breakout outcomes, timestamps, and ATR-relative magnitudes
- limitations/unavailable calculations
- concise overall interpretation and actionable observations grounded in results
- JSON-ready output

Do not produce unsupported buy/sell recommendations. This module evaluates structures; a separate decision/filtering module owns decisions. Avoid one opaque overall score that hides contradictory evidence.

## 12. Standalone UI and future agent integration

V1 local UI:
- symbol
- candle timeframe
- evaluation period
- structure type
- anchor points
- touch settings if exposed

On Evaluate: load data → evaluate → show summary, metrics table/cards, touch/event evidence, and collapsible raw JSON.

Future tool contract: input structure definition + market-data selection/settings; output report with metrics, evidence, warnings, and metadata. No agent routing, memory, decision logic, or cross-stock ranking inside the engine.

## 13. Previous implementation status (must recheck)

Previously reported implemented:
- Yahoo Finance ingestion and internal `MarketData`
- candle/market data models
- `StructureDefinition`, `TouchPoint`, `MetricResult`, `EvaluationResult`, `EvaluationContext`
- per-evaluation calculation cache
- Wilder ATR
- reaction calculations
- `TouchAnalysis`
- six metrics listed above
- `EvaluationEngine`
- JSON-ready `ReportBuilder`
- tests passing (reported counts changed as tests were added)

Previously reported missing/incomplete:
- automatic touch detection from anchors
- full geometry for horizontal lines, trendlines, channels, zones
- consecutive-candle grouping and exit/re-entry policy
- confirmed per-evaluation `TouchAnalysis` cache
- refined breakout/rejection, false-breakout, retest, follow-through
- real-chart validation
- API and Web UI
- report refinement
- validated metric formulas/thresholds

Treat this as historical context, not verified current repository state.

## 14. Development principles

- Keep architecture slim and understandable.
- Prioritize valuable, explainable metrics and real-chart correctness.
- Reuse shared per-touch analysis.
- Avoid registries, dependency injection, factories, and premature abstractions.
- Keep raw facts separate from interpretation and scoring.
- Each metric needs a clear meaning, evidence fields, normalization, limitations, and tests.
- For each task report: Completed, Files updated, Changes, Validation, Known limitations.
- Use real charts and surprising outputs for gap analysis with the master agent.
