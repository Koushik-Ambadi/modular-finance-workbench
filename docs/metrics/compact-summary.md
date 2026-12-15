# Compact structure summary methods

Status: implemented (`compact-structure-summary-v3`); verified 2026-12-01.
Owner: `src/market_structure_evidence_engine/summary.py`.

- **Detail levels (`compact`, `standard`, `full`) & `legacy_compat`**:
  - `detail_level="compact"` (default on unified MCP tools) omits duplicated scalar aliases, omits `observations` legacy blocks unless `legacy_compat=True`, and emits `bar_context` once at top-level in multi-structure outputs (`summarize_multi`) instead of repeating diagnostics per structure.
  - `detail_level="compact"` omits static boilerplate `limitations` unless a runtime condition triggers (e.g. `ATR is null due to insufficient bars or zero intrabar range`).
- **Latest zone and width/ATR:** baseline's last available zone; ATR is Wilder ATR from the candle before the reference candle. Width/ATR is full zone width divided by that ATR. It measures tolerance scale, not anchor validity.
- **Episode and intersecting-bar counts:** use `sr-interaction-episode-v1`. Approach-side counts include only episodes with an observable prior close outside the current zone.
- **Median episode gap:** median elapsed bars (`median_gap_bars`) and seconds (in legacy mode) between touch episodes; `null` with fewer than two episodes.
- **Rejection, hold, and multi-horizon reactions (`reaction-excursion-v2`):**
  - `hold_rate`: `(touch_count - close_breaches) / touch_count`.
  - `rejection_rate`: fraction of touches with `rejection_wick_ratio >= wick_threshold` and non-breach close.
  - `gt_zero_reaction_ratio_3b`: fraction of uncensored touches with 3-bar directional return `> 0` (replaces legacy `favorable_bounce_ratio` per `PRJ-001`).
  - `multi_horizon_bounce_rate`: per-horizon (`[1, 3, 5, 10, 20]` default) fraction of uncensored touches whose directional excursion is `>= min_atr_mult * ATR_{i-1}`.
  - `breach_follow_through_rate`: `1 - (false_breakout_count / close_breach_count)`.
- **Volume vs prior mean:** latest volume / arithmetic mean of up to 20 immediately preceding analysis bars (`[-baseline-1:-1]`, strictly excluding latest bar). `null` without a nonzero baseline; this is activity, not liquidity.
- **Candle anatomy:** body, range, wicks, ratios and close location use `candle-morphology-v1` / `candle-anatomy-v2`. Undefined zero-range ratios remain `null`.

All aggregates use the supplied analysis window except optional warm-up data for ATR. They are descriptive, depend on user geometry/data, and have no predictive validation. No aggregate is a score or trade decision.
