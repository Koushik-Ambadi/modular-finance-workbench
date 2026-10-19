# structureEval — Metric Catalog

Metric formulas were not fully specified in the discussion. The list below captures their intended meaning and previously reported behavior. Verify old code and validate on real charts before treating formulas as final.

| Metric | Intended meaning | Previously reported inputs/evidence | Previously reported outputs | Known caveat |
|---|---|---|---|---|
| `volatility_context` | Recent volatility environment | Wilder ATR, default period 14 | ATR-related value, confidence, summary, details | Relative baseline not finalized |
| `reaction_strength` | Distance/speed of move away after touch | Reaction distance, ATR multiple, bars to peak | Average ATR reaction, reactions per touch, strongest/weakest, average bars | Window and return/break behavior need refinement |
| `touch_quality` | Quality of individual structure contacts | Confirmation, wick/body anatomy, break/respect outcome | Average and individual touch scores | Weights/thresholds not finalized |
| `respect_count` | Count/ratio of valid touches that did not break structure | Confirmed/valid touch and no break | Total respects, total touches, respect ratio, respected indices | Initial definition is simplistic |
| `rejection_strength` | Strength of rejection away from structure | ATR reaction multiple, bars to peak, touch quality, respect outcome | Average, strongest, weakest, individual scores | Formula/direction semantics need validation |
| `breakout_strength` | Strength of structure breaks | Breakout ATR multiple, follow-through, speed/direction | Average strength, count, strongest, individual scores | Confirmation, false break, retest, window incomplete |

## Shared normalization
- Wilder ATR; configurable period, previously default 14.
- Normalize price movement as `price_move / ATR` when ATR is valid.
- Keep raw price movement as evidence where useful.
- Use ratios for counts and candle anatomy.
- ATR is timeframe-dependent.
- Do not compare raw price points across instruments as if comparable.

## Shared touch evidence
- timestamp/index
- candle range/body relation to structure
- wick/body/close confirmation (taxonomy needs final decision)
- wick/body measurements and ratios
- grouped candle timestamps/count
- structure value at touch

## Shared reaction evidence
- reaction direction
- reaction distance and ATR multiple
- bars to peak
- return-to-structure flag
- break flag and breakout direction
- maximum favorable/adverse move
- future: follow-through, false-breakout, retest

## Candidate future metrics/features—not confirmed implemented
- false breakout
- follow-through
- retest quality/hold
- recovery strength
- reliability/consistency across touch outcomes
- zone interaction metrics
- trendline/channel-specific evaluation
- structure age/time span context
- multi-timeframe blended views (deferred)
- cross-sectional stock ranking (separate module)

## Metric design rules
1. Prefer ATR-relative movement/ratios to raw points.
2. Keep touch count, respect ratio, reaction magnitude, reaction speed, and breakout outcomes distinct initially.
3. Define event windows and stop conditions explicitly.
4. A wick crossing is not automatically a confirmed breakout.
5. Separate reaction direction from breakout direction.
6. Return enough evidence for an LLM to explain a metric without recomputing it.
7. Confidence should reflect evidence sufficiency/quality, not duplicate the metric score. Exact formula remains open.
8. Record thresholds/weights as explicit decisions and validate them; do not invent hidden constants.
