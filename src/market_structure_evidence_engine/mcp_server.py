"""MCP adapter and broadcast interface for the pure market-structure evidence core.

Broadcasts:
- Purpose-named tools: `evaluate_market_structure`, `evaluate_structures`.
- Instructions & decision guidance for consuming LLMs.
- Methodology resources (`methodology://metrics-catalog`, `methodology://assumptions-and-limitations`).
- Interactive prompts (`evaluate_structure_evidence`, `critique_trade_decision`).
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .calculations import (
    analyze_macro_cycle_and_swings,
    compute_range_extrema_and_diagnostics,
    evaluate_breakout_profile_for_levels,
)
from .evaluation import analyze, analyze_multi, audit_entry
from .models import (
    AnalysisRequest,
    DiagnosticConfig,
    HorizontalStructure,
    OHLCVBar,
    ParallelChannelStructure,
    RegressionChannelStructure,
    StructureDefinition,
    StructureDirection,
    TrendlinePoint,
    TrendlineStructure,
    ZoneConfiguration,
    ZoneStructure,
)
from .summary import summarize, summarize_entry_audit, summarize_multi

SERVER_INSTRUCTIONS = """You are connected to the Market Structure Evidence Engine (Modular Finance Workbench).

ROLE & PHILOSOPHY:
This engine computes deterministic, objective mathematical evidence and observational metrics
regarding price interaction with user-supplied market structures.
In accordance with PRJ-001:
- The engine NEVER makes trade decisions, generates buy/sell signals, or issues qualitative 'good/bad' labels.
- It measures raw price behavior (touches, wicks, forward reaction velocity, volume expansion, breaches, trajectory).
- All lookback windows, moving average periods, momentum intervals, and evaluation thresholds are fully parameterized and configurable.
- The engine outputs strictly verified mathematical facts and data without moralizing, prescriptive rules, or arbitrary heuristics.
- You (the decision-making model or human) synthesize this evidence with macro, valuation, and risk context.

AVAILABLE TOOLS:
1. evaluate_market_structure:
   Evaluates a single structure (horizontal S/R, trendline, parallel channel, regression channel, or price zone)
   against OHLCV candles.
2. evaluate_structures:
   Batch-evaluates a list of mixed structures, returning per-structure evidence, proximity sorting,
   and confluence clusters (overlapping structures within 0.5 ATR).
3. audit_trade_entry:
   Audits a trade entry against historical bars and structure context. Evaluates configurable range percentiles
   (e.g. 20, 60, 252 bars), moving average posture (e.g. 20, 50, 200), momentum velocity across configurable windows,
   entry candle anatomy, volume activity, and tests against user-configured threshold boundaries.
4. record_system_feedback:
   Records structured feedback, UI/backend bug reports, feature extensions, strategy hypotheses, and future version plans
   from connected endpoints, user sessions, and model audits.
5. get_system_feedback_summary:
   Retrieves consolidated feedback, active bug reports, feature backlog, and version roadmap summaries.
6. get_portfolio_position_context:
   Directly inspects open lots, blended cost basis, total invested cost, unrealized PnL, lot-level buy dates, and user thesis notes
   for a specific symbol across user portfolios.
7. get_range_extrema_diagnostics:
   Automates 52-week High/Low, All-Time High/Low, exact historical dates of occurrence, moving average postures (20, 50, 200 SMA),
   Wilder ATR, and volume expansion ratios.
8. evaluate_breakout_profile:
   One-click structural evaluator for candidate breakout levels/supply zones, measuring consecutive closes, rejection wicks,
   and volume expansion.
9. audit_lot_entry:
   Audits a recorded buy entry directly from the database by lot_id or symbol/date/price against historical range percentiles and market premise.
10. analyze_macro_cycle:
   Multi-year secular cycle analyzer computing calendar-year extrema, swing high/low sequences (HH, LH, HL, LL), cycle drawdowns, and optional ETF scale factors.
11. create_investment_alert / evaluate_investment_alerts:
   Automated alert and action-trigger engine with declarative conditions (price levels, trailing stop, ATR bands) and multi-level severity.


OBSERVATION GROUPS & INTERPRETATION:
- proximity:
  * distance / distance_percent: Difference between latest close and structure level.
  * distance_atr: Volatility-normalized distance ((Close - Level) / ATR). Values within [-0.5, 0.5] indicate price is currently testing the structure zone.
  * position: 'above', 'below', or 'inside' the structure zone.
- interactions_summary:
  * touch_count: Total bars whose high-low range intersected the structure boundary.
  * bars_since_last_touch: Recency of the last test. 0 means current bar is actively interacting.
  * touches_last_20_bars: Recent interaction density.
  * median_gap_bars: Typical spacing between test episodes.
- rejection_and_bounce:
  * median_rejection_wick_ratio / latest_rejection_wick_ratio: Ratio of defensive wick to total candle range (lower wick for support tests, upper wick for resistance tests). High ratios (>0.40) indicate active price rejection at the boundary.
  * hold_rate: Fraction of touches that did not breach the boundary on close.
  * forward_reactions (1, 3, 5 bars): Median directional percentage return and ATR-normalized excursion after touches. Positive values confirm bounce away from structure; negative values confirm penetration. Pre-event ATR is strictly used to eliminate look-ahead bias.
  * favorable_bounce_ratio: Percentage of touches resulting in a positive 3-bar forward reaction.
- penetration_and_break:
  * wick_penetration_count: Tests where high/low probed through boundary but close remained contained.
  * close_breach_count: Bars that closed beyond the structure boundary.
  * current_consecutive_breaches: Active run of closes beyond structure.
  * false_breakout_count: Instances where price closed beyond structure but returned within 1-3 bars.
- volume_and_activity:
  * median_volume_ratio_at_touch: Volume on touch bars vs. trailing 20-bar SMA baseline volume.
  * median_volume_ratio_at_breach: Volume on breach bars vs. trailing baseline (>1.5 indicates volume-supported breakdown/out; <1.0 indicates low-volume drift).
- trajectory (Strengthening vs. Weakening Facts):
  * Compares recent touches against historical touches.
  * reaction_return_delta: Positive = recent bounces are producing larger moves; negative = bounce velocity is decaying.
  * rejection_wick_delta: Positive = rejection defense wicks are expanding; negative = rejection defense is shrinking.
  * penetration_depth_delta: Positive = price is probing deeper into structure on recent tests.
  * test_gap_delta: Negative = tests are happening closer together in time (accelerating test frequency).

RESOURCES:
Read 'methodology://metrics-catalog' and 'methodology://assumptions-and-limitations' for full mathematical definitions.
"""


@dataclass(frozen=True, slots=True)
class ServerConfig:
    """Network and transport settings for the thin MCP adapter."""

    transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8765


def get_server_config(environ: Mapping[str, str] | None = None) -> ServerConfig:
    """Read and validate runtime settings without mutating process state."""
    values = os.environ if environ is None else environ
    transport = values.get("MSEE_TRANSPORT", "stdio").strip().lower()
    if transport not in {"stdio", "streamable-http"}:
        raise ValueError("MSEE_TRANSPORT must be 'stdio' or 'streamable-http'")

    host = values.get("MSEE_HOST", "127.0.0.1").strip()
    if not host:
        raise ValueError("MSEE_HOST must not be empty")

    try:
        port = int(values.get("MSEE_PORT", "8765"))
    except ValueError as exc:
        raise ValueError("MSEE_PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise ValueError("MSEE_PORT must be between 1 and 65535")

    return ServerConfig(transport=transport, host=host, port=port)


def _parse_bars(bars: list[dict[str, Any]]) -> tuple[OHLCVBar, ...]:
    parsed: list[OHLCVBar] = []
    for row in bars:
        ts_raw = str(row["timestamp"])
        dt = datetime.fromisoformat(ts_raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        parsed.append(
            OHLCVBar(
                timestamp=dt,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row.get("volume", 0)),
            )
        )
    return tuple(parsed)


def _parse_point(point_dict: dict[str, Any]) -> TrendlinePoint:
    dt = datetime.fromisoformat(str(point_dict["timestamp"]))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    p = float(point_dict["price"])
    bar_idx = int(point_dict["bar_index"]) if "bar_index" in point_dict and point_dict["bar_index"] is not None else None
    return TrendlinePoint(timestamp=dt, price=p, bar_index=bar_idx)


def _parse_structure_dict(
    s_dict: dict[str, Any], default_id: str = "structure-1"
) -> StructureDefinition:
    s_id = str(s_dict.get("id") or s_dict.get("structure_id") or default_id)
    raw_type = str(s_dict.get("type") or s_dict.get("structure_type") or "horizontal").strip().lower()
    raw_dir = str(s_dict.get("direction") or s_dict.get("side") or "support").strip().lower()

    if raw_dir in {"sup", "support"}:
        direction = StructureDirection.SUPPORT
    elif raw_dir in {"res", "resistance"}:
        direction = StructureDirection.RESISTANCE
    else:
        direction = StructureDirection.TWO_WAY

    if raw_type in {"trendline", "trend_line", "line"}:
        pt_a = _parse_point(s_dict["point_a"])
        pt_b = _parse_point(s_dict["point_b"])
        return TrendlineStructure(
            structure_id=s_id,
            direction=direction,
            point_a=pt_a,
            point_b=pt_b,
            extend_forward=bool(s_dict.get("extend_forward", True)),
        )
    elif raw_type in {"parallel_channel", "channel"}:
        base_a = _parse_point(s_dict.get("base_point_a") or s_dict["point_a"])
        base_b = _parse_point(s_dict.get("base_point_b") or s_dict["point_b"])
        opp = _parse_point(s_dict["opposite_point"]) if "opposite_point" in s_dict and s_dict["opposite_point"] else None
        width = float(s_dict["channel_width"]) if "channel_width" in s_dict and s_dict["channel_width"] is not None else None
        return ParallelChannelStructure(
            structure_id=s_id,
            base_point_a=base_a,
            base_point_b=base_b,
            channel_width=width,
            opposite_point=opp,
            direction=direction,
            extend_forward=bool(s_dict.get("extend_forward", True)),
        )
    elif raw_type in {"regression_channel", "regression"}:
        lookback = int(s_dict.get("lookback_bars") or s_dict.get("regression_lookback") or 50)
        mult = float(s_dict.get("band_multiplier") or s_dict.get("regression_band_mult") or 2.0)
        fit_start = (
            datetime.fromisoformat(str(s_dict["fit_start_timestamp"]))
            if s_dict.get("fit_start_timestamp")
            else None
        )
        if fit_start and fit_start.tzinfo is None:
            fit_start = fit_start.replace(tzinfo=timezone.utc)
        fit_end = (
            datetime.fromisoformat(str(s_dict["fit_end_timestamp"]))
            if s_dict.get("fit_end_timestamp")
            else None
        )
        if fit_end and fit_end.tzinfo is None:
            fit_end = fit_end.replace(tzinfo=timezone.utc)
        return RegressionChannelStructure(
            structure_id=s_id,
            lookback_bars=lookback,
            band_multiplier=mult,
            fit_start_timestamp=fit_start,
            fit_end_timestamp=fit_end,
            direction=direction,
        )
    elif raw_type in {"zone", "price_zone", "band"}:
        p_low = float(s_dict.get("price_low") or s_dict.get("low") or 0.0)
        p_high = float(s_dict.get("price_high") or s_dict.get("high") or 0.0)
        anchor_ts = (
            datetime.fromisoformat(str(s_dict["anchor_timestamp"]))
            if s_dict.get("anchor_timestamp")
            else None
        )
        if anchor_ts and anchor_ts.tzinfo is None:
            anchor_ts = anchor_ts.replace(tzinfo=timezone.utc)
        return ZoneStructure(
            structure_id=s_id,
            direction=direction,
            price_low=p_low,
            price_high=p_high,
            anchor_timestamp=anchor_ts,
        )
    else:  # horizontal
        anchor = float(s_dict.get("anchor_price") or s_dict.get("price") or 0.0)
        anchor_ts = (
            datetime.fromisoformat(str(s_dict["anchor_timestamp"]))
            if s_dict.get("anchor_timestamp")
            else None
        )
        if anchor_ts and anchor_ts.tzinfo is None:
            anchor_ts = anchor_ts.replace(tzinfo=timezone.utc)
        return HorizontalStructure(
            structure_id=s_id,
            direction=direction,
            anchor_price=anchor,
            anchor_timestamp=anchor_ts,
        )


def create_server(config: ServerConfig | None = None) -> Any:
    """Create the MCP server; requires the optional ``mcp`` dependency."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "Install the 'mcp' optional dependency to run the MCP server"
        ) from exc

    runtime = config or ServerConfig()
    server = FastMCP(
        "modular-finance-market-structure",
        instructions=SERVER_INSTRUCTIONS,
        host=runtime.host,
        port=runtime.port,
        stateless_http=True,
        json_response=True,
    )

    # 1. MCP Resources
    @server.resource("methodology://metrics-catalog")
    def get_metrics_catalog() -> str:
        """Complete methodology records for all emitted observational metrics."""
        return """# Market Structure Evidence Engine — Metrics Catalog

## 1. Proximity Metrics
- `distance`: `Price_ref - Level_struct` (in price currency).
- `distance_percent`: `(Price_ref - Level_struct) / Price_ref * 100`.
- `distance_atr`: `(Price_ref - Level_struct) / ATR_current`.
- `position`: `'above'` if close > upper_bound, `'below'` if close < lower_bound, else `'inside'`.

## 2. Interaction Metrics
- `touch_count`: Count of completed candles where `high >= lower_bound` and `low <= upper_bound`.
- `episode_count`: Consecutive blocks of intersecting bars collapsed into continuous episodes.
- `bars_since_last_touch`: Number of elapsed bars since the latest touch event.
- `touches_last_20_bars`: Number of touches in the trailing 20 completed candles.
- `median_gap_bars`: Median number of non-interacting bars between touch episodes.

## 3. Rejection & Reaction Metrics
- `rejection_wick_ratio`:
  - For Support: `(min(Open, Close) - Low) / (High - Low)`. Measures buyer defense.
  - For Resistance: `(High - max(Open, Close)) / (High - Low)`. Measures seller defense.
- `hold_rate`: `(touch_count - close_breaches) / touch_count`.
- `forward_reactions` (1, 3, 5 bars):
  - Return %: `(Close_{i+h} - Close_i) / Close_i * 100` (directional: positive = bounce away).
  - ATR Excursion: `(Close_{i+h} - Close_i) / ATR_{i-1}` (normalized by strictly pre-event ATR).
  - `favorable_bounce_ratio`: Fraction of touches resulting in positive 3-bar directional move.

## 4. Penetration & Breakout Metrics
- `wick_penetration_count`: Bar range crossed boundary, but candle closed contained.
- `close_breach_count`: Bar closed beyond structure boundary.
- `current_consecutive_breaches`: Run of closes beyond boundary ending at latest bar.
- `false_breakout_count`: Closes beyond boundary that returned across boundary within 1-3 bars.

## 5. Trajectory Strengthening vs Weakening Deltas
- Compares recent touches (last min(3, M//2)) against historical touches (earlier).
- `reaction_return_delta`: Recent 3-bar median return minus historical median return.
- `rejection_wick_delta`: Recent median rejection wick ratio minus historical median.
- `penetration_depth_delta`: Recent median penetration depth minus historical median.
- `test_gap_delta`: Recent median interval minus historical median interval.

## 6. Structural Diagnostics & Parametric Threshold Checks
All lookback windows, moving average periods, and threshold levels are fully configurable by the caller.
- `range_positions`: Dict mapping configured lookback windows (e.g. 20, 60, 252 bars) to exact price range percentile [0% = low, 100% = high].
- `sma_values` & `sma_distances_percent`: Moving average prices and percentage distance for each configured period.
- `trend_alignment`: Moving average stack ordering (e.g. 'bullish_stacked', 'bearish_stacked', 'pullback_above_200_sma', 'rally_below_200_sma').
- `momentum_percent`: Directional percentage rate of change over configured momentum windows (e.g. 5, 20, 60 bars).
- `intrabar_close_location`: Location of bar close within high-low range [0.0 = low of bar, 1.0 = high of bar].
- `lower_wick_ratio` & `upper_wick_ratio`: Relative size of wicks to total bar range.
- `volume_ratio_vs_baseline`: Volume on evaluation bar divided by average of trailing baseline window.
- `threshold_exceedances`: Boolean evaluation of caller-configured thresholds:
  * `range_above_upper_threshold`: True if range percentile >= caller's upper threshold.
  * `range_below_lower_threshold`: True if range percentile <= caller's lower threshold.
  * `momentum_negative_20d`: True if momentum is below negative threshold.
  * `rejection_wick_exceeds_threshold`: True if defense wick >= caller's wick threshold.
  * `volume_exceeds_baseline_threshold`: True if volume ratio >= caller's expansion threshold.
  * `within_structure_proximity`: True if distance to structure in ATR <= caller's proximity threshold.
"""

    @server.resource("methodology://assumptions-and-limitations")
    def get_assumptions_and_limitations() -> str:
        """Core assumptions, boundary conditions, and interpretation limitations."""
        return """# Assumptions & Limitations

1. NO TRADE DECISIONS:
   The engine does not recommend trades, score structures as 'good' or 'bad', or make buy/sell decisions.
   Downstream systems or human operators must combine this evidence with broader context.

2. ZERO LOOK-AHEAD BIAS:
   All forward excursions and ATR normalizations strictly use the pre-event ATR (ATR_{i-1}).
   The current bar's ATR or future volatility is never used to normalize past reactions.

3. CENSORED FORWARD HORIZONS:
   Interactions occurring within the final H bars of the input series have incomplete forward horizons.
   These are recorded as null/censored, NOT as zero-return failures.

4. COMPLETED BARS ONLY:
   Callers must supply completed bars. The engine assumes bar close is immutable.

5. VOLUME IS ACTIVITY, NOT LIQUIDITY:
   Volume comparisons use a trailing 20-bar SMA. This measures activity relative to recent history,
   not depth of book or order-book liquidity.

6. MANUAL GEOMETRY ENCODING:
   Geometry anchors encode the user's manual selection. The engine measures interaction with
   supplied geometry; it does not claim to discover optimal support/resistance levels.
"""

    # 2. MCP Prompts
    @server.prompt("evaluate_structure_evidence")
    def prompt_evaluate_structure(symbol: str, timeframe: str) -> str:
        """Prompt guiding downstream LLM on how to evaluate market structure evidence."""
        return f"""You are evaluating market structure evidence for {symbol} on {timeframe}.

Follow this systematic workflow:
1. Examine `proximity`:
   - Is price near structure (|distance_atr| < 0.5)?
   - Is price above, below, or inside the zone?
2. Examine `interactions`:
   - How many times has this level been tested?
   - How recent was the last test?
3. Examine `rejection_and_bounce`:
   - Are rejection wicks substantial (>0.35)?
   - What is the hold rate?
   - Do forward reactions show clean bounces (>0 ATR) or stalling?
4. Examine `volume_and_activity`:
   - Is volume expanding or contracting on re-tests?
   - If breached, did the breach occur on heavy volume (>1.5x baseline)?
5. Examine `trajectory`:
   - Is the defense strengthening (expanding bounces/wicks) or weakening (diminishing returns, deeper penetrations)?
6. Synthesize:
   - State purely objective facts and probabilities based on the data.
   - Do not claim certainty; declare limitations explicitly.
"""

    @server.prompt("critique_trade_decision")
    def prompt_critique_trade(symbol: str, decision: str, price: float, rationale: str) -> str:
        """Prompt guiding downstream LLM on critically auditing a user's trade decision."""
        return f"""Audit user's trade decision on {symbol}:
- Proposed Decision: {decision} at {price}
- Stated Rationale: {rationale}

Evaluation Checklist:
1. Did the user correctly identify the price level? Check for typos or mislabeled anchors.
2. Does the structural evidence (wicks, hold rate, reaction velocity) support the user's premise?
3. Is the user trading against higher-timeframe momentum or major moving averages?
4. Did the user define a precise invalidation/re-entry level, or rely on vague hope?
5. State clearly where the user's intuition is verified by facts, and where it is flawed or risky.
"""

    # 3. MCP Tools
    @server.tool()
    def evaluate_market_structure(
        symbol: str,
        timeframe: str,
        direction: str = "support",
        anchor_price: float = 0.0,
        bars: list[dict[str, Any]] | None = None,
        structure_id: str = "structure-1",
        atr_period: int = 14,
        zone_multiplier: float = 0.5,
        structure_type: str = "horizontal",
        point_a: dict[str, Any] | None = None,
        point_b: dict[str, Any] | None = None,
        channel_width: float | None = None,
        opposite_point: dict[str, Any] | None = None,
        price_low: float | None = None,
        price_high: float | None = None,
        regression_lookback: int = 50,
        regression_band_mult: float = 2.0,
    ) -> dict[str, object]:
        """Evaluate a single supplied market structure (horizontal, trendline, channel, regression, or zone) against OHLCV bars.

        Parameters:
        - symbol: Instrument identifier (e.g. 'NIFTY', 'AAPL').
        - timeframe: Bar interval (e.g. '1d', '1h', '15m').
        - structure_type: 'horizontal', 'trendline', 'parallel_channel', 'regression_channel', or 'zone'.
        - direction: 'support' (expected below price), 'resistance' (expected above price), or 'two_way'.
        - anchor_price: Anchor level for horizontal structures.
        - point_a, point_b: Dicts with 'timestamp' and 'price' for trendlines/channels.
        - channel_width: Width offset between rails for parallel channels.
        - price_low, price_high: Price bounds for price zones.
        - regression_lookback: Lookback bars for linear regression OLS fit.
        - regression_band_mult: Standard deviation multiplier for regression channel bands.
        - bars: List of OHLCV dicts (timestamp, open, high, low, close, volume).
        - atr_period: Period for Wilder ATR (default 14).
        - zone_multiplier: ATR multiplier for dynamic boundary tolerance (default 0.5).

        Returns:
        Structured JSON dictionary with proximity, interactions_summary, rejection_and_bounce,
        penetration_and_break, volume_and_activity, and trajectory strengthening/weakening deltas.
        """
        if not bars:
            raise ValueError("bars list must not be empty")

        parsed_bars = _parse_bars(bars)
        struct_data: dict[str, Any] = {
            "id": structure_id,
            "type": structure_type,
            "direction": direction,
            "anchor_price": anchor_price,
            "point_a": point_a,
            "point_b": point_b,
            "channel_width": channel_width,
            "opposite_point": opposite_point,
            "price_low": price_low,
            "price_high": price_high,
            "lookback_bars": regression_lookback,
            "band_multiplier": regression_band_mult,
        }
        structure = _parse_structure_dict(struct_data, default_id=structure_id)

        config = ZoneConfiguration(atr_period=atr_period, multiplier=zone_multiplier)
        request = AnalysisRequest(
            symbol=symbol,
            timeframe=timeframe,
            structure=structure,
            bars=parsed_bars,
            zone_configurations=(config,),
        )
        return summarize(request, analyze(request))

    @server.tool()
    def evaluate_structures(
        symbol: str,
        timeframe: str,
        structures: list[dict[str, Any]],
        bars: list[dict[str, Any]],
        atr_period: int = 14,
        zone_multiplier: float = 0.5,
    ) -> dict[str, object]:
        """Batch-evaluate multiple structures (support, resistance, channels, lines, zones) returning grouped facts, proximity, and confluence clusters.

        Parameters:
        - symbol: Instrument identifier.
        - timeframe: Bar interval.
        - structures: List of structure dicts (each with 'id', 'type', 'direction', and geometry fields).
        - bars: List of OHLCV dicts (timestamp, open, high, low, close, volume).
        - atr_period: Period for Wilder ATR.
        - zone_multiplier: ATR multiplier for dynamic boundary tolerance.

        Returns:
        Consolidated dictionary with individual structure evaluations, proximity map,
        nearest support/resistance levels, and confluence clusters (structures within 0.5 ATR).
        """
        if not bars:
            raise ValueError("bars list must not be empty")
        if not structures:
            raise ValueError("structures list must not be empty")

        parsed_bars = _parse_bars(bars)
        parsed_structures = tuple(
            _parse_structure_dict(s, default_id=f"structure-{i+1}")
            for i, s in enumerate(structures)
        )

        config = ZoneConfiguration(atr_period=atr_period, multiplier=zone_multiplier)
        request = AnalysisRequest(
            symbol=symbol,
            timeframe=timeframe,
            structures=parsed_structures,
            bars=parsed_bars,
            zone_configurations=(config,),
        )
        return summarize_multi(analyze_multi(request))

    @server.tool()
    def audit_trade_entry(
        symbol: str,
        entry_price: float,
        entry_date: str,
        bars: list[dict[str, Any]],
        structure_level: float | None = None,
        structure_direction: str = "support",
        stated_reason: str | None = None,
        atr_period: int = 14,
        range_windows: list[int] | None = None,
        momentum_windows: list[int] | None = None,
        sma_periods: list[int] | None = None,
        volume_baseline_period: int = 20,
        upper_range_threshold: float = 80.0,
        lower_range_threshold: float = 20.0,
        momentum_negative_threshold: float = 0.0,
        wick_defense_threshold: float = 0.35,
        volume_expansion_threshold: float = 1.3,
        structure_proximity_atr_threshold: float = 1.0,
    ) -> dict[str, object]:
        """Audit a trade entry by evaluating range position, moving averages, momentum velocity, candle anatomy, and caller-defined threshold conditions.

        All lookback windows, timeframes, and threshold boundaries are fully configurable.
        Outputs strictly objective mathematical facts and data without moralizing, categorical buy/sell recommendations, or arbitrary heuristics.

        Parameters:
        - symbol: Instrument identifier.
        - entry_price: Execution price of the lot.
        - entry_date: Date of the entry (e.g. '2026-02-25').
        - bars: Historical OHLCV bars up to and including the entry date.
        - structure_level: The technical support/resistance level the trade relied on (optional).
        - structure_direction: 'support' or 'resistance'.
        - stated_reason: User's rationale/notes for entering the trade (optional).
        - atr_period: Period for Wilder ATR (default 14).
        - range_windows: Lookback bar counts for range percentiles (default [20, 60, 252]).
        - momentum_windows: Lookback bar counts for momentum percentage returns (default [5, 20, 60]).
        - sma_periods: Moving average periods (default [20, 50, 200]).
        - volume_baseline_period: Period for trailing volume baseline (default 20).
        - upper_range_threshold: Threshold for high-range test (default 80.0).
        - lower_range_threshold: Threshold for low-range test (default 20.0).
        - momentum_negative_threshold: Threshold for negative momentum check (default 0.0).
        - wick_defense_threshold: Lower/upper wick ratio threshold (default 0.35).
        - volume_expansion_threshold: Volume expansion multiple vs baseline (default 1.3).
        - structure_proximity_atr_threshold: Proximity threshold in ATR multiples (default 1.0).

        Returns:
        Structured audit dictionary with range percentiles, SMA distances, momentum metrics,
        candle anatomy, and parametric threshold evaluations.
        """
        if not bars:
            raise ValueError("bars list must not be empty")

        parsed_bars = _parse_bars(bars)
        direction = StructureDirection.RESISTANCE if structure_direction.lower() in {"res", "resistance"} else StructureDirection.SUPPORT
        cfg = DiagnosticConfig(
            range_windows=tuple(range_windows) if range_windows is not None else (20, 60, 252),
            momentum_windows=tuple(momentum_windows) if momentum_windows is not None else (5, 20, 60),
            sma_periods=tuple(sma_periods) if sma_periods is not None else (20, 50, 200),
            volume_baseline_period=volume_baseline_period,
            upper_range_threshold=upper_range_threshold,
            lower_range_threshold=lower_range_threshold,
            momentum_negative_threshold=momentum_negative_threshold,
            wick_defense_threshold=wick_defense_threshold,
            volume_expansion_threshold=volume_expansion_threshold,
            structure_proximity_atr_threshold=structure_proximity_atr_threshold,
        )
        result = audit_entry(
            symbol=symbol,
            entry_price=entry_price,
            entry_date=entry_date,
            bars=parsed_bars,
            structure_level=structure_level,
            structure_direction=direction,
            stated_reason=stated_reason,
            atr_period=atr_period,
            config=cfg,
        )
        return summarize_entry_audit(result)

    def _feedback_db_path() -> Path:
        env_val = os.environ.get("FEEDBACK_DB_PATH") or os.environ.get("PORTFOLIO_ANALYTICS_DB_PATH")
        if env_val:
            return Path(env_val)
        return (
            Path(__file__).resolve().parents[2]
            / "portfolio-analytics"
            / "data"
            / "portfolio-analytics.sqlite3"
        )

    def _open_feedback_db() -> sqlite3.Connection:
        db_path = _feedback_db_path()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'user_interaction',
                endpoint TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open',
                tags TEXT NOT NULL DEFAULT '',
                resolution_note TEXT NOT NULL DEFAULT '',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_category_status ON feedback(category, status)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_created_at ON feedback(created_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_priority ON feedback(priority)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                portfolio_id TEXT,
                trigger_type TEXT NOT NULL,
                target_value REAL NOT NULL,
                secondary_value REAL,
                severity TEXT NOT NULL DEFAULT 'high',
                action_message TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                tags TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                triggered_at TEXT,
                last_checked_at TEXT,
                last_evaluated_price REAL,
                metadata TEXT NOT NULL DEFAULT '{}'
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_alerts_symbol_status ON alerts(symbol, status)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_alerts_created_at ON alerts(created_at DESC)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS portfolios (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                benchmark_symbol TEXT NOT NULL,
                currency TEXT NOT NULL DEFAULT 'INR',
                description TEXT NOT NULL DEFAULT '',
                group_name TEXT NOT NULL DEFAULT 'Main',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS lots (
                id TEXT PRIMARY KEY,
                portfolio_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                asset_name TEXT NOT NULL DEFAULT '',
                entry_date TEXT NOT NULL,
                quantity TEXT NOT NULL,
                entry_price TEXT NOT NULL,
                fees TEXT NOT NULL DEFAULT '0',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sales (
                id TEXT PRIMARY KEY,
                portfolio_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                sold_at TEXT NOT NULL,
                quantity TEXT NOT NULL,
                sale_price TEXT NOT NULL,
                fees TEXT NOT NULL DEFAULT '0',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS market_bars (
                symbol TEXT NOT NULL,
                interval TEXT NOT NULL,
                adjusted INTEGER NOT NULL,
                date TEXT NOT NULL,
                open REAL NOT NULL,
                high REAL NOT NULL,
                low REAL NOT NULL,
                close REAL NOT NULL,
                volume REAL NOT NULL,
                source TEXT NOT NULL,
                fetched_at TEXT NOT NULL,
                PRIMARY KEY(symbol, interval, adjusted, date)
            );
            """
        )
        return conn

    def _load_bars_from_db(
        conn: sqlite3.Connection, symbol: str, limit: int = 3000
    ) -> list[OHLCVBar]:
        rows = conn.execute(
            """SELECT date, open, high, low, close, volume FROM market_bars
            WHERE symbol = ? AND interval = '1d' ORDER BY date ASC LIMIT ?""",
            (symbol.strip().upper(), limit),
        ).fetchall()
        result: list[OHLCVBar] = []
        for r in rows:
            ts = datetime.fromisoformat(r["date"]).replace(tzinfo=timezone.utc)
            result.append(
                OHLCVBar(
                    timestamp=ts,
                    open=float(r["open"]),
                    high=float(r["high"]),
                    low=float(r["low"]),
                    close=float(r["close"]),
                    volume=float(r["volume"]),
                )
            )
        return result

    @server.tool()
    def record_system_feedback(
        category: str,
        title: str,
        description: str,
        source: str = "model_finding",
        endpoint: str = "",
        priority: str = "medium",
        tags: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, object]:
        """Record structured feedback, bug reports, feature extensions, strategies, ideas, or future roadmap plans.

        Stores observations and findings from connected endpoints, models, and user interactions into the
        persistent feedback repository for consolidation in subsequent development versions.

        Parameters:
        - category: One of 'bug', 'feature', 'strategy', 'idea', 'plan', 'other'.
        - title: Short descriptive title (1 to 200 chars).
        - description: Detailed explanation of the bug, proposed feature, trading strategy, or roadmap plan.
        - source: Origin of the record (e.g. 'model_finding', 'user_interaction', 'api_endpoint', 'audit'). Default: 'model_finding'.
        - endpoint: Component or endpoint name associated with the feedback.
        - priority: 'low', 'medium', 'high', or 'critical'. Default: 'medium'.
        - tags: Comma-separated tags (e.g. 'ui, dark-theme, momentum, backtest').
        - metadata: Optional dictionary with supplementary diagnostic context or parameters.

        Returns:
        Structured feedback record as persisted in storage.
        """
        valid_categories = {"bug", "feature", "strategy", "idea", "plan", "other"}
        valid_priorities = {"low", "medium", "high", "critical"}

        norm_category = category.lower().strip()
        if norm_category not in valid_categories:
            norm_category = "other"

        norm_priority = priority.lower().strip()
        if norm_priority not in valid_priorities:
            norm_priority = "medium"

        if not title.strip():
            raise ValueError("title must not be empty")
        if not description.strip():
            raise ValueError("description must not be empty")

        feedback_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        metadata_dict = metadata or {}
        metadata_str = json.dumps(metadata_dict)

        with _open_feedback_db() as conn:
            conn.execute(
                """INSERT INTO feedback
                (id, category, title, description, source, endpoint, priority,
                 status, tags, resolution_note, metadata, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    feedback_id,
                    norm_category,
                    title.strip()[:200],
                    description.strip()[:5000],
                    source.strip()[:100] or "model_finding",
                    endpoint.strip()[:200],
                    norm_priority,
                    "open",
                    tags.strip()[:300],
                    "",
                    metadata_str,
                    now,
                    now,
                ),
            )
            conn.commit()

        return {
            "id": feedback_id,
            "category": norm_category,
            "title": title.strip()[:200],
            "description": description.strip()[:5000],
            "source": source.strip()[:100] or "model_finding",
            "endpoint": endpoint.strip()[:200],
            "priority": norm_priority,
            "status": "open",
            "tags": tags.strip()[:300],
            "resolution_note": "",
            "metadata": metadata_dict,
            "created_at": now,
            "updated_at": now,
        }

    @server.tool()
    def get_system_feedback_summary(
        category: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> dict[str, object]:
        """Retrieve consolidated feedback statistics, active bugs, candidate features, strategies, and roadmap plans.

        Parameters:
        - category: Optional category filter ('bug', 'feature', 'strategy', 'idea', 'plan', 'other').
        - status: Optional status filter ('open', 'triaged', 'in_progress', 'resolved', 'deferred').
        - limit: Maximum number of recent entries to return (default: 50).

        Returns:
        Structured summary with total counts, breakdown by status/priority/category, active bugs, and recent entries.
        """
        with _open_feedback_db() as conn:
            rows = conn.execute("SELECT * FROM feedback ORDER BY created_at DESC").fetchall()

        all_items = []
        for r in rows:
            meta = {}
            try:
                meta = json.loads(r["metadata"]) if r["metadata"] else {}
            except Exception:
                meta = {}
            all_items.append({
                "id": r["id"],
                "category": r["category"],
                "title": r["title"],
                "description": r["description"],
                "source": r["source"],
                "endpoint": r["endpoint"],
                "priority": r["priority"],
                "status": r["status"],
                "tags": r["tags"],
                "resolution_note": r["resolution_note"],
                "metadata": meta,
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            })

        status_counts = {"open": 0, "triaged": 0, "in_progress": 0, "resolved": 0, "deferred": 0}
        category_counts = {
            "bug": 0,
            "feature": 0,
            "strategy": 0,
            "idea": 0,
            "plan": 0,
            "other": 0,
        }
        priority_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}

        active_bugs = []
        feature_backlog = []
        strategies = []
        plans = []

        for it in all_items:
            status_counts[it["status"]] = status_counts.get(it["status"], 0) + 1
            category_counts[it["category"]] = category_counts.get(it["category"], 0) + 1
            priority_counts[it["priority"]] = priority_counts.get(it["priority"], 0) + 1

            if it["category"] == "bug" and it["status"] in {"open", "triaged", "in_progress"}:
                active_bugs.append(it)
            elif it["category"] == "feature" and it["status"] in {"open", "triaged", "in_progress"}:
                feature_backlog.append(it)
            elif it["category"] in {"strategy", "idea"}:
                strategies.append(it)
            elif it["category"] == "plan":
                plans.append(it)

        filtered = all_items
        if category:
            filtered = [x for x in filtered if x["category"] == category.lower().strip()]
        if status:
            filtered = [x for x in filtered if x["status"] == status.lower().strip()]

        return {
            "total_count": len(all_items),
            "status_counts": status_counts,
            "category_counts": category_counts,
            "priority_counts": priority_counts,
            "active_bugs_count": len(active_bugs),
            "feature_backlog_count": len(feature_backlog),
            "strategies_count": len(strategies),
            "future_plans_count": len(plans),
            "recent_entries": filtered[:limit],
            "executive_summary": (
                f"{len(all_items)} total feedback item(s) logged. "
                f"{len(active_bugs)} active bug(s), {len(feature_backlog)} feature request(s), "
                f"{len(strategies)} strategy idea(s), and {len(plans)} future plan(s) recorded."
            ),
        }

    @server.tool()
    def get_portfolio_position_context(
        symbol: str,
        portfolio_id: str | None = None,
    ) -> dict[str, object]:
        """Inspect active lots, blended cost basis, total invested cost, unrealized PnL, and stated theses.

        Directly queries the portfolio database across lots and sales tables to compute exact blended cost
        basis and aggregate user notes written at entry.

        Parameters:
        - symbol: Instrument identifier (e.g. 'BANKBEES.NS', 'MOREALTY.NS', 'RELIANCE.NS').
        - portfolio_id: Optional specific portfolio ID. If omitted, checks across all user portfolios.

        Returns:
        Structured context with open quantity, blended cost, current price, unrealized PnL, lot breakdown, and theses.
        """
        norm_sym = symbol.strip().upper()
        with _open_feedback_db() as conn:
            port_query = "SELECT id, name, currency FROM portfolios"
            port_params: list[Any] = []
            if portfolio_id:
                port_query += " WHERE id = ?"
                port_params.append(portfolio_id)
            port_rows = conn.execute(port_query, tuple(port_params)).fetchall()

            matching_lots = []
            matching_sales = []
            total_bought_qty = 0.0
            total_bought_cost = 0.0
            total_sold_qty = 0.0

            for p in port_rows:
                p_id = p["id"]
                p_name = p["name"]
                lots = conn.execute(
                    "SELECT * FROM lots WHERE portfolio_id = ? AND symbol = ? ORDER BY entry_date ASC",
                    (p_id, norm_sym),
                ).fetchall()
                sales = conn.execute(
                    "SELECT * FROM sales WHERE portfolio_id = ? AND symbol = ? ORDER BY sold_at ASC",
                    (p_id, norm_sym),
                ).fetchall()

                for l in lots:
                    qty = float(l["quantity"])
                    price = float(l["entry_price"])
                    fees = float(l["fees"])
                    total_bought_qty += qty
                    total_bought_cost += (qty * price) + fees
                    asset_name = l["asset_name"] if "asset_name" in l.keys() else ""
                    matching_lots.append({
                        "id": l["id"],
                        "portfolio_id": p_id,
                        "portfolio_name": p_name,
                        "entry_date": l["entry_date"],
                        "quantity": qty,
                        "entry_price": price,
                        "fees": fees,
                        "note": l["note"],
                        "asset_name": asset_name,
                    })

                for s in sales:
                    s_qty = float(s["quantity"])
                    total_sold_qty += s_qty
                    matching_sales.append({
                        "id": s["id"],
                        "portfolio_id": p_id,
                        "portfolio_name": p_name,
                        "sold_at": s["sold_at"],
                        "quantity": s_qty,
                        "sale_price": float(s["sale_price"]),
                        "fees": float(s["fees"]),
                        "note": s["note"],
                    })

            # Latest price from market_bars
            bar_row = conn.execute(
                """SELECT close, date FROM market_bars
                WHERE symbol = ? ORDER BY date DESC LIMIT 1""",
                (norm_sym,),
            ).fetchone()

        rem_qty = max(0.0, total_bought_qty - total_sold_qty)
        blended_cost = (total_bought_cost / total_bought_qty) if total_bought_qty > 0 else 0.0
        total_cost = rem_qty * blended_cost

        cur_price = float(bar_row["close"]) if bar_row else blended_cost
        latest_date = bar_row["date"] if bar_row else None
        cur_val = rem_qty * cur_price
        unrealized_pnl = cur_val - total_cost
        unrealized_pct = ((cur_val - total_cost) / total_cost) * 100.0 if total_cost > 0 else 0.0

        theses = [lot["note"] for lot in matching_lots if lot["note"].strip()]

        return {
            "symbol": norm_sym,
            "total_open_quantity": round(rem_qty, 4),
            "blended_cost_basis": round(blended_cost, 2),
            "total_invested_cost": round(total_cost, 2),
            "current_market_price": round(cur_price, 2),
            "latest_price_date": latest_date,
            "current_market_value": round(cur_val, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "unrealized_pnl_percent": round(unrealized_pct, 2),
            "lots": matching_lots,
            "sales": matching_sales,
            "stated_theses": theses,
        }

    @server.tool()
    def record_portfolio_exit(
        symbol: str,
        quantity: float,
        sale_price: float,
        sold_at: str | None = None,
        fees: float = 0.0,
        portfolio_id: str | None = None,
        note: str = "",
    ) -> dict[str, object]:
        """Record an executed sale / position exit into the portfolio ledger.

        Parameters:
        - symbol: Instrument identifier (e.g. 'BANKBEES.NS', 'HDFCBANK.NS').
        - quantity: Number of units sold.
        - sale_price: Unit sale / execution price.
        - sold_at: Optional ISO timestamp of the execution (defaults to current UTC time).
        - fees: Transaction fees or brokerage incurred (defaults to 0.0).
        - portfolio_id: Optional specific portfolio ID. If omitted, uses the active default portfolio.
        - note: Execution note detailing trigger condition, execution timestamp, and rationale.

        Returns:
        Structured record confirming sale ID, symbol, executed quantity, sale price, gross proceeds, and updated open quantity.
        """
        norm_sym = symbol.strip().upper()
        now_iso = datetime.now(timezone.utc).isoformat()
        exec_time = sold_at.strip() if sold_at else now_iso
        sale_id = str(uuid4())

        with _open_feedback_db() as conn:
            target_pid = portfolio_id
            if not target_pid:
                port_row = conn.execute("SELECT id FROM portfolios ORDER BY created_at ASC LIMIT 1").fetchone()
                if not port_row:
                    raise ValueError("No portfolio exists in the database to record sale.")
                target_pid = port_row["id"]

            lot_sum = conn.execute(
                "SELECT SUM(CAST(quantity AS REAL)), SUM(CAST(quantity AS REAL) * CAST(entry_price AS REAL)) FROM lots WHERE portfolio_id = ? AND symbol = ?",
                (target_pid, norm_sym),
            ).fetchone()
            total_bought_qty = float(lot_sum[0] or 0.0)
            total_cost_basis = float(lot_sum[1] or 0.0)

            sale_sum = conn.execute(
                "SELECT SUM(CAST(quantity AS REAL)) FROM sales WHERE portfolio_id = ? AND symbol = ?",
                (target_pid, norm_sym),
            ).fetchone()
            prior_sold_qty = float(sale_sum[0] or 0.0)

            available_qty = max(0.0, total_bought_qty - prior_sold_qty)
            if quantity > available_qty + 1e-4:
                raise ValueError(
                    f"Requested sale quantity {quantity} exceeds available open quantity {available_qty} for {norm_sym}."
                )

            conn.execute(
                """INSERT INTO sales
                (id, portfolio_id, symbol, sold_at, quantity, sale_price, fees, note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    sale_id,
                    target_pid,
                    norm_sym,
                    exec_time,
                    str(quantity),
                    str(sale_price),
                    str(fees),
                    note.strip(),
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()

            gross_proceeds = quantity * sale_price
            avg_entry_price = (total_cost_basis / total_bought_qty) if total_bought_qty > 0 else 0.0
            realized_cost = quantity * avg_entry_price
            realized_pnl = gross_proceeds - realized_cost - fees
            realized_pnl_pct = (realized_pnl / realized_cost * 100.0) if realized_cost > 0 else 0.0
            remaining_open_qty = max(0.0, available_qty - quantity)

        return {
            "sale_id": sale_id,
            "portfolio_id": target_pid,
            "symbol": norm_sym,
            "sold_at": exec_time,
            "quantity_sold": round(quantity, 4),
            "sale_price": round(sale_price, 2),
            "gross_proceeds": round(gross_proceeds, 2),
            "blended_entry_cost": round(avg_entry_price, 2),
            "realized_pnl": round(realized_pnl, 2),
            "realized_pnl_percent": round(realized_pnl_pct, 2),
            "remaining_open_quantity": round(remaining_open_qty, 4),
            "status": "recorded",
            "note": note,
        }

    @server.tool()
    def get_range_extrema_diagnostics(
        symbol: str,
        bars: list[dict[str, Any]] | None = None,
        lookback_bars: int | None = None,
    ) -> dict[str, object]:
        """Compute 52-week High/Low, All-Time High/Low, moving average postures, Wilder ATR, and volume expansion.

        Parameters:
        - symbol: Instrument identifier (e.g. 'BANKBEES.NS', '^NSEI').
        - bars: Optional list of OHLCV bars. If omitted, bars are loaded automatically from local database cache.
        - lookback_bars: Optional bar limit for analysis (e.g. 252 for 1 year).

        Returns:
        Structured extrema points, historical dates of occurrence, SMA 20/50/200 distances, and volume ratios.
        """
        if bars:
            parsed_bars = _parse_bars(bars)
        else:
            with _open_feedback_db() as conn:
                parsed_bars = _load_bars_from_db(conn, symbol)
        if not parsed_bars:
            raise ValueError(f"No bars available for {symbol}. Pass bars explicitly or populate cache.")

        return compute_range_extrema_and_diagnostics(parsed_bars, lookback_bars=lookback_bars)

    @server.tool()
    def evaluate_breakout_profile(
        symbol: str,
        candidate_levels: list[float],
        bars: list[dict[str, Any]] | None = None,
        zone_atr_mult: float = 0.5,
    ) -> dict[str, object]:
        """One-click structural evaluator for candidate breakout levels, measuring consecutive closes and volume expansion.

        Parameters:
        - symbol: Instrument identifier.
        - candidate_levels: List of resistance/breakout price levels to test (e.g. [640.0, 650.0]).
        - bars: Optional OHLCV bars. If omitted, loaded from database.
        - zone_atr_mult: Half-width ATR multiplier for the zone boundary (default: 0.5).

        Returns:
        Structured assessment with breach status, consecutive closes above, rejection wicks, and failure risk.
        """
        if not candidate_levels:
            raise ValueError("candidate_levels list must not be empty")

        if bars:
            parsed_bars = _parse_bars(bars)
        else:
            with _open_feedback_db() as conn:
                parsed_bars = _load_bars_from_db(conn, symbol)
        if not parsed_bars:
            raise ValueError(f"No bars available for {symbol}. Pass bars explicitly or populate cache.")

        return evaluate_breakout_profile_for_levels(
            symbol=symbol,
            candidate_levels=candidate_levels,
            bars=parsed_bars,
            zone_atr_mult=zone_atr_mult,
        )

    @server.tool()
    def audit_lot_entry(
        lot_id: str | None = None,
        symbol: str | None = None,
        entry_date: str | None = None,
        entry_price: float | None = None,
        stated_reason: str | None = None,
        bars: list[dict[str, Any]] | None = None,
    ) -> dict[str, object]:
        """Audit a trade entry directly by lot_id from storage or by explicit entry parameters.

        Evaluates range percentile at entry, candle anatomy, moving average posture, and tests stated thesis.

        Parameters:
        - lot_id: Optional ID of the lot in the database. When provided, automatically resolves symbol, date, price, and note.
        - symbol: Instrument identifier (optional if lot_id is provided).
        - entry_date: ISO date of entry (optional if lot_id is provided).
        - entry_price: Buy price of lot (optional if lot_id is provided).
        - stated_reason: User's rationale/notes at entry (optional if lot_id is provided).
        - bars: Optional historical OHLCV bars. If omitted, loaded from database up to entry_date.

        Returns:
        Standardized audit verdict, range percentiles (20d, 60d, 252d), and premise verification.
        """
        sym = symbol
        e_date = entry_date
        e_price = entry_price
        reason = stated_reason

        if lot_id:
            with _open_feedback_db() as conn:
                row = conn.execute("SELECT * FROM lots WHERE id = ?", (lot_id,)).fetchone()
            if not row:
                raise ValueError(f"Lot {lot_id} was not found in storage")
            sym = row["symbol"]
            e_date = row["entry_date"]
            e_price = float(row["entry_price"])
            reason = row["note"] if row["note"] else reason

        if not sym or not e_date or e_price is None:
            raise ValueError(
                "symbol, entry_date, and entry_price must be provided directly or resolved via lot_id"
            )

        if bars:
            parsed_bars = _parse_bars(bars)
        else:
            with _open_feedback_db() as conn:
                parsed_bars = _load_bars_from_db(conn, sym)
        if not parsed_bars:
            raise ValueError(f"No bars available for {sym}.")

        entry_dt = datetime.fromisoformat(e_date).date()
        surrounding_bars = [b for b in parsed_bars if b.timestamp.date() <= entry_dt]
        if not surrounding_bars:
            surrounding_bars = parsed_bars[:50]

        res = audit_entry(
            symbol=sym,
            entry_price=e_price,
            entry_date=e_date,
            bars=tuple(surrounding_bars),
            stated_reason=reason,
        )
        return summarize_entry_audit(res)

    @server.tool()
    def analyze_macro_cycle(
        symbol_or_index: str,
        bars: list[dict[str, Any]] | None = None,
        period_years: int = 5,
        scale_factor: float = 1.0,
    ) -> dict[str, object]:
        """Analyze multi-year secular cycles, calendar-year extrema, and swing high/low sequences (HH, LH, HL, LL).

        Parameters:
        - symbol_or_index: Identifier of instrument or index (e.g. '^CNXREALTY', 'NIFTY', 'MOREALTY.NS').
        - bars: Optional OHLCV bars. If omitted, loaded from database.
        - period_years: Lookback in calendar years (default: 5).
        - scale_factor: Multiplier to scale index points to ETF share prices (default: 1.0).

        Returns:
        Structured secular cycle breakdown with calendar-year performance, peak/trough sequences, and cycle drawdowns.
        """
        if bars:
            parsed_bars = _parse_bars(bars)
        else:
            with _open_feedback_db() as conn:
                parsed_bars = _load_bars_from_db(conn, symbol_or_index)
        if not parsed_bars:
            raise ValueError(f"No bars available for {symbol_or_index}.")

        return analyze_macro_cycle_and_swings(
            symbol_or_index=symbol_or_index,
            bars=parsed_bars,
            period_years=period_years,
            scale_factor=scale_factor,
        )

    @server.tool()
    def create_investment_alert(
        symbol: str,
        trigger_type: str,
        target_value: float,
        action_message: str,
        secondary_value: float | None = None,
        severity: str = "high",
        portfolio_id: str | None = None,
        tags: str = "",
    ) -> dict[str, object]:
        """Create a declarative alert / action trigger for automated risk management.

        Parameters:
        - symbol: Instrument identifier.
        - trigger_type: One of 'price_above', 'price_below', 'trailing_stop', 'atr_band', 'consecutive_breaches', 'volume_spike'.
        - target_value: Target price level or boundary.
        - action_message: Action description (e.g. 'Sell 50% on test of 640 resistance').
        - secondary_value: Optional secondary parameter (e.g. ATR multiple or trailing offset).
        - severity: 'info', 'medium', 'high', or 'critical'. Default: 'high'.
        - portfolio_id: Optional associated portfolio ID.
        - tags: Comma-separated tags.

        Returns:
        Persisted alert record.
        """
        norm_sym = symbol.strip().upper()
        alert_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with _open_feedback_db() as conn:
            conn.execute(
                """INSERT INTO alerts
                (id, symbol, portfolio_id, trigger_type, target_value, secondary_value,
                 severity, action_message, status, tags, created_at, updated_at,
                 triggered_at, last_checked_at, last_evaluated_price, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, NULL, NULL, NULL, '{}')""",
                (
                    alert_id,
                    norm_sym,
                    portfolio_id,
                    trigger_type,
                    target_value,
                    secondary_value,
                    severity,
                    action_message,
                    tags,
                    now,
                    now,
                ),
            )
            conn.commit()

        return {
            "id": alert_id,
            "symbol": norm_sym,
            "portfolio_id": portfolio_id,
            "trigger_type": trigger_type,
            "target_value": target_value,
            "secondary_value": secondary_value,
            "severity": severity,
            "action_message": action_message,
            "status": "active",
            "created_at": now,
        }

    @server.tool()
    def evaluate_investment_alerts(
        symbol: str | None = None,
    ) -> dict[str, object]:
        """Evaluate all active alerts against the latest market prices in the database cache.

        Parameters:
        - symbol: Optional symbol to filter evaluation. If omitted, evaluates all active alerts.

        Returns:
        Summary of triggered alerts, remaining active alerts, and evaluated prices.
        """
        with _open_feedback_db() as conn:
            query = "SELECT * FROM alerts WHERE status = 'active'"
            params: list[Any] = []
            if symbol:
                query += " AND symbol = ?"
                params.append(symbol.strip().upper())
            rows = conn.execute(query, tuple(params)).fetchall()

            triggered_alerts = []
            active_alerts = []
            now = datetime.now(timezone.utc).isoformat()

            for r in rows:
                sym = r["symbol"]
                target_val = float(r["target_value"])
                trig_type = r["trigger_type"]
                sec_val = float(r["secondary_value"]) if r["secondary_value"] is not None else 0.0

                bar_r = conn.execute(
                    "SELECT close FROM market_bars WHERE symbol = ? ORDER BY date DESC LIMIT 1",
                    (sym,),
                ).fetchone()

                if not bar_r:
                    active_alerts.append({
                        "id": r["id"],
                        "symbol": sym,
                        "status": "active",
                        "current_price": None,
                        "target_value": target_val,
                    })
                    continue

                cur_price = float(bar_r["close"])
                is_trig = False

                if trig_type == "price_above" and cur_price >= target_val:
                    is_trig = True
                elif trig_type == "price_below" and cur_price <= target_val:
                    is_trig = True
                elif trig_type == "trailing_stop" and cur_price <= target_val:
                    is_trig = True
                elif trig_type == "atr_band" and abs(cur_price - target_val) <= sec_val:
                    is_trig = True

                if is_trig:
                    conn.execute(
                        """UPDATE alerts SET
                            status = 'triggered',
                            triggered_at = ?,
                            last_checked_at = ?,
                            last_evaluated_price = ?,
                            updated_at = ?
                        WHERE id = ?""",
                        (now, now, cur_price, now, r["id"]),
                    )
                    triggered_alerts.append({
                        "id": r["id"],
                        "symbol": sym,
                        "status": "triggered",
                        "trigger_type": trig_type,
                        "target_value": target_val,
                        "current_price": cur_price,
                        "severity": r["severity"],
                        "action_message": r["action_message"],
                    })
                else:
                    conn.execute(
                        "UPDATE alerts SET last_checked_at = ?, last_evaluated_price = ? WHERE id = ?",
                        (now, cur_price, r["id"]),
                    )
                    active_alerts.append({
                        "id": r["id"],
                        "symbol": sym,
                        "status": "active",
                        "trigger_type": trig_type,
                        "target_value": target_val,
                        "current_price": cur_price,
                        "distance_points": round(cur_price - target_val, 2),
                    })

            conn.commit()

        return {
            "total_evaluated": len(rows),
            "triggered_count": len(triggered_alerts),
            "triggered_alerts": triggered_alerts,
            "active_alerts": active_alerts,
        }

    return server


def main() -> None:
    config = get_server_config()
    create_server(config).run(transport=config.transport)


if __name__ == "__main__":
    main()
