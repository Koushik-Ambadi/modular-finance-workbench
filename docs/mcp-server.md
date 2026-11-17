# Market-structure MCP tool contract

Status: expanded multi-structure MCP adapter supporting horizontal zones, trendlines, parallel channels, regression channels, and price zones, with batch evaluation, proximity sorting, and confluence clustering. Exposed via stdio, local Streamable HTTP (`127.0.0.1:8765/mcp`), and reverse proxy gateway at `/finance/mcp`.
Created: 2026-11-07
Updated: 2026-11-16
Update trigger: tool inputs, output schema, transport, or analysis behavior changes.
Source of truth for: MCP boundary, tool signatures, and compact response shape.
Does not own: metric formulas (see `metrics/structure-evidence-catalog.md`) or transport internals.

## Available Tools

The MCP server exposes two purpose-named tools conforming to PRJ-001 and PRJ-008:

### 1. `evaluate_market_structure`
Evaluates a single market structure against caller-supplied OHLCV bars.

**Arguments:**
- `symbol` (str, required): Instrument symbol (e.g. `"NIFTY"`, `"AAPL"`).
- `timeframe` (str, required): Candle timeframe (e.g. `"1h"`, `"1d"`).
- `bars` (list[dict], required): Sequence of timestamped OHLCV candles (`timestamp`, `open`, `high`, `low`, `close`, `volume`).
- `structure_type` (str, default `"horizontal"`): One of `"horizontal"`, `"trendline"`, `"parallel_channel"`, `"regression_channel"`, `"zone"`.
- `direction` (str, default `"support"`): `"support"`, `"resistance"`, or `"two_way"`.
- `structure_id` (str, default `"structure-1"`): Unique identifier.
- `anchor_price` (float, default `0.0`): Price level for horizontal structures.
- `point_a` (dict, optional): Anchor point A for trendlines/channels (`{"timestamp": "...", "price": float}`).
- `point_b` (dict, optional): Anchor point B for trendlines/channels (`{"timestamp": "...", "price": float}`).
- `channel_width` (float, optional): Fixed distance between rails for parallel channels.
- `opposite_point` (dict, optional): Anchor point on opposite rail for parallel channels.
- `price_low` (float, optional): Lower price boundary for price zones.
- `price_high` (float, optional): Upper price boundary for price zones.
- `regression_lookback` (int, default `50`): Lookback bar count for linear regression channel.
- `regression_band_mult` (float, default `2.0`): Standard deviation multiplier for regression channel bands.
- `atr_period` (int, default `14`): Period for Wilder ATR.
- `zone_multiplier` (float, default `0.5`): ATR multiplier for dynamic boundary tolerance.

### 2. `evaluate_structures`
Batch-evaluates a list of mixed structures against caller-supplied OHLCV bars in a single call, returning individual evaluations plus cross-structure proximity sorting and confluence clustering.

**Arguments:**
- `symbol` (str, required): Instrument symbol.
- `timeframe` (str, required): Candle timeframe.
- `structures` (list[dict], required): List of structure definitions (each specifying `id`, `type`, `direction`, and relevant geometry parameters).
- `bars` (list[dict], required): Sequence of timestamped OHLCV candles.
- `atr_period` (int, default `14`): Period for Wilder ATR.
- `zone_multiplier` (float, default `0.5`): ATR multiplier for dynamic tolerance.

## Compact Response Shapes

### Single Structure Evaluation (`evaluate_market_structure`)
Returns one compact nested dictionary with cleanly grouped observational evidence:

```json
{
  "symbol": "NIFTY",
  "timeframe": "1h",
  "window": {"from": "2026-01-01T09:30:00+00:00", "to": "2026-01-02T15:30:00+00:00"},
  "reference": {"price": 24500.0, "timestamp": "2026-01-02T15:30:00+00:00", "atr": 120.0, "atr_percent": 0.49},
  "structure": {
    "id": "h-sup",
    "type": "horizontal",
    "side": "support",
    "zone": {"lower": 24340.0, "upper": 24460.0, "width": 120.0, "width_atr": 1.0, "atr": 120.0}
  },
  "proximity": {
    "reference_price": 24500.0,
    "structure_level": 24400.0,
    "distance": 100.0,
    "distance_percent": 0.41,
    "distance_atr": 0.83,
    "position": "above"
  },
  "interactions_summary": {
    "touch_count": 4,
    "episode_count": 3,
    "touches_from_above": 4,
    "touches_from_below": 0,
    "last_touch_timestamp": "2026-01-02T11:30:00+00:00",
    "bars_since_last_touch": 4,
    "touches_last_20_bars": 3,
    "median_gap_bars": 6.0
  },
  "rejection_and_bounce": {
    "median_rejection_wick_ratio": 0.62,
    "latest_rejection_wick_ratio": 0.71,
    "hold_rate": 1.0,
    "forward_reactions": {
      "horizon_1_bar_median_return_percent": 0.45,
      "horizon_3_bar_median_return_percent": 1.20,
      "horizon_5_bar_median_return_percent": 1.85,
      "horizon_1_bar_median_atr": 0.92,
      "horizon_3_bar_median_atr": 2.45,
      "horizon_5_bar_median_atr": 3.77,
      "favorable_bounce_ratio": 1.0
    }
  },
  "penetration_and_break": {
    "wick_penetration_count": 1,
    "close_breach_count": 0,
    "max_consecutive_breaches": 0,
    "current_consecutive_breaches": 0,
    "false_breakout_count": 0
  },
  "volume_and_activity": {
    "median_volume_ratio_at_touch": 1.65,
    "median_volume_ratio_at_breach": null,
    "latest_bar_volume_ratio": 0.95
  },
  "trajectory": {
    "sample_count": 4,
    "recent_touches_evaluated": 2,
    "reaction_return_delta": 0.35,
    "rejection_wick_delta": 0.15,
    "test_gap_delta": 2.0,
    "penetration_depth_delta": -12.0,
    "status": "active_trajectory"
  },
  "methods": [
    "sr-zone-atr-wilder-v1",
    "sr-interaction-episode-v1",
    "candle-morphology-v1",
    "multi-geometry-evidence-v1",
    "reaction-excursion-v1",
    "trajectory-evidence-v1",
    "compact-structure-summary-v2"
  ],
  "limitations": [
    "Observations are strictly descriptive facts and do not constitute trading signals or buy/sell decisions.",
    "Forward reaction excursions near the end of the OHLCV sequence are censored.",
    "Volume comparisons use a trailing 20-bar baseline and reflect activity, not full order book liquidity."
  ]
}
```

### Multi-Structure Evaluation (`evaluate_structures`)
Returns a unified overview of all structures along with proximity sorting and confluence clusters:

```json
{
  "symbol": "NIFTY",
  "timeframe": "1h",
  "window": {"from": "...", "to": "..."},
  "reference": {"price": 24500.0, "timestamp": "...", "atr": 120.0},
  "structures_count": 3,
  "structures": [...],
  "confluence_clusters": [
    {
      "cluster_id": "confluence-01",
      "min_price": 24380.0,
      "max_price": 24420.0,
      "mean_price": 24400.0,
      "structures": ["h-sup", "z-sup"],
      "structure_count": 2,
      "distance_from_current": 100.0,
      "distance_atr": 0.83
    }
  ],
  "nearest_support": {
    "structure_id": "h-sup",
    "structure_type": "horizontal",
    "direction": "support",
    "level": 24400.0,
    "distance": 100.0,
    "distance_percent": 0.41,
    "distance_atr": 0.83
  },
  "nearest_resistance": {
    "structure_id": "h-res",
    "structure_type": "horizontal",
    "direction": "resistance",
    "level": 24800.0,
    "distance": 300.0,
    "distance_percent": 1.22,
    "distance_atr": 2.50
  },
  "methods": [
    "sr-zone-atr-wilder-v1",
    "multi-geometry-evidence-v1",
    "reaction-excursion-v1",
    "trajectory-evidence-v1",
    "cross-structure-confluence-v1"
  ],
  "limitations": [...]
}
```

### Tool 3: audit_trade_entry

Audits a specific entry execution against historical bar context, structural levels, and journal premises.

```json
{
  "symbol": "NIFTY",
  "entry_date": "2026-01-02",
  "entry_price": 24500.0,
  "reference_close": 24490.0,
  "entry_day_range": {"open": 24420.0, "high": 24530.0, "low": 24410.0, "close": 24490.0, "volume": 1250000.0},
  "entry_efficiency_percentile": 75.0,
  "diagnostics": {
    "range_positions": {"20": 62.5, "60": 78.4, "252": 71.0},
    "range_position_60d_percent": 78.4,
    "range_position_252d_percent": 71.0,
    "sma_values": {"20": 24350.0, "50": 24100.0, "200": 23500.0},
    "sma_distances_percent": {"20": 0.62, "50": 1.66, "200": 4.26},
    "trend_alignment": "bullish_stacked",
    "momentum_percent": {"5": 1.25, "20": 3.80, "60": 8.50},
    "intrabar_close_location": 0.67,
    "lower_wick_ratio": 0.25,
    "upper_wick_ratio": 0.33,
    "volume_ratio_vs_baseline": 1.15,
    "threshold_exceedances": {
      "range_above_upper_threshold": false,
      "range_below_lower_threshold": false,
      "momentum_negative_20d": false,
      "rejection_wick_exceeds_threshold": false,
      "volume_exceeds_baseline_threshold": false,
      "within_structure_proximity": true
    }
  },
  "stated_reason": "testing support",
  "premise_verification": {
    "support_claim": {"stated_concept": "support", "distance_to_level": 100.0, "rejection_wick_ratio": 0.25}
  },
  "factual_observations": [
    "Range position: Entry price 24500.00 was at 78.4% of the 60-bar range.",
    "52-week position: Entry was at 71.0% of the 252-bar range.",
    "Momentum: 20-bar return was +3.8%; 5-bar return was +1.2%.",
    "Execution fill: Price was at 75.0% of entry day range (Low: 24410.00, High: 24530.00).",
    "Candle anatomy: Close location was 66.7%; lower wick ratio 0.25; upper wick ratio 0.33.",
    "Volume activity: Entry bar volume was 1.15x trailing baseline.",
    "Trend posture: Moving average alignment was 'bullish_stacked' (vs 20 SMA: +0.6%)."
  ]
}
```

All window periods (`range_windows`, `momentum_windows`, `sma_periods`) and threshold boundaries (`upper_range_threshold`, `lower_range_threshold`, etc.) are configurable parameters.

## Transport & Gateway Connectivity

1. **Stdio**: Direct subprocess launch by local MCP hosts (e.g. Claude Desktop, IDE sidecars).
2. **Local Streamable HTTP**: Loopback listener on `http://127.0.0.1:8765/mcp`.
3. **Reverse Proxy Gateway**: Exposed through PersonalAssistant's unified edge gateway on `port 8766` at `/finance/mcp` and via public Ngrok URL (`https://helical-oleta-disjointed.ngrok-free.dev/finance/mcp`).
   - Requires Bearer token authentication matching `MCP_OWNER_PASSWORD`.
   - Rate-limited and audited by `MCPAudit` and `BudgetMiddleware`.
