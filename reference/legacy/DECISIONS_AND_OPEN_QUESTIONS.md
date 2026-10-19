# structureEval — Decisions and Open Questions

## Confirmed decisions
- Standalone single-user tool first; agent tool later.
- User supplies structure type and anchors; engine detects touches.
- Automatic discovery of structures is out of scope.
- Horizontal support/resistance uses a level.
- Trendlines require at least two date/price anchors.
- Each line of a parallel channel uses two anchors (four points total).
- Zones have high/low boundaries; support is planned, not assumed complete.
- Candle timeframe and evaluation history are separate, explicit inputs.
- Weekly aggregation changes touch interpretation; do not equate daily and weekly touch counts.
- Merge consecutive lingering contacts into one touch.
- A new touch generally requires exit and re-entry or another explicit separation rule.
- Record objective touch confirmation and raw candle anatomy.
- Keep `structure_id` separate from `evaluation_id`.
- Normalize movement using ATR/ratios, not raw price points.
- Prior implementation used Wilder ATR, default period 14.
- Keep reaction direction separate from breakout direction.
- Metrics should share touch analysis.
- LLM should interpret report values, not recalculate metrics.
- Cross-stock ranking belongs elsewhere.
- EMA/DMA and multi-timeframe blended views are deferred.
- Keep architecture simple; avoid unnecessary frameworks.

## Open decisions
1. Touch tolerance: ATR fraction, percentage, fixed amount, or selectable method?
2. Grouping: how far outside tolerance and for how long before re-entry counts as a new touch?
3. Representative touch candle: first, closest approach, maximum penetration, or another rule?
4. Confirmation taxonomy: wick, body overlap, close crossing, zone overlap—what is factual annotation vs confirmation grade?
5. For support/resistance, how should structure type affect expected break direction?
6. For trendlines/channels, derive breakout direction from which side of projected geometry price crosses.
7. Channel: upper/lower boundary assignment and handling candles inside the channel.
8. Zone: boundary contact versus any overlap; partial overlap versus full containment.
9. Reaction window: fixed bars, event-based stop, or metric-specific?
10. Return-to-structure tolerance and time window?
11. Breakout confirmation: wick, close, multiple closes, or follow-through?
12. False breakout: return window and evidence threshold?
13. Retest: definition and held/failed criteria?
14. Follow-through: window, normalization, stop condition?
15. Confidence formula and minimum evidence?
16. ATR warm-up/history minimum and behavior when unavailable?
17. Timestamp/timezone/session rules and supported Yahoo intervals?
18. Score range/units for each metric (0–1, 0–100, or raw normalized value)?
19. How to summarize conflicting signals without one opaque score?
20. Supported data periods/intervals should be verified against the current ingestion implementation.

## Restart checklist
- [ ] Inspect current repository; do not assume old files remain.
- [ ] Read the restart context and metric catalog.
- [ ] Verify existing formulas before reusing them.
- [ ] Implement anchor-based geometry and automatic touch detection.
- [ ] Define/test touch grouping before trusting touch counts.
- [ ] Compute shared TouchAnalysis once per evaluation.
- [ ] Validate metrics on hand-checked charts.
- [ ] Include scenarios: multiple touches, no reaction, strong reaction (>2 ATR), false breakout, trendline, zone.
- [ ] Build minimal API/UI and JSON report.
- [ ] Share real inputs/results with master agent for metric gap analysis.
