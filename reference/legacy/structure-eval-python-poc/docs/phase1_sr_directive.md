# Phase 1 Implementation Directive
## Support/Resistance Metric Engine — MVP

**Issued by:** Quant Research Layer
**Consumer:** Implementation team / coding agent
**Structure under test:** Support/Resistance (validates full pipeline architecture)

---

## 0. Context You Need

This engine sits between Structure Detection and the Decision Agent:

```
Market Data → Structure Detection → [THIS ENGINE] → Decision Agent
```

Your job: given a structure definition (touch points + kind + timeframe) and OHLCV data, compute the metrics specified below and return them in the output contract format. You do not interpret, score, or recommend anything. No buy/sell/strength labels — numeric facts only.

This is a fresh repo — nothing exists yet. Build the foundation as part of this phase:
- Touch-point ingestion: accept date/price pairs with an explicit `kind` label (`support`, `resistance`, `trendline`, `zone`) and a timeframe. `kind` is always caller-provided input, never inferred from price action.
- Line fit: linear regression through touch points (horizontal for S/R, sloped for trendlines — slope falls out of the regression, not hardcoded).
- ATR-based zone: float a zone around the fitted line, width driven by ATR, recomputed per bar.
- `channel_pair` reference field: include it in the structure schema now (two structure instances linked by this field) but no channel logic yet — it stays unused this phase, just don't design it out.
- Timeframe resampling: handle broker-specific candle anchoring explicitly — e.g. Groww's weekly candles anchor to Monday (`W-MON`), not the pandas default. Don't hardcode one convention; make the anchor a parameter.

Build only as much of this as Section 2's metrics require. Don't gold-plate the foundation ahead of need.

---

## 1. Task Breakdown

### Task 1.1 — Shared Dependency Layer
Build once, reused by every structure-specific metric below.

### Task 1.2 — Structure-Specific Metrics (Support/Resistance)
Depends on 1.1 outputs.

### Task 1.3 — Output Contract
Single JSON schema all metrics populate into.

### Task 1.4 — Validation Harness
Compute metrics on at least 3 real Groww-sourced S/R structures you provide as touch-point input; return raw output for review before wiring into anything downstream.

Do all four tasks in this cycle. Do not wait for approval between 1.1 and 1.2 — they're specified fully below.

---

## 2. Metric Registry — Full Specification

Schema (every metric must conform):

```yaml
name: string
purpose: string
applicable_structures: [list]
required_inputs: [list]
dependencies: [list]
output_type: float | int | categorical_enum | array
units: string
normalization: none | z_score | percentile | min_max | ratio
confidence_method: string
failure_conditions: [list]
consumers: [list]
computation_cost: low | medium | high
reusability: universal | structure_specific
notes: string
```

---

### 2.1 `volatility_context` (universal — compute first, shared dependency)

```yaml
name: volatility_context
purpose: >
  Characterize prevailing volatility regime at each touch point and
  across the structure's lifetime, so reaction magnitude can be
  judged relative to normal noise rather than in absolute price terms.
applicable_structures: [support, resistance, trendline, channel, all_future]
required_inputs: [ohlc_series, timeframe, atr_period_default_14]
dependencies: [none]
output_type: array
units: composite (see notes)
normalization: ratio (ATR%), z_score (ATR regime)
confidence_method: >
  Confidence degrades if fewer than atr_period bars are available
  before the earliest touch point (insufficient warm-up).
failure_conditions:
  - "fewer than atr_period bars available before first touch"
  - "zero or negative price data (bad feed)"
consumers: [reaction_strength, breakout_pressure_future, rejection_quality]
computation_cost: low
reusability: universal
notes: >
  Output is a bundle per bar: {atr, atr_pct, atr_zscore_63bar}.
  atr_pct = ATR / close (normalizes across price levels).
  atr_zscore = current ATR vs trailing 63-bar ATR distribution
  (regime: expanding/contracting/normal — numeric z-score only,
  no categorical label emitted).
```

### 2.2 `volume_confirmation` (universal)

```yaml
name: volume_confirmation
purpose: >
  Quantify whether volume at a touch/reaction point is elevated or
  depressed relative to baseline, as a factual input to reaction
  quality — not an interpretation of buyer/seller strength.
applicable_structures: [support, resistance, trendline, channel, all_future]
required_inputs: [volume_series, timeframe]
dependencies: [none]
output_type: float
units: ratio
normalization: ratio (touch bar volume / trailing avg volume)
confidence_method: >
  Requires minimum 20-bar trailing volume history. Below that,
  output is null with failure_condition flagged, not a default value.
failure_conditions:
  - "fewer than 20 bars trailing volume available"
  - "volume data unavailable for instrument (some indices)"
consumers: [reaction_strength, rejection_quality]
computation_cost: low
reusability: universal
notes: >
  volume_ratio = volume_at_touch_bar / SMA(volume, 20).
  Emit raw ratio, not a boolean "confirmed/not confirmed" —
  that thresholding is a Decision Agent concern.
```

### 2.3 `structure_age` (universal)

```yaml
name: structure_age
purpose: >
  Measure how long a structure has existed, in both bar-count and
  calendar-time terms, since multi-timeframe comparison requires
  time-based not index-based age.
applicable_structures: [support, resistance, trendline, channel, all_future]
required_inputs: [first_touch_date, last_touch_date, current_date, timeframe]
dependencies: [none]
output_type: array
units: composite (days, bar_count)
normalization: none
confidence_method: not applicable (deterministic calendar arithmetic)
failure_conditions:
  - "fewer than 2 touch points (age undefined for single-touch structure)"
consumers: [support_decay, reaction_strength]
computation_cost: low
reusability: universal
notes: >
  Output: {age_days, age_bars, first_touch_date, last_touch_date}.
  age_bars is timeframe-relative (a "bar" on weekly != bar on daily) —
  never compare age_bars across timeframes, only age_days.
```

---

### 2.4 `touch_density` (structure-specific)

```yaml
name: touch_density
purpose: >
  Quantify how frequently price has interacted with the structure's
  zone over its lifetime, as a raw count normalized by time —
  denser interaction is a distinct fact from reaction quality.
applicable_structures: [support, resistance]
required_inputs: [touch_points, structure_age.age_days]
dependencies: [structure_age]
output_type: array
units: touches_per_30_days
normalization: ratio
confidence_method: >
  Low confidence flagged if structure_age.age_days < 14 (density
  meaningless over very short windows).
failure_conditions:
  - "structure_age unavailable"
  - "fewer than 2 touch points"
consumers: [reaction_strength, support_decay]
computation_cost: low
reusability: structure_specific
notes: >
  Output: {raw_touch_count, density_per_30d}.
  Do not bucket into "low/medium/high" — numeric only.
```

### 2.5 `reaction_strength` (structure-specific — dependency root)

```yaml
name: reaction_strength
purpose: >
  For each touch, measure the magnitude of price rejection away from
  the structure, normalized by volatility, so reactions are comparable
  across instruments and volatility regimes.
applicable_structures: [support, resistance]
required_inputs: [touch_points, ohlc_series, kind]
dependencies: [volatility_context, volume_confirmation]
output_type: array
units: unitless (ATR-normalized)
normalization: ratio
confidence_method: >
  confidence = f(bars_available_post_touch, volatility_context.confidence).
  Touches within atr_period bars of the data series end are marked
  low-confidence (reaction may be incomplete).
failure_conditions:
  - "touch point occurs within final atr_period bars of series (reaction incomplete)"
  - "volatility_context missing for touch bar"
consumers: [support_decay, bounce_consistency, rejection_quality]
computation_cost: medium
reusability: structure_specific
notes: >
  Per touch: reaction_strength = |extreme_price_post_touch - touch_price| / ATR_at_touch.
  Direction of "extreme" (post-touch high vs low) resolved from kind +
  touch direction (per existing engine logic), not from zone midpoint.
  Emit full per-touch array, not just an aggregate — chronological
  memory must be preserved per existing architecture principle.
```

### 2.6 `bounce_consistency` (structure-specific)

```yaml
name: bounce_consistency
purpose: >
  Measure statistical dispersion of reaction_strength across all
  touches, distinguishing a structure with uniform reactions from
  one with erratic, unreliable reactions.
applicable_structures: [support, resistance]
required_inputs: [reaction_strength array]
dependencies: [reaction_strength]
output_type: float
units: unitless
normalization: ratio (coefficient of variation)
confidence_method: >
  Requires minimum 3 touches. Below that, dispersion is not
  statistically meaningful — output null.
failure_conditions:
  - "fewer than 3 touches with valid reaction_strength"
consumers: [rejection_quality]
computation_cost: low
reusability: structure_specific
notes: >
  bounce_consistency = 1 / (1 + CV) where CV = stdev(reaction_strength) / mean(reaction_strength).
  Bounded (0,1], higher = more consistent. Formula reviewable in v2 —
  flagged as a candidate for refinement once real distributions are seen.
```

### 2.7 `support_decay` (structure-specific)

```yaml
name: support_decay
purpose: >
  Quantify whether reaction_strength is weakening over successive
  touches (temporal trend), since a structure that held early but is
  weakening now is a distinct fact from average strength.
applicable_structures: [support, resistance]
required_inputs: [reaction_strength array, touch dates]
dependencies: [reaction_strength, structure_age]
output_type: float
units: slope (reaction_strength units per 30 days)
normalization: none (raw regression slope; direction matters, not magnitude alone)
confidence_method: >
  Linear regression R² over (touch_date, reaction_strength) pairs
  reported alongside slope. Requires minimum 3 touches.
failure_conditions:
  - "fewer than 3 touches"
  - "touches not time-ordered (data integrity issue)"
consumers: [decision_agent directly — no further internal dependents in MVP]
computation_cost: low
reusability: structure_specific
notes: >
  Output: {decay_slope, r_squared}. Negative slope = weakening.
  Time-based (per-30-days), not index-based — matches existing
  architecture principle that spacing must be time-based.
```

### 2.8 `rejection_quality` (structure-specific)

```yaml
name: rejection_quality
purpose: >
  Composite factual signal combining reaction magnitude, volume
  confirmation, and consistency for the most recent touch — the
  single most relevant reaction to a structure that is currently live.
applicable_structures: [support, resistance]
required_inputs: [most_recent touch data]
dependencies: [reaction_strength, volume_confirmation, bounce_consistency]
output_type: array
units: composite
normalization: none (component-level normalization already applied upstream)
confidence_method: >
  Inherits minimum confidence of its three dependencies. If any
  dependency is null, rejection_quality is null for that component,
  not silently dropped.
failure_conditions:
  - "any dependency unavailable for most recent touch"
consumers: [decision_agent]
computation_cost: low
reusability: structure_specific
notes: >
  Emit as a vector, NOT a single blended score:
  {latest_reaction_strength, latest_volume_confirmation, bounce_consistency}.
  Do NOT collapse into one number — that blending is exactly the kind
  of interpretive step reserved for the Decision Agent. This is the
  clearest boundary case in this registry; flagged explicitly so the
  coding agent does not "helpfully" aggregate it.
```

### 2.9 `flip_state` (structure-specific — factual log, not inference)

```yaml
name: flip_state
purpose: >
  Record the chronological sequence of kind assignments for a zone,
  since the same price level can act as support then resistance
  ("flip zones"). This is a factual log, not a predictive inference.
applicable_structures: [support, resistance]
required_inputs: [touch_points with kind, chronological order]
dependencies: [none]
output_type: array
units: categorical sequence
normalization: none
confidence_method: not applicable — direct readout of input kind, no inference
failure_conditions:
  - "kind field missing on any touch point (design requires explicit kind — do not infer)"
consumers: [decision_agent]
computation_cost: low
reusability: structure_specific
notes: >
  Output: ordered list of {date, kind}. This metric must NEVER infer
  kind from price action — per architecture principle, kind is always
  Koushik-provided input, never derived. This engine only logs and
  timestamps what was given.
```

---

## 3. Output Contract (Task 1.3)

One JSON object per structure instance:

```json
{
  "structure_id": "string",
  "structure_type": "support | resistance",
  "timeframe": "string",
  "structure_age": { "age_days": 0, "age_bars": 0, "first_touch_date": "", "last_touch_date": "" },
  "touch_density": { "raw_touch_count": 0, "density_per_30d": 0.0 },
  "reaction_strength": [ { "touch_date": "", "value": 0.0, "confidence": "high|low" } ],
  "bounce_consistency": 0.0,
  "support_decay": { "decay_slope": 0.0, "r_squared": 0.0 },
  "rejection_quality": { "latest_reaction_strength": 0.0, "latest_volume_confirmation": 0.0, "bounce_consistency": 0.0 },
  "flip_state": [ { "date": "", "kind": "support|resistance" } ],
  "volatility_context": [ { "bar_date": "", "atr": 0.0, "atr_pct": 0.0, "atr_zscore_63bar": 0.0 } ],
  "volume_confirmation": [ { "touch_date": "", "value": 0.0 } ],
  "warnings": [ "list of any failure_conditions triggered, with which metric" ]
}
```

Rules:
- Any metric that hit a `failure_condition` → its field is `null`, and a corresponding entry goes in `warnings`. Never substitute a default/zero value silently.
- `reaction_strength`, `volatility_context`, `volume_confirmation` are always full arrays (chronological memory preserved), never collapsed to a single aggregate only.
- No field in this contract may contain interpretive labels (no "strong"/"weak"/"reliable" strings anywhere).

---

## 4. Acceptance Criteria

- All 9 metrics implemented per spec above, no scope additions, no omissions.
- Output validates against the JSON contract in Section 3.
- Dependency order respected: 2.1–2.3 computed before any of 2.4–2.9; 2.5 computed before 2.6–2.8.
- No duplicated computation of ATR, volume ratio, or age across metrics — computed once, referenced by dependents.
- Run against ≥3 real S/R structures (your touch-point inputs from Groww) and return raw JSON output for review — do not wire into any downstream/decision logic yet.
- Zero interpretive/categorical strength labels anywhere in output.

## 5. Explicitly Out of Scope This Phase

- Trendline, channel, or any non-S/R structure.
- Any caching/storage mechanism design (your call how to avoid recompute).
- Any decision-agent integration.
- Collapsing `rejection_quality` into a single score (see 2.8 notes — flagged deliberately).

## 6. Completion Definition

Submit: (1) code, (2) sample JSON output for the 3+ test structures, (3) any spec ambiguities you hit while implementing. I review against this spec, run gap analysis, issue v2 registry.