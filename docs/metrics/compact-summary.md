# Compact structure summary methods

Status: implemented; deterministic smoke check passed 2026-11-07.
Owner: `src/market_structure_evidence_engine/summary.py`.

- **Latest zone and width/ATR:** baseline's last available zone; ATR is Wilder
  ATR from the candle before the reference candle. Width/ATR is full zone width
  divided by that ATR. It measures tolerance scale, not anchor validity.
- **Episode and intersecting-bar counts:** use `sr-interaction-episode-v1`.
  Approach-side counts include only episodes with an observable prior close
  outside the current zone.
- **Median episode gap:** median elapsed seconds between episode start times;
  null with fewer than two episodes. Sessions, missing bars and market closures
  affect elapsed time.
- **Outside closes:** count available zone observations closing above or below
  the zone. This is not breakout confirmation or persistence.
- **ATR percent:** prior-bar Wilder ATR divided by latest completed close,
  times 100.
- **20-bar return:** latest close / close 20 bars earlier - 1, times 100;
  null until 21 analysis bars exist.
- **Volume vs prior mean:** latest volume / arithmetic mean of up to 20
  immediately preceding analysis bars. Null without a nonzero baseline; this is
  activity, not liquidity.
- **Candle anatomy:** body, range, wicks, ratios and close location use
  `candle-morphology-v1`. Interaction medians include each candle whose range
  intersects the baseline zone. Undefined zero-range ratios are excluded from
  medians and remain null in the latest candle object.

All aggregates use the supplied analysis window except optional warm-up data for
ATR. They are descriptive, depend on user geometry/data, and have no predictive
validation. No aggregate is a score.
