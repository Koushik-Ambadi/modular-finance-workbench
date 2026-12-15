"""Composable MCP adapter for the pure market-structure evidence core and workbench backend.

Exposes:
- Discovery & composable metric queries: ``describe_market_metrics``, ``query_market_metrics``.
- Unified geometry & confluence evaluator: ``evaluate_structures`` (and ``evaluate_market_structure``).
- Specialized domain tools: ``compute_conditional_excursion_distribution``,
  ``evaluate_cross_market_commodity_parity``, ``compute_position_payoff_ladder``,
  ``scan_active_portfolio_structure_snapshot``.
- Entry audits & legacy-compatible wrappers: ``audit_trade_entry``, ``audit_lot_entry``,
  ``get_range_extrema_diagnostics``, ``evaluate_breakout_profile``, ``analyze_macro_cycle``.
- Portfolio/alert/feedback tools delegated via ``PortfolioBackend`` (PRJ-006):
  ``get_portfolio_position_context``, ``record_portfolio_exit``,
  ``create_investment_alert``, ``evaluate_investment_alerts``,
  ``record_system_feedback``, ``get_system_feedback_summary``.
- Methodology resources & analytical prompts adhering strictly to PRJ-001, PRJ-004, PRJ-005, PRJ-006, PRJ-008.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .calculations import (
    analyze_macro_cycle_and_swings,
    compute_conditional_excursion_distribution as calc_conditional_excursion_distribution,
    compute_position_payoff_ladder as calc_position_payoff_ladder,
    compute_range_extrema_and_diagnostics,
    describe_metrics_registry,
    evaluate_breakout_profile_for_levels,
    evaluate_cross_market_commodity_parity as calc_cross_market_commodity_parity,
    execute_metric_query,
)
from .calculations.indicators import compute_rolling_correlation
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
from .portfolio_backend import (
    PortfolioBackend,
    default_portfolio_db_path,
    resolve_portfolio_backend,
)
from .summary import summarize, summarize_entry_audit, summarize_multi

SERVER_INSTRUCTIONS = """You are connected to the Market Structure Evidence Engine (Modular Finance Workbench).

ROLE & PRJ-001 BOUNDARY:
This engine computes deterministic, reproducible mathematical and statistical measurements
from OHLCV series and user-supplied market structures.
In accordance with PRJ-001:
- Software outputs NEVER emit categorical trade decisions, directional orders, price targets, or qualitative ratings.
- All outputs report empirical counts, ratios, percentiles, ATR-normalized distances, distributions, and explicit bounds.
- You (the downstream LLM reasoning layer or human operator) synthesize these verified facts with macro, valuation, and portfolio context.

COMPOSABLE TOOL WORKFLOW:
1. describe_market_metrics(group, metric):
   Discover all metric groups, individual metric IDs, parameter schemas, and defaults.
2. query_market_metrics(symbols, groups, metrics, params, ...):
   Query 1 metric with custom params (e.g. sma periods=[20, 30]), 1 group, multiple groups,
   or mixed groups + metrics across 1 or N symbols in a single call, with PRJ-005 provenance.
3. evaluate_structures(symbol, timeframe, structures, ...):
   Batch-evaluate mixed structures (horizontal, trendline, parallel_channel, regression_channel, zone)
   with hoisted bar_context, proximity sorting, and confluence clusters (within 0.5 ATR).
4. compute_conditional_excursion_distribution(symbol, condition, threshold, race, ...):
   De-clustered conditional MFE/MAE percentile distributions and First-Hit Race frequencies.
5. evaluate_cross_market_commodity_parity(gold_symbol, fx_symbol, silver_symbol, etf_symbols, ...):
   Landed INR/g parity, Gold-to-Silver Ratio (GSR), ETF premium/discount %, FX cushion %, and
   un-truncated peak-synchronized drawdowns.
6. compute_position_payoff_ladder(symbol, open_quantity, cost_basis, current_price, ...):
   Milestone P&L, % vs cost, ATR distance, upside/downside ratios, Chandelier ATR stop, and SL-L buffer.
7. scan_active_portfolio_structure_snapshot(...):
   One-call batch FIFO open positions, breakeven_required_pct, holding_days, technicals, and 20D/60D swing hold_rates.
8. Portfolio/Alert/Feedback tools (PRJ-006 delegated):
   get_portfolio_position_context, record_portfolio_exit, create_investment_alert,
   evaluate_investment_alerts, record_system_feedback, get_system_feedback_summary.
9. Entry audits & legacy wrappers:
   audit_trade_entry, audit_lot_entry (zero look-ahead), evaluate_market_structure,
   get_range_extrema_diagnostics, evaluate_breakout_profile, analyze_macro_cycle.

RESOURCES:
Read 'methodology://metrics-catalog' and 'methodology://assumptions-and-limitations' for exact formulas and limits.
"""


def _normalize_mount_path(raw: str, default: str = "/mcp") -> str:
    cleaned = raw.strip()
    if not cleaned:
        return default
    if not cleaned.startswith("/"):
        cleaned = f"/{cleaned}"
    cleaned = cleaned.rstrip("/")
    return cleaned or "/"


def _parse_csv_tuple(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True, slots=True)
class ServerConfig:
    """Network and transport settings for the thin MCP adapter."""

    transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8765
    mcp_path: str = "/mcp"
    allowed_hosts: tuple[str, ...] = ()
    allowed_origins: tuple[str, ...] = ()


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

    mcp_path = _normalize_mount_path(values.get("MSEE_MCP_PATH", "/mcp"), default="/mcp")
    allowed_hosts = _parse_csv_tuple(values.get("MSEE_ALLOWED_HOSTS"))
    allowed_origins = _parse_csv_tuple(values.get("MSEE_ALLOWED_ORIGINS"))

    return ServerConfig(
        transport=transport,
        host=host,
        port=port,
        mcp_path=mcp_path,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )


def _bars_db_path() -> Path:
    env_val = os.environ.get("MSEE_BARS_DB_PATH")
    if env_val:
        return Path(env_val)
    return default_portfolio_db_path()


def _parse_bars(bars: Sequence[dict[str, Any]]) -> tuple[OHLCVBar, ...]:
    parsed: list[OHLCVBar] = []
    for row in bars:
        ts_raw = str(row["timestamp"])
        dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        close_val = float(row["close"])
        open_val = float(row.get("open", close_val))
        high_val = float(row.get("high", close_val))
        low_val = float(row.get("low", close_val))
        parsed.append(
            OHLCVBar(
                timestamp=dt,
                open=open_val,
                high=high_val,
                low=low_val,
                close=close_val,
                volume=float(row.get("volume", 0.0)),
            )
        )
    return tuple(parsed)


def _filter_bars_as_of(
    bars: Sequence[OHLCVBar], as_of: str | None
) -> tuple[OHLCVBar, ...]:
    if not as_of:
        return tuple(bars)
    raw = str(as_of).strip()
    if "T" in raw or " " in raw:
        cutoff_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if cutoff_dt.tzinfo is not None:
            return tuple(b for b in bars if b.timestamp <= cutoff_dt)
        cutoff_d = cutoff_dt.date()
        return tuple(b for b in bars if b.timestamp.date() <= cutoff_d)
    cutoff_d = date.fromisoformat(raw[:10])
    return tuple(b for b in bars if b.timestamp.date() <= cutoff_d)


def _build_bar_provenance(
    symbol: str,
    bars: Sequence[OHLCVBar],
    *,
    source: str | None,
    interval: str,
    adjusted: bool,
    fetched_at: str | None,
) -> dict[str, Any]:
    norm_sym = symbol.strip().upper()
    is_bo_prefix = norm_sym.endswith(".BO") and norm_sym.startswith("0P")
    if not bars:
        return {
            "symbol": norm_sym,
            "source": source,
            "interval": interval,
            "adjusted": bool(adjusted),
            "earliest_bar": None,
            "latest_bar": None,
            "fetched_at": fetched_at,
            "bar_count": 0,
            "is_stale": True,
            "is_nav_instrument": is_bo_prefix,
            "has_volume_data": None,
            "zero_volume_bar_count_20d": None,
        }

    tail_20 = bars[-20:]
    zero_vol_20d = sum(1 for b in tail_20 if float(b.volume) <= 0.0)
    has_vol_data = zero_vol_20d < len(tail_20)
    flat_hl_20d = all(abs(float(b.high) - float(b.low)) <= 1e-12 for b in tail_20)
    is_nav = bool(
        is_bo_prefix
        or (norm_sym.endswith(".BO") and not has_vol_data)
        or (flat_hl_20d and not has_vol_data)
    )
    latest_date = bars[-1].timestamp.date()
    return {
        "symbol": norm_sym,
        "source": source,
        "interval": interval,
        "adjusted": bool(adjusted),
        "earliest_bar": bars[0].timestamp.date().isoformat(),
        "latest_bar": latest_date.isoformat(),
        "fetched_at": fetched_at,
        "bar_count": len(bars),
        "is_stale": (date.today() - latest_date).days > 4,
        "is_nav_instrument": is_nav,
        "has_volume_data": has_vol_data,
        "zero_volume_bar_count_20d": zero_vol_20d,
    }


def _load_bars_from_db(
    symbol: str,
    *,
    interval: str = "1d",
    adjusted: bool = True,
    limit: int | None = 3000,
    as_of: str | None = None,
    db_path: Path | None = None,
) -> tuple[tuple[OHLCVBar, ...], dict[str, Any]]:
    """Read-only PRJ-005 bar store query returning chronological bars and provenance."""
    target_db = db_path or _bars_db_path()
    norm_sym = symbol.strip().upper()
    if not target_db.exists():
        return (), _build_bar_provenance(
            norm_sym, (), source=None, interval=interval, adjusted=adjusted, fetched_at=None
        )

    conn = sqlite3.connect(target_db, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_bars'"
        ).fetchone()
        if not table_exists:
            return (), _build_bar_provenance(
                norm_sym, (), source=None, interval=interval, adjusted=adjusted, fetched_at=None
            )

        cols = {
            str(r["name"])
            for r in conn.execute("PRAGMA table_info(market_bars)").fetchall()
        }
        select_cols = [
            c
            for c in ("date", "open", "high", "low", "close", "volume", "source", "fetched_at")
            if c in cols
        ]
        if "date" not in select_cols or "close" not in select_cols:
            return (), _build_bar_provenance(
                norm_sym, (), source=None, interval=interval, adjusted=adjusted, fetched_at=None
            )

        where = ["symbol = ?"]
        params: list[Any] = [norm_sym]
        if "interval" in cols:
            where.append("interval = ?")
            params.append(interval)
        if "adjusted" in cols:
            where.append("adjusted = ?")
            params.append(1 if adjusted else 0)
        if as_of:
            cutoff_str = str(as_of).strip()[:10]
            where.append("date <= ?")
            params.append(cutoff_str)

        sql = (
            f"SELECT {', '.join(select_cols)} FROM market_bars "
            f"WHERE {' AND '.join(where)} ORDER BY date DESC"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))

        rows = conn.execute(sql, tuple(params)).fetchall()
    finally:
        conn.close()

    if not rows:
        return (), _build_bar_provenance(
            norm_sym, (), source=None, interval=interval, adjusted=adjusted, fetched_at=None
        )

    rows_asc = list(reversed(rows))
    parsed: list[OHLCVBar] = []
    for r in rows_asc:
        ts = datetime.fromisoformat(str(r["date"]).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        c_val = float(r["close"])
        o_val = float(r["open"]) if "open" in select_cols and r["open"] is not None else c_val
        h_val = float(r["high"]) if "high" in select_cols and r["high"] is not None else c_val
        l_val = float(r["low"]) if "low" in select_cols and r["low"] is not None else c_val
        v_val = float(r["volume"]) if "volume" in select_cols and r["volume"] is not None else 0.0
        parsed.append(
            OHLCVBar(
                timestamp=ts,
                open=o_val,
                high=h_val,
                low=l_val,
                close=c_val,
                volume=v_val,
            )
        )

    parsed_tuple = _filter_bars_as_of(parsed, as_of)
    latest_row = rows_asc[-1]
    source_val = str(latest_row["source"]) if "source" in select_cols and latest_row["source"] else "sqlite_market_bars"
    fetched_val = str(latest_row["fetched_at"]) if "fetched_at" in select_cols and latest_row["fetched_at"] else None
    prov = _build_bar_provenance(
        norm_sym,
        parsed_tuple,
        source=source_val,
        interval=interval,
        adjusted=adjusted,
        fetched_at=fetched_val,
    )
    return parsed_tuple, prov


def _resolve_bars_and_provenance(
    symbol: str,
    bars: Sequence[dict[str, Any]] | None = None,
    *,
    timeframe: str = "1d",
    adjusted: bool = True,
    lookback_bars: int | None = None,
    as_of: str | None = None,
    allow_empty: bool = False,
) -> tuple[tuple[OHLCVBar, ...], dict[str, Any]]:
    if bars is not None:
        if not bars and not allow_empty:
            raise ValueError("bars list must not be empty")
        parsed = _filter_bars_as_of(_parse_bars(bars), as_of)
        if lookback_bars is not None and len(parsed) > lookback_bars:
            parsed = parsed[-lookback_bars:]
        prov = _build_bar_provenance(
            symbol,
            parsed,
            source="inline_bars",
            interval=timeframe,
            adjusted=adjusted,
            fetched_at=None,
        )
        if not parsed and not allow_empty:
            raise ValueError(f"No bars available for {symbol} on or before as_of={as_of}.")
        return parsed, prov

    loaded, prov = _load_bars_from_db(
        symbol,
        interval=timeframe,
        adjusted=adjusted,
        limit=lookback_bars,
        as_of=as_of,
    )
    if not loaded and not allow_empty:
        raise ValueError(
            f"No bars available for {symbol} (interval={timeframe}, adjusted={adjusted}). "
            "Pass bars explicitly or populate market_bars."
        )
    return loaded, prov


def _parse_point(point_dict: dict[str, Any]) -> TrendlinePoint:
    dt = datetime.fromisoformat(str(point_dict["timestamp"]).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    p = float(point_dict["price"])
    bar_idx = (
        int(point_dict["bar_index"])
        if "bar_index" in point_dict and point_dict["bar_index"] is not None
        else None
    )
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
    if raw_type in {"parallel_channel", "channel"}:
        base_a = _parse_point(s_dict.get("base_point_a") or s_dict["point_a"])
        base_b = _parse_point(s_dict.get("base_point_b") or s_dict["point_b"])
        opp = (
            _parse_point(s_dict["opposite_point"])
            if "opposite_point" in s_dict and s_dict["opposite_point"]
            else None
        )
        width = (
            float(s_dict["channel_width"])
            if "channel_width" in s_dict and s_dict["channel_width"] is not None
            else None
        )
        return ParallelChannelStructure(
            structure_id=s_id,
            base_point_a=base_a,
            base_point_b=base_b,
            channel_width=width,
            opposite_point=opp,
            direction=direction,
            extend_forward=bool(s_dict.get("extend_forward", True)),
        )
    if raw_type in {"regression_channel", "regression"}:
        lookback = int(s_dict.get("lookback_bars") or s_dict.get("regression_lookback") or 50)
        mult = float(s_dict.get("band_multiplier") or s_dict.get("regression_band_mult") or 2.0)
        fit_start = (
            datetime.fromisoformat(str(s_dict["fit_start_timestamp"]).replace("Z", "+00:00"))
            if s_dict.get("fit_start_timestamp")
            else None
        )
        if fit_start and fit_start.tzinfo is None:
            fit_start = fit_start.replace(tzinfo=timezone.utc)
        fit_end = (
            datetime.fromisoformat(str(s_dict["fit_end_timestamp"]).replace("Z", "+00:00"))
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
    if raw_type in {"zone", "price_zone", "band"}:
        p_low = float(s_dict.get("price_low") or s_dict.get("low") or 0.0)
        p_high = float(s_dict.get("price_high") or s_dict.get("high") or 0.0)
        anchor_ts = (
            datetime.fromisoformat(str(s_dict["anchor_timestamp"]).replace("Z", "+00:00"))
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
    anchor = float(s_dict.get("anchor_price") or s_dict.get("price") or 0.0)
    anchor_ts = (
        datetime.fromisoformat(str(s_dict["anchor_timestamp"]).replace("Z", "+00:00"))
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


def _build_diagnostic_config(
    *,
    range_windows: Sequence[int] | None = None,
    momentum_windows: Sequence[int] | None = None,
    sma_periods: Sequence[int] | None = None,
    volume_baseline_period: int = 20,
    upper_range_threshold: float = 80.0,
    lower_range_threshold: float = 20.0,
    momentum_negative_threshold: float = 0.0,
    wick_defense_threshold: float = 0.35,
    volume_expansion_threshold: float = 1.3,
    structure_proximity_atr_threshold: float = 1.0,
) -> DiagnosticConfig:
    return DiagnosticConfig(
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


def create_server(
    config: ServerConfig | None = None,
    backend: PortfolioBackend | None = None,
) -> Any:
    """Create the MCP server; requires the optional ``mcp`` dependency."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "Install the 'mcp' optional dependency to run the MCP server"
        ) from exc

    runtime = config or ServerConfig()
    transport_security = None
    if runtime.allowed_hosts or runtime.allowed_origins:
        from mcp.server.transport_security import TransportSecuritySettings

        default_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
        default_origins = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
        transport_security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=list(dict.fromkeys([*default_hosts, *runtime.allowed_hosts])),
            allowed_origins=list(dict.fromkeys([*default_origins, *runtime.allowed_origins])),
        )

    server = FastMCP(
        "modular-finance-market-structure",
        instructions=SERVER_INSTRUCTIONS,
        host=runtime.host,
        port=runtime.port,
        streamable_http_path=runtime.mcp_path,
        stateless_http=True,
        json_response=True,
        transport_security=transport_security,
    )

    @server.custom_route("/health", methods=["GET"], include_in_schema=False)
    async def health_check(_request: Any) -> Any:
        from starlette.responses import JSONResponse

        return JSONResponse(
            {
                "status": "ok",
                "service": "market-structure-evidence-engine",
                "transport": runtime.transport,
                "mcp_path": runtime.mcp_path,
            }
        )

    def _get_backend() -> PortfolioBackend:
        return backend if backend is not None else resolve_portfolio_backend()

    # 1. MCP Resources
    @server.resource("methodology://metrics-catalog")
    def get_metrics_catalog() -> str:
        """Complete methodology records for all emitted observational metrics."""
        return """# Market Structure Evidence Engine — Metrics Catalog

## 1. Proximity & Zone Calibration (`sr-zone-atr-wilder-v1`, `multi-geometry-evidence-v1`)
- `distance`: `Price_ref - Level_struct` (price units).
- `distance_percent`: `(Price_ref - Level_struct) / Level_struct * 100`.
- `distance_atr`: `(Price_ref - Level_struct) / ATR_{t-1}`.
- `position`: `'above'` if close > upper_bound, `'below'` if close < lower_bound, else `'inside'`.
- Supported geometries: `horizontal`, `trendline`, `parallel_channel`, `regression_channel`, `zone`.

## 2. Interaction & Episode Counts (`sr-interaction-episode-v1`)
- `touch_count`: Completed candles where `high >= lower_bound` and `low <= upper_bound`.
- `episode_count`: Contiguous blocks of intersecting bars collapsed into episodes.
- `bars_since_last_touch`: Elapsed bars since the latest touch event.
- `touches_last_20_bars`: Touches in trailing 20 completed bars.
- `median_gap_bars`: Median non-interacting bar count between touch episodes.

## 3. Rejection & Multi-Horizon Reaction (`reaction-excursion-v2`, `candle-morphology-v1`)
- `rejection_wick_ratio`: Support = `(min(O,C) - L)/(H - L)`; Resistance = `(H - max(O,C))/(H - L)`.
- `hold_rate`: `(touch_count - close_breaches) / touch_count`.
- `rejection_rate`: Fraction of touches with `rejection_wick_ratio >= wick_threshold` and non-breach close.
- `forward_reactions` (`horizons` default `[1, 3, 5, 10, 20]`):
  - Directional Return %: `+(C_{i+h} - C_i)/C_i * 100` (support) or negated (resistance).
  - Pre-Event ATR Excursion: `delta / ATR_{i-1}`.
  - `gt_zero_reaction_ratio_3b`: Fraction of uncensored touches with 3-bar directional return > 0.
  - `multi_horizon_bounce_rate`: Fraction of uncensored touches with directional excursion >= `min_atr_mult * ATR_{i-1}`.

## 4. Penetration & Breach Follow-Through
- `wick_penetration_count`: High/low probed beyond boundary while close stayed contained.
- `close_breach_count`: Candles closing beyond structure boundary.
- `current_consecutive_breaches`: Active trailing run of closes beyond boundary.
- `false_breakout_count`: Close breaches returning inside boundary within 1-3 bars.
- `breach_follow_through_rate`: `1 - (false_breakout_count / close_breach_count)`.

## 5. Trajectory Deltas (`trajectory-evidence-v1`)
- Partitions touches `M >= 3` into recent `min(3, M // 2)` vs historical earlier touches.
- `reaction_return_delta`, `rejection_wick_delta`, `penetration_depth_delta`, `test_gap_delta`.

## 6. Composable Indicator, Candle & Activity Registry (`query_market_metrics`)
- `price_trend`: `price_summary`, `returns`, `sma` (values, distance %, slope %, ATR extension),
  `ema` (values, distance %, crossover age), `ma_alignment`, `range_percentiles` (`None` if `len < w` or `high == low`),
  `extrema_windows`, `swing_levels`, `time_in_band`.
- `momentum_volatility`: `rsi` (Wilder/SMA + HH/LH divergence flags), `atr` (Wilder ATR, ATR%, 252-bar rank),
  `realized_vol`, `bollinger` (%B, bandwidth, bandwidth percentile), `macd`, `adx` (+DI/-DI), `compression_ratio`.
- `candles_compression`: `candle_anatomy` (gap %, gap_filled, TR/ATR, wick asymmetry), `inside_bars`, `narrow_range` (NR4/NR7), `price_streaks`.
- `activity_volume`: `volume_guards` (`.BO` NAV / zero-volume detection), `volume_ratio` (strictly `[-baseline-1:-1]` excluding latest; `None` if zero baseline),
  `volume_zscore`, `turnover`, `up_down_volume_ratio`, `obv_slope`, `rolling_vwap`, `avwap`, `vap_poc`, `amihud_illiquidity`, `absorption_ratio`.
- `relative_cross_asset`: `relative_strength` vs benchmark, `rolling_correlation` matrix.

## 7. Conditional Excursions & First-Hit Race (`conditional-excursion-mfe-mae-v1`)
- De-clustered (`min_gap_bars`) trigger episodes (`rsi_gte`, `rsi_lte`, `ret_n_gte`, `ret_n_lte`, `dist_sma_atr_gte/lte`, `dist_sma_pct_gte/lte`, or unconditional).
- Reports `MFE` / `MAE` / `close_return` percentiles in `%` and `ATR_{i-1}`, threshold hit rates, `censored_count`, and `first_hit_race` (`target_first_rate`, `pullback_first_rate`, `neither_rate`, median bars).

## 8. Cross-Market Commodity Parity (`cross-market-commodity-parity-v1`)
- Landed INR parity: `(spot_usd_oz / troy_oz_grams) * 10 * fx_usdinr * (1 + duty) * (1 + gst)`.
- Gold-to-Silver Ratio (`GSR`), ETF premium/discount %, ETF unit ratios, FX cushion vs peak, and full-history vs truncated-window drawdowns.

## 9. Position Payoff Ladder, Chandelier Stop & Order Buffer (`position-payoff-ladder-v1`)
- Gross rupee value, unrealized P&L, % vs cost, `breakeven_required_pct`, `distance_pct`, `distance_atr`, `upside_to_downside_ratio`.
- Optional Chandelier trailing stop (`highest_high(W) - mult * ATR`) and tick-rounded SL-L execution buffer.
"""

    @server.resource("methodology://assumptions-and-limitations")
    def get_assumptions_and_limitations() -> str:
        """Core assumptions, boundary conditions, and interpretation limitations."""
        return """# Assumptions & Limitations

1. STRICT MATHEMATICAL BOUNDARY (PRJ-001):
   The software layer does not issue trade decisions, directional recommendations, price targets, or qualitative ratings.
   Downstream LLM or human consumers synthesize these empirical facts with broader macro and risk context.

2. ZERO LOOK-AHEAD BIAS:
   Forward excursions, zone widths, and ATR normalizations strictly use pre-event ATR (`ATR_{i-1}`).
   Entry audits strictly truncate series at `<= entry_date` and fail explicitly if no prior bars exist.

3. CENSORED FORWARD HORIZONS:
   Events occurring within the final `H` bars of the input series lack complete forward horizons
   and are counted explicitly in `censored_count` rather than coerced to zero.

4. NAV & ZERO-VOLUME INSTRUMENT GUARDS:
   Mutual fund NAV series (e.g. `.BO` with `high == low` and `volume == 0`) return `null` for
   range-ratio, ATR-extension, and volume-activity fields instead of fabricating `1.0` or `50.0`.

5. VOLUME PROXIES VS ORDER-BOOK LIQUIDITY:
   Volume ratios, turnover, and Amihud metrics measure OHLCV trading activity proxies, not bid-ask depth.

6. ADJUSTED SERIES & PROVENANCE (PRJ-005):
   Database loads explicitly filter `interval` and `adjusted` (default `adjusted=1`) and attach
   `source`, `interval`, `adjusted`, `earliest_bar`, `latest_bar`, `fetched_at`, and `is_stale`.
"""

    # 2. MCP Prompts
    @server.prompt("evaluate_structure_evidence")
    def prompt_evaluate_structure(symbol: str, timeframe: str) -> str:
        """Prompt guiding downstream LLM on systematic empirical structure analysis."""
        return f"""Evaluate the mathematical structure evidence for {symbol} on {timeframe}.

Review each empirical group in sequence:
1. `proximity`:
   - Check `distance_atr` (within [-0.5, 0.5] indicates active zone intersection) and `position` ('above', 'below', 'inside').
2. `interactions`:
   - Inspect `touch_count`, `episode_count`, `bars_since_last_touch`, and `median_gap_bars`.
3. `rejection_and_bounce`:
   - Inspect `median_rejection_wick_ratio`, `hold_rate`, `rejection_rate`, and `forward_reactions` across horizons (`1, 3, 5, 10, 20` bars in % and pre-event ATR).
4. `penetration_and_break` & `volume_and_activity`:
   - Compare `wick_penetration_count` vs `close_breach_count`, `false_breakout_count`, `breach_follow_through_rate`, and `median_volume_ratio_at_breach`.
5. `trajectory`:
   - Inspect signed deltas (`reaction_return_delta`, `rejection_wick_delta`, `penetration_depth_delta`, `test_gap_delta`) for expanding vs contracting shifts.
6. Synthesize:
   - Cite exact numerical values, sample counts, and applicable `limitations` (e.g., censored tails or `.BO` zero-volume series).
"""

    @server.prompt("critique_trade_decision")
    def prompt_critique_trade(symbol: str, decision: str, price: float, rationale: str) -> str:
        """Prompt guiding downstream LLM on auditing a proposed trade premise against empirical facts."""
        return f"""Audit the proposed trade premise on {symbol}:
- Proposed Action: {decision} at {price}
- Stated Rationale: {rationale}

Verification Checklist:
1. Level accuracy: verify whether the cited price aligns with observed swing/structure levels and adjusted vs unadjusted series.
2. Empirical alignment: inspect `audit_trade_entry` / `query_market_metrics` (`range_percentiles`, `sma`, `rsi`, `atr`) and `evaluate_structures` (`hold_rate`, `rejection_wick_ratio`, `forward_reactions`).
3. Conditional base rates: check `compute_conditional_excursion_distribution` (`MFE`/`MAE` percentiles and `first_hit_race`) for similar historical setups.
4. Invalidation & payoff: check `compute_position_payoff_ladder` for explicit stop distance (`ATR`) and `upside_to_downside_ratio`.
5. Report clearly which parts of the stated rationale align with observed metrics and which diverge from the data.
"""

    # 3. Composable & Core Pure-Structure MCP Tools
    @server.tool()
    def describe_market_metrics(
        group: str | None = None,
        metric: str | None = None,
    ) -> dict[str, object]:
        """Discover available metric groups, individual metrics, parameter schemas, and defaults.

        Parameters:
        - group: Optional group ID filter ('price_trend', 'momentum_volatility',
          'candles_compression', 'activity_volume', 'relative_cross_asset').
        - metric: Optional individual metric ID filter (e.g. 'sma', 'rsi', 'ema', 'vap_poc').

        Returns:
        Compact registry metadata with group memberships, parameter types/defaults, outputs, and method versions.
        """
        registry_info = describe_metrics_registry(group=group, metric=metric)
        if group is None and metric is None:
            registry_info["specialized_tools"] = {
                "query_market_metrics": "Evaluate 1+ groups and/or individual metrics with custom params across 1..N symbols.",
                "evaluate_structures": "Batch-evaluate mixed price structures with hoisted bar_context and confluence clusters.",
                "compute_conditional_excursion_distribution": "De-clustered conditional MFE/MAE distributions and First-Hit Race.",
                "evaluate_cross_market_commodity_parity": "Landed INR parity, GSR, ETF premium/discount %, FX cushion, peak-sync DD.",
                "compute_position_payoff_ladder": "Position payoff table, Chandelier ATR stop, and SL-L order buffer.",
                "scan_active_portfolio_structure_snapshot": "Batch active FIFO positions with technicals and 20D/60D swing hold_rates.",
            }
        return registry_info

    @server.tool()
    def query_market_metrics(
        symbols: str | list[str],
        groups: str | list[str] | None = None,
        metrics: str | list[str] | None = None,
        params: dict[str, dict[str, Any]] | None = None,
        timeframe: str = "1d",
        adjusted: bool = True,
        as_of: str | None = None,
        lookback_bars: int | None = 500,
        bars: list[dict[str, Any]] | dict[str, list[dict[str, Any]]] | None = None,
        benchmark_symbol: str | None = None,
        benchmark_bars: list[dict[str, Any]] | None = None,
        detail_level: str = "compact",
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Evaluate composable groups and/or individual parameterized metrics across 1 or N symbols.

        Supports:
        - 1 individual metric with custom params (e.g. metrics=["sma"], params={"sma": {"periods": [20, 30]}}).
        - 1 named group (e.g. groups=["momentum_volatility"]).
        - Multiple groups or mixed groups + metrics in a single call.
        - Single symbol string or batch list of symbols, using inline bars or bar-store auto-load.

        Parameters:
        - symbols: Single symbol string (e.g. 'BANKBEES.NS') or list of symbols.
        - groups: Optional group ID(s) or 'all'. If both groups and metrics are omitted, uses default core groups.
        - metrics: Optional individual metric ID(s) from describe_market_metrics.
        - params: Optional dict mapping metric_id -> parameter overrides dict.
        - timeframe: Bar interval for DB load/provenance (default '1d').
        - adjusted: Adjustment flag for DB bar store filter (default True).
        - as_of: Optional ISO date/datetime cutoff to prevent look-ahead beyond that point.
        - lookback_bars: Trailing bar limit to load/evaluate (default 500; None for all).
        - bars: Optional inline OHLCV bar list (for single symbol) or {symbol: bar_list} mapping.
        - benchmark_symbol: Optional benchmark ticker (e.g. '^NSEI') for relative_strength.
        - benchmark_bars: Optional inline benchmark OHLCV bars.
        - detail_level: 'compact' (default), 'standard', or 'full'.
        - include_provenance: Whether to attach PRJ-005 provenance metadata per symbol (default True).

        Returns:
        Symbol-keyed metric evaluations, optional cross-asset correlation matrix, and PRJ-005 provenance.
        """
        symbol_list = (
            [symbols.strip().upper()]
            if isinstance(symbols, str)
            else [str(s).strip().upper() for s in symbols if str(s).strip()]
        )
        if not symbol_list:
            raise ValueError("symbols must contain at least one symbol")

        # Resolve benchmark bars once if supplied or referenced
        resolved_bench: tuple[OHLCVBar, ...] | None = None
        bench_prov: dict[str, Any] | None = None
        if benchmark_bars is not None or benchmark_symbol is not None:
            b_sym = benchmark_symbol or "BENCHMARK"
            resolved_bench, bench_prov = _resolve_bars_and_provenance(
                b_sym,
                bars=benchmark_bars,
                timeframe=timeframe,
                adjusted=adjusted,
                lookback_bars=lookback_bars,
                as_of=as_of,
            )

        # Resolve bars for every requested symbol
        bars_by_sym: dict[str, tuple[OHLCVBar, ...]] = {}
        prov_by_sym: dict[str, dict[str, Any]] = {}
        for sym in symbol_list:
            inline_for_sym: list[dict[str, Any]] | None = None
            if isinstance(bars, dict):
                inline_for_sym = bars.get(sym) or bars.get(sym.lower())
            elif isinstance(bars, list):
                if len(symbol_list) > 1:
                    raise ValueError("Pass a {symbol: bars_list} dict when supplying inline bars for multiple symbols.")
                inline_for_sym = bars

            parsed_bars, prov = _resolve_bars_and_provenance(
                sym,
                bars=inline_for_sym,
                timeframe=timeframe,
                adjusted=adjusted,
                lookback_bars=lookback_bars,
                as_of=as_of,
            )
            bars_by_sym[sym] = parsed_bars
            prov_by_sym[sym] = prov

        group_list = (
            [groups] if isinstance(groups, str) else list(groups) if groups is not None else []
        )
        metric_list = (
            [metrics] if isinstance(metrics, str) else list(metrics) if metrics is not None else []
        )

        # When multi-symbol and rolling_correlation is requested, hoist matrix once instead of duplicating N times
        want_corr = (
            len(symbol_list) >= 2
            and (
                "rolling_correlation" in metric_list
                or "relative_cross_asset" in group_list
                or "all" in group_list
            )
        )
        per_sym_metrics = list(metric_list)
        if want_corr and "rolling_correlation" in per_sym_metrics and len(symbol_list) >= 2:
            per_sym_metrics = [m for m in per_sym_metrics if m != "rolling_correlation"]

        results_by_sym: dict[str, Any] = {}
        for sym in symbol_list:
            q_out = execute_metric_query(
                bars_by_sym[sym],
                groups=groups if not (want_corr and "relative_cross_asset" in group_list) else [
                    g for g in (list(describe_metrics_registry()["groups"].keys()) if "all" in group_list else group_list)
                    if g != "relative_cross_asset"
                ],
                metrics=(
                    per_sym_metrics
                    + (["relative_strength"] if (want_corr and "relative_cross_asset" in group_list and resolved_bench is not None and "relative_strength" not in per_sym_metrics) else [])
                )
                or None,
                params=params,
                as_of=as_of,
                detail_level=detail_level,
                benchmark_bars=resolved_bench,
                symbol=sym,
                series_map=None if want_corr else bars_by_sym,
            )
            if include_provenance:
                q_out["provenance"] = prov_by_sym[sym]
            results_by_sym[sym] = q_out

        response: dict[str, object] = {
            "symbols": symbol_list,
            "timeframe": timeframe,
            "adjusted": adjusted,
            "as_of": as_of,
            "detail_level": detail_level,
            "results": results_by_sym,
        }
        if want_corr:
            corr_params = dict((params or {}).get("rolling_correlation", {}))
            response["cross_asset_correlation"] = compute_rolling_correlation(
                bars_by_sym,
                window=int(corr_params.get("window", 60)),
                method=str(corr_params.get("method", "pearson")),
            )
        if include_provenance and bench_prov is not None:
            response["benchmark_provenance"] = bench_prov
        return response

    @server.tool()
    def evaluate_structures(
        symbol: str,
        timeframe: str = "1d",
        structures: list[dict[str, Any]] | None = None,
        bars: list[dict[str, Any]] | None = None,
        atr_period: int = 14,
        zone_multiplier: float = 0.5,
        groups: str | list[str] | None = None,
        metrics: str | list[str] | None = None,
        params: dict[str, dict[str, Any]] | None = None,
        adjusted: bool = True,
        as_of: str | None = None,
        lookback_bars: int | None = 500,
        detail_level: str = "compact",
        legacy_compat: bool = False,
        include_provenance: bool = True,
        reaction_horizons: list[int] | None = None,
        wick_threshold: float = 0.35,
        min_atr_mult: float = 0.5,
    ) -> dict[str, object]:
        """Batch-evaluate supplied structures against inline or bar-store OHLCV with hoisted bar_context and confluence clusters.

        Parameters:
        - symbol: Instrument identifier (e.g. 'NIFTY', 'BANKBEES.NS').
        - timeframe: Bar interval (default '1d').
        - structures: List of structure dicts (each with 'id', 'type', 'direction', and geometry fields).
        - bars: Optional inline OHLCV dicts. If omitted, loads from bar store with adjusted=True.
        - atr_period: Period for Wilder ATR (default 14).
        - zone_multiplier: ATR multiplier for boundary half-width (default 0.5).
        - groups: Optional composable metric group(s) from query_market_metrics to attach.
        - metrics: Optional individual metric ID(s) to attach.
        - params: Optional per-metric parameter overrides for requested groups/metrics.
        - adjusted: Adjustment flag when loading from bar store (default True).
        - as_of: Optional ISO date/datetime cutoff.
        - lookback_bars: Trailing bar limit when loading from bar store (default 500).
        - detail_level: 'compact' (default), 'standard', or 'full'.
        - legacy_compat: Include legacy duplicate fields when True (default False).
        - include_provenance: Attach PRJ-005 provenance block (default True).
        - reaction_horizons: Forward bar horizons for reaction measurement (default [1, 3, 5, 10, 20]).
        - wick_threshold: Minimum rejection wick ratio for rejection_rate (default 0.35).
        - min_atr_mult: Minimum ATR excursion multiple for multi_horizon_bounce_rate (default 0.5).

        Returns:
        Unified dictionary with hoisted bar_context, per-structure evidence, nearest levels, and confluence clusters.
        """
        if not structures:
            raise ValueError("structures list must not be empty")

        parsed_bars, prov = _resolve_bars_and_provenance(
            symbol,
            bars=bars,
            timeframe=timeframe,
            adjusted=adjusted,
            lookback_bars=lookback_bars,
            as_of=as_of,
        )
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
        horizons_tuple = tuple(reaction_horizons) if reaction_horizons is not None else (1, 3, 5, 10, 20)
        result = analyze_multi(
            request,
            reaction_horizons=horizons_tuple,
            wick_threshold=wick_threshold,
            min_atr_mult=min_atr_mult,
        )
        out = summarize_multi(
            result,
            detail_level=detail_level,
            legacy_compat=legacy_compat,
        )
        if groups is not None or metrics is not None:
            q_res = execute_metric_query(
                parsed_bars,
                groups=groups,
                metrics=metrics,
                params=params,
                as_of=as_of,
                detail_level=detail_level,
                symbol=symbol,
            )
            out["requested_metrics"] = q_res["metrics"]
        if include_provenance:
            out["provenance"] = prov
        return out

    @server.tool()
    def compute_conditional_excursion_distribution(
        symbol: str,
        condition: str | None = None,
        threshold: float | None = None,
        condition_params: dict[str, Any] | None = None,
        min_gap_bars: int = 10,
        horizons: list[int] | None = None,
        percentiles: list[int] | None = None,
        mfe_thresholds_pct: list[float] | None = None,
        mae_thresholds_pct: list[float] | None = None,
        atr_period: int = 14,
        race: dict[str, Any] | None = None,
        timeframe: str = "1d",
        adjusted: bool = True,
        as_of: str | None = None,
        lookback_bars: int | None = 1500,
        bars: list[dict[str, Any]] | None = None,
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Compute de-clustered conditional MFE/MAE distributions and optional First-Hit Race frequencies.

        Parameters:
        - symbol: Instrument identifier.
        - condition: Trigger rule ('unconditional'/None, 'rsi_gte', 'rsi_lte', 'ret_n_gte',
          'ret_n_lte', 'dist_sma_atr_gte', 'dist_sma_atr_lte', 'dist_sma_pct_gte', 'dist_sma_pct_lte').
        - threshold: Numeric threshold for condition (required when condition is set).
        - condition_params: Optional condition params (e.g. {'rsi_period': 14}, {'window': 5}, {'sma_period': 20}).
        - min_gap_bars: Minimum spacing between trigger events for de-clustering (default 10).
        - horizons: Forward bar horizons (default [5, 10, 20]).
        - percentiles: Quantiles to emit (default [25, 50, 75]).
        - mfe_thresholds_pct: MFE % exceedance thresholds (default [3.0, 5.0]).
        - mae_thresholds_pct: MAE % drawdown thresholds (default [-2.0, -3.0]).
        - atr_period: Pre-event Wilder ATR period (default 14).
        - race: Optional First-Hit Race config dict: {'horizon': 20, 'target_pct': 3.0, 'pullback_sma': 20, 'stop_pct': None}.
        - timeframe: Bar interval for DB load (default '1d').
        - adjusted: Adjustment filter for DB load (default True).
        - as_of: Optional ISO date/datetime cutoff.
        - lookback_bars: Trailing bar count (default 1500).
        - bars: Optional inline OHLCV bars; if omitted, loads from bar store.
        - include_provenance: Attach PRJ-005 provenance (default True).

        Returns:
        De-clustered event counts, base rates, MFE/MAE percentile distributions (% and pre-event ATR),
        censored counts, and First-Hit Race frequencies.
        """
        parsed_bars, prov = _resolve_bars_and_provenance(
            symbol,
            bars=bars,
            timeframe=timeframe,
            adjusted=adjusted,
            lookback_bars=lookback_bars,
            as_of=as_of,
        )
        out = calc_conditional_excursion_distribution(
            parsed_bars,
            condition=condition,
            threshold=threshold,
            condition_params=condition_params,
            min_gap_bars=min_gap_bars,
            horizons=tuple(horizons) if horizons is not None else (5, 10, 20),
            percentiles=tuple(percentiles) if percentiles is not None else (25, 50, 75),
            mfe_thresholds_pct=tuple(mfe_thresholds_pct) if mfe_thresholds_pct is not None else (3.0, 5.0),
            mae_thresholds_pct=tuple(mae_thresholds_pct) if mae_thresholds_pct is not None else (-2.0, -3.0),
            atr_period=atr_period,
            race=race,
            symbol=symbol.strip().upper(),
        )
        if include_provenance:
            out["provenance"] = prov
        return out

    @server.tool()
    def evaluate_cross_market_commodity_parity(
        gold_symbol: str = "GC=F",
        fx_symbol: str = "USDINR=X",
        silver_symbol: str | None = "SI=F",
        etf_symbols: list[str] | None = None,
        unit_grams_per_etf: dict[str, float] | None = None,
        troy_oz_grams: float = 31.1034768,
        customs_duty_pct: float = 0.06,
        gst_pct: float = 0.03,
        lookback_bars: int = 252,
        truncated_window_bars: int = 63,
        gsr_window_bars: int = 252,
        timeframe: str = "1d",
        adjusted: bool = True,
        as_of: str | None = None,
        gold_bars: list[dict[str, Any]] | None = None,
        fx_bars: list[dict[str, Any]] | None = None,
        silver_bars: list[dict[str, Any]] | None = None,
        etf_bars_map: dict[str, list[dict[str, Any]]] | None = None,
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Compute cross-market commodity landed INR parity, GSR, ETF parity spread, FX cushion, and peak-sync drawdowns.

        Parameters:
        - gold_symbol: International gold ticker (default 'GC=F').
        - fx_symbol: FX ticker (default 'USDINR=X').
        - silver_symbol: Optional international silver ticker for GSR (default 'SI=F').
        - etf_symbols: Optional list of domestic ETF symbols to load from bar store (e.g. ['GOLDBEES.NS', 'TATAGOLD.NS']).
        - unit_grams_per_etf: Optional dict mapping ETF symbol -> physical grams per ETF unit.
        - troy_oz_grams: Grams per troy ounce (default 31.1034768).
        - customs_duty_pct: Customs duty + AIDC fraction (default 0.06).
        - gst_pct: GST fraction (default 0.03).
        - lookback_bars: Full aligned bar window (default 252; guards against continuous roll truncation).
        - truncated_window_bars: Comparison shorter roll window (default 63).
        - gsr_window_bars: Lookback for Gold-to-Silver Ratio stats (default 252).
        - timeframe: Bar interval (default '1d').
        - adjusted: Adjustment flag for DB load (default True).
        - as_of: Optional ISO date/datetime cutoff.
        - gold_bars / fx_bars / silver_bars / etf_bars_map: Optional inline OHLCV overrides.
        - include_provenance: Attach PRJ-005 provenance per series (default True).

        Returns:
        Landed INR/g and INR/10g parity, GSR stats, ETF premium/discount %, FX cushion %, and full vs truncated drawdowns.
        """
        fetch_limit = max(lookback_bars, gsr_window_bars) + 30
        provenance_map: dict[str, Any] = {}

        parsed_gold, p_gold = _resolve_bars_and_provenance(
            gold_symbol,
            bars=gold_bars,
            timeframe=timeframe,
            adjusted=adjusted,
            lookback_bars=fetch_limit,
            as_of=as_of,
        )
        provenance_map[gold_symbol.strip().upper()] = p_gold

        parsed_fx, p_fx = _resolve_bars_and_provenance(
            fx_symbol,
            bars=fx_bars,
            timeframe=timeframe,
            adjusted=adjusted,
            lookback_bars=fetch_limit,
            as_of=as_of,
        )
        provenance_map[fx_symbol.strip().upper()] = p_fx

        parsed_silver: tuple[OHLCVBar, ...] | None = None
        if silver_bars is not None:
            parsed_silver, p_silver = _resolve_bars_and_provenance(
                silver_symbol or "SILVER",
                bars=silver_bars,
                timeframe=timeframe,
                adjusted=adjusted,
                lookback_bars=fetch_limit,
                as_of=as_of,
            )
            provenance_map[(silver_symbol or "SILVER").strip().upper()] = p_silver
        elif silver_symbol:
            s_loaded, p_silver = _resolve_bars_and_provenance(
                silver_symbol,
                bars=None,
                timeframe=timeframe,
                adjusted=adjusted,
                lookback_bars=fetch_limit,
                as_of=as_of,
                allow_empty=True,
            )
            if s_loaded:
                parsed_silver = s_loaded
                provenance_map[silver_symbol.strip().upper()] = p_silver

        resolved_etfs: dict[str, tuple[OHLCVBar, ...]] = {}
        if etf_bars_map:
            for sym, raw_list in etf_bars_map.items():
                norm_e = sym.strip().upper()
                eb, ep = _resolve_bars_and_provenance(
                    norm_e,
                    bars=raw_list,
                    timeframe=timeframe,
                    adjusted=adjusted,
                    lookback_bars=fetch_limit,
                    as_of=as_of,
                )
                resolved_etfs[norm_e] = eb
                provenance_map[norm_e] = ep
        if etf_symbols:
            for sym in etf_symbols:
                norm_e = sym.strip().upper()
                if norm_e in resolved_etfs:
                    continue
                eb, ep = _resolve_bars_and_provenance(
                    norm_e,
                    bars=None,
                    timeframe=timeframe,
                    adjusted=adjusted,
                    lookback_bars=fetch_limit,
                    as_of=as_of,
                )
                resolved_etfs[norm_e] = eb
                provenance_map[norm_e] = ep

        norm_grams = (
            {k.strip().upper(): float(v) for k, v in unit_grams_per_etf.items()}
            if unit_grams_per_etf
            else None
        )
        out = calc_cross_market_commodity_parity(
            gold_bars=parsed_gold,
            fx_bars=parsed_fx,
            silver_bars=parsed_silver,
            etf_bars_map=resolved_etfs or None,
            unit_grams_per_etf=norm_grams,
            troy_oz_grams=troy_oz_grams,
            customs_duty_pct=customs_duty_pct,
            gst_pct=gst_pct,
            lookback_bars=lookback_bars,
            truncated_window_bars=truncated_window_bars,
            gsr_window_bars=gsr_window_bars,
        )
        if include_provenance:
            out["provenance"] = provenance_map
        return out

    @server.tool()
    def compute_position_payoff_ladder(
        symbol: str | None = None,
        open_quantity: float | None = None,
        cost_basis: float | None = None,
        current_price: float | None = None,
        milestone_levels: list[dict[str, Any] | float] | None = None,
        portfolio_id: str | None = None,
        atr_value: float | None = None,
        atr_period: int = 14,
        intended_stop_price: float | None = None,
        chandelier_window: int = 22,
        chandelier_atr_mult: float = 3.0,
        tick_size: float = 0.05,
        buffer_atr_mult: float = 0.25,
        stop_buffer_ticks: int = 2,
        timeframe: str = "1d",
        adjusted: bool = True,
        lookback_bars: int | None = 300,
        bars: list[dict[str, Any]] | None = None,
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Compute position payoff ladder, Chandelier ATR trailing stop, and tick-aligned SL-L order buffer.

        Accepts either explicit pure inputs (open_quantity, cost_basis, current_price) OR resolves
        open FIFO position quantities/cost from PortfolioBackend when symbol is supplied.

        Parameters:
        - symbol: Optional instrument symbol (used for portfolio lookup and/or bar-store OHLCV load).
        - open_quantity: Open unit count (resolved from portfolio if omitted).
        - cost_basis: Blended FIFO cost per unit (resolved from portfolio if omitted).
        - current_price: Current price (resolved from latest bar or portfolio if omitted).
        - milestone_levels: List of prices or {'label': str, 'price': float} dicts (auto-derives cost, SMA20, 20D/252D extrema if omitted).
        - portfolio_id: Optional portfolio ID filter when resolving position from PortfolioBackend.
        - atr_value: Optional explicit ATR value (computed from bars if omitted).
        - atr_period: Wilder ATR period (default 14).
        - intended_stop_price: Optional stop reference for downside risk and SL-L buffer (defaults to Chandelier long stop if bars suffice).
        - chandelier_window: Lookback window for Chandelier highest-high/lowest-low (default 22).
        - chandelier_atr_mult: ATR multiple for Chandelier stop (default 3.0).
        - tick_size: Exchange tick size for trigger/limit rounding (default 0.05).
        - buffer_atr_mult: ATR multiple for SL-L trigger-to-limit buffer (default 0.25).
        - stop_buffer_ticks: Minimum tick buffer for SL-L limit price (default 2).
        - timeframe / adjusted / lookback_bars / bars: Optional bar source settings.
        - include_provenance: Attach PRJ-005 provenance if bars were resolved (default True).

        Returns:
        Position snapshot, optional atr_trailing_stop, optional execution_order_buffer, and sorted payoff_ladder.
        """
        norm_sym = symbol.strip().upper() if symbol else None
        pos_ctx: dict[str, Any] | None = None
        if open_quantity is None or cost_basis is None:
            if not norm_sym:
                raise ValueError("Provide either (open_quantity, cost_basis) or symbol to resolve open position.")
            pos_ctx = _get_backend().get_position_context(
                norm_sym, portfolio_id=portfolio_id, include_lots=False
            )
            if open_quantity is None:
                open_quantity = float(pos_ctx.get("total_open_quantity") or 0.0)
            if cost_basis is None:
                cost_basis = float(pos_ctx.get("blended_cost_basis") or 0.0)
            if current_price is None and pos_ctx.get("current_market_price") is not None:
                current_price = float(pos_ctx["current_market_price"])

        parsed_bars: tuple[OHLCVBar, ...] = ()
        prov: dict[str, Any] | None = None
        if bars is not None or norm_sym is not None:
            parsed_bars, prov = _resolve_bars_and_provenance(
                norm_sym or "POSITION",
                bars=bars,
                timeframe=timeframe,
                adjusted=adjusted,
                lookback_bars=lookback_bars,
                allow_empty=True,
            )

        if current_price is None:
            if parsed_bars:
                current_price = float(parsed_bars[-1].close)
            else:
                raise ValueError("current_price is required when no bars or portfolio market price are available.")

        out = calc_position_payoff_ladder(
            open_quantity=float(open_quantity),
            cost_basis=float(cost_basis),
            current_price=float(current_price),
            milestone_levels=milestone_levels,
            bars=parsed_bars if parsed_bars else None,
            atr_value=atr_value,
            atr_period=atr_period,
            intended_stop_price=intended_stop_price,
            chandelier_window=chandelier_window,
            chandelier_atr_mult=chandelier_atr_mult,
            tick_size=tick_size,
            buffer_atr_mult=buffer_atr_mult,
            stop_buffer_ticks=stop_buffer_ticks,
            symbol=norm_sym,
        )
        if pos_ctx is not None:
            out["portfolio_source"] = {
                "portfolio_id": pos_ctx.get("portfolio_id"),
                "holding_days": pos_ctx.get("holding_days"),
                "tax_holding_window": pos_ctx.get("tax_holding_window"),
            }
        if include_provenance and prov is not None and prov.get("bar_count", 0) > 0:
            out["provenance"] = prov
        return out

    @server.tool()
    def scan_active_portfolio_structure_snapshot(
        portfolio_id: str | None = None,
        symbols: list[str] | None = None,
        include_lots: bool = False,
        sma_periods: list[int] | None = None,
        ema_periods: list[int] | None = None,
        rsi_period: int = 14,
        atr_period: int = 14,
        swing_windows: list[int] | None = None,
        zone_multiplier: float = 0.5,
        timeframe: str = "1d",
        adjusted: bool = True,
        lookback_bars: int = 300,
        bars_by_symbol: dict[str, list[dict[str, Any]]] | None = None,
        detail_level: str = "compact",
    ) -> dict[str, object]:
        """Batch-scan active FIFO portfolio holdings with technical indicators and 20D/60D swing high/low structure hold_rates.

        Parameters:
        - portfolio_id: Optional portfolio ID filter.
        - symbols: Optional subset of open symbols to evaluate.
        - include_lots: Include open lot arrays in response (default False for compact context).
        - sma_periods: Configurable SMA periods (default [20, 50, 200]).
        - ema_periods: Configurable EMA periods (default [9, 21]).
        - rsi_period: Wilder RSI period (default 14).
        - atr_period: Wilder ATR period (default 14).
        - swing_windows: Trailing windows for automatic swing high/low structures (default [20, 60]).
        - zone_multiplier: ATR half-width multiplier for swing S/R zones (default 0.5).
        - timeframe / adjusted / lookback_bars: Bar store loading parameters (default '1d', True, 300).
        - bars_by_symbol: Optional inline {symbol: bars_list} overrides.
        - detail_level: 'compact' (default), 'standard', or 'full'.

        Returns:
        Portfolio-level totals plus per-holding FIFO cost basis, breakeven_required_pct, holding_days,
        requested technicals (RSI, SMA/EMA, ATR, Rank252), and 20D/60D swing high/low hold_rates.
        """
        open_resp = _get_backend().get_open_positions(
            portfolio_id=portfolio_id, include_lots=include_lots
        )
        raw_positions = list(open_resp.get("positions", []))
        sym_filter = {s.strip().upper() for s in symbols} if symbols else None

        sma_p = list(sma_periods) if sma_periods is not None else [20, 50, 200]
        ema_p = list(ema_periods) if ema_periods is not None else [9, 21]
        swing_w = list(swing_windows) if swing_windows is not None else [20, 60]
        norm_inline = (
            {k.strip().upper(): v for k, v in bars_by_symbol.items()}
            if bars_by_symbol
            else {}
        )

        scanned: list[dict[str, Any]] = []
        for pos in raw_positions:
            sym = str(pos.get("symbol", "")).strip().upper()
            if not sym:
                continue
            if sym_filter is not None and sym not in sym_filter:
                continue

            inline_bars = norm_inline.get(sym)
            parsed_bars, prov = _resolve_bars_and_provenance(
                sym,
                bars=inline_bars,
                timeframe=timeframe,
                adjusted=adjusted,
                lookback_bars=lookback_bars,
                allow_empty=True,
            )

            qty = float(pos.get("total_open_quantity") or 0.0)
            cost_basis = float(pos.get("blended_cost_basis") or 0.0)
            cur_price = pos.get("current_market_price")
            if cur_price is None and parsed_bars:
                cur_price = float(parsed_bars[-1].close)
            breakeven_pct = pos.get("breakeven_required_pct")
            if breakeven_pct is None and cur_price and float(cur_price) > 0.0 and qty > 0.0:
                breakeven_pct = round(((cost_basis / float(cur_price)) - 1.0) * 100.0, 2)

            item: dict[str, Any] = {
                "symbol": sym,
                "asset_name": pos.get("asset_name", sym),
                "portfolio_id": pos.get("portfolio_id"),
                "total_open_quantity": qty,
                "blended_cost_basis": cost_basis,
                "total_invested_cost": pos.get("total_invested_cost"),
                "current_market_price": cur_price,
                "current_market_value": pos.get("current_market_value"),
                "unrealized_pnl": pos.get("unrealized_pnl"),
                "unrealized_pnl_percent": pos.get("unrealized_pnl_percent"),
                "breakeven_required_pct": breakeven_pct,
                "holding_days": pos.get("holding_days"),
                "tax_holding_window": pos.get("tax_holding_window"),
                "provenance": prov,
                "technicals": None,
                "swing_structures": None,
                "limitations": [],
            }
            if include_lots and "lots" in pos:
                item["lots"] = pos["lots"]

            if not parsed_bars:
                item["limitations"].append("no_bars_available_in_store")
                scanned.append(item)
                continue

            q_out = execute_metric_query(
                parsed_bars,
                metrics=[
                    "price_summary",
                    "returns",
                    "sma",
                    "ema",
                    "ma_alignment",
                    "rsi",
                    "atr",
                    "range_percentiles",
                    "swing_levels",
                    "volume_ratio",
                    "volume_guards",
                ],
                params={
                    "sma": {"periods": sma_p, "atr_period": atr_period},
                    "ema": {"periods": ema_p},
                    "rsi": {"period": rsi_period},
                    "atr": {"period": atr_period},
                    "range_percentiles": {"windows": [20, 60, 252]},
                    "swing_levels": {"windows": swing_w},
                },
                detail_level=detail_level,
                symbol=sym,
            )
            m_map = q_out["metrics"]
            item["technicals"] = {
                "price_summary": m_map.get("price_summary"),
                "returns": m_map.get("returns"),
                "sma": m_map.get("sma"),
                "ema": m_map.get("ema"),
                "ma_alignment": m_map.get("ma_alignment"),
                "rsi": m_map.get("rsi"),
                "atr": m_map.get("atr"),
                "rank_252": (m_map.get("range_percentiles") or {}).get("percentiles", {}).get("252"),
                "range_percentiles": (m_map.get("range_percentiles") or {}).get("percentiles"),
                "volume_ratio": m_map.get("volume_ratio"),
                "volume_guards": m_map.get("volume_guards"),
            }
            if q_out.get("limitations"):
                item["limitations"].extend(q_out["limitations"])

            # Auto-evaluate 20D/60D swing high (RESISTANCE) and swing low (SUPPORT) structures
            atr_val = (m_map.get("atr") or {}).get("atr")
            is_nav = bool(prov.get("is_nav_instrument"))
            swing_data = (m_map.get("swing_levels") or {}).get("windows", {})
            auto_structs: list[StructureDefinition] = []
            for w in swing_w:
                w_info = swing_data.get(str(w))
                if not isinstance(w_info, dict):
                    continue
                sh = w_info.get("swing_high")
                sl = w_info.get("swing_low")
                if sh is not None and float(sh) > 0.0:
                    auto_structs.append(
                        HorizontalStructure(
                            structure_id=f"swing_{w}d_high",
                            direction=StructureDirection.RESISTANCE,
                            anchor_price=float(sh),
                        )
                    )
                if sl is not None and float(sl) > 0.0:
                    auto_structs.append(
                        HorizontalStructure(
                            structure_id=f"swing_{w}d_low",
                            direction=StructureDirection.SUPPORT,
                            anchor_price=float(sl),
                        )
                    )

            if is_nav or atr_val is None or float(atr_val) <= 0.0 or not auto_structs:
                if is_nav or atr_val is None or float(atr_val) <= 0.0:
                    item["limitations"].append("nav_or_zero_atr_skipped_swing_structure_zones")
            else:
                req = AnalysisRequest(
                    symbol=sym,
                    timeframe=timeframe,
                    structures=tuple(auto_structs),
                    bars=parsed_bars,
                    zone_configurations=(ZoneConfiguration(atr_period=atr_period, multiplier=zone_multiplier),),
                )
                multi_res = analyze_multi(req)
                multi_sum = summarize_multi(multi_res, detail_level="compact", legacy_compat=False)
                swing_summary: dict[str, Any] = {}
                for s_entry in multi_sum.get("structures", []):
                    sid = str(s_entry["structure_id"])
                    swing_summary[sid] = {
                        "direction": s_entry["direction"],
                        "level": s_entry["reference_level"],
                        "distance_percent": s_entry["proximity"]["distance_percent"],
                        "distance_atr": s_entry["proximity"]["distance_atr"],
                        "position": s_entry["proximity"]["position"],
                        "touch_count": s_entry["interactions"]["touch_count"],
                        "hold_rate": s_entry["rejection_and_bounce"]["hold_rate"],
                        "rejection_rate": s_entry["rejection_and_bounce"]["rejection_rate"],
                        "reaction_3_bar_percent": s_entry["rejection_and_bounce"]["reaction_3_bar_percent"],
                    }
                item["swing_structures"] = swing_summary

            if not item["limitations"]:
                del item["limitations"]
            scanned.append(item)

        return {
            "portfolio_id": portfolio_id,
            "timeframe": timeframe,
            "adjusted": adjusted,
            "open_position_count": len(scanned),
            "total_invested_cost": open_resp.get("total_invested_cost"),
            "total_market_value": open_resp.get("total_market_value"),
            "total_unrealized_pnl": open_resp.get("total_unrealized_pnl"),
            "total_unrealized_pnl_percent": open_resp.get("total_unrealized_pnl_percent"),
            "positions": scanned,
        }

    # 4. Legacy-Compatible Structure & Entry Audit Tools (all 13 legacy names preserved)
    @server.tool()
    def evaluate_market_structure(
        symbol: str,
        timeframe: str = "1d",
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
        adjusted: bool = True,
        as_of: str | None = None,
        lookback_bars: int | None = 500,
        detail_level: str = "standard",
        legacy_compat: bool = False,
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Evaluate a single supplied market structure (horizontal, trendline, channel, regression, or zone) against OHLCV bars.

        Parameters:
        - symbol: Instrument identifier (e.g. 'NIFTY', 'AAPL').
        - timeframe: Bar interval (e.g. '1d', '1h', '15m').
        - structure_type: 'horizontal', 'trendline', 'parallel_channel', 'regression_channel', or 'zone'.
        - direction: 'support', 'resistance', or 'two_way'.
        - anchor_price: Anchor level for horizontal structures.
        - point_a, point_b: Dicts with 'timestamp' and 'price' for trendlines/channels.
        - channel_width: Width offset between rails for parallel channels.
        - price_low, price_high: Price bounds for price zones.
        - regression_lookback: Lookback bars for linear regression OLS fit.
        - regression_band_mult: Standard deviation multiplier for regression channel bands.
        - bars: Optional inline OHLCV dicts; if omitted, loads from bar store.
        - atr_period: Period for Wilder ATR (default 14).
        - zone_multiplier: ATR multiplier for boundary half-width (default 0.5).
        - adjusted / as_of / lookback_bars: Bar store query parameters.
        - detail_level: 'compact', 'standard' (default), or 'full'.
        - legacy_compat: Emit legacy observations block when True (default False).
        - include_provenance: Attach PRJ-005 provenance block (default True).

        Returns:
        Structured dictionary with proximity, interactions_summary, rejection_and_bounce,
        penetration_and_break, volume_and_activity, and trajectory deltas.
        """
        parsed_bars, prov = _resolve_bars_and_provenance(
            symbol,
            bars=bars,
            timeframe=timeframe,
            adjusted=adjusted,
            lookback_bars=lookback_bars,
            as_of=as_of,
        )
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
        out = summarize(
            request,
            analyze(request),
            detail_level=detail_level,
            legacy_compat=legacy_compat,
        )
        if include_provenance:
            out["provenance"] = prov
        return out

    @server.tool()
    def audit_trade_entry(
        symbol: str,
        entry_price: float,
        entry_date: str,
        bars: list[dict[str, Any]] | None = None,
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
        adjusted: bool = True,
        detail_level: str = "standard",
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Audit a trade entry by evaluating range percentiles, moving averages, momentum, candle anatomy, and configurable thresholds.

        Parameters:
        - symbol: Instrument identifier.
        - entry_price: Execution price of the lot.
        - entry_date: Date of the entry (e.g. '2026-02-25').
        - bars: Optional historical OHLCV bars up to and including entry_date; if omitted, loads from bar store.
        - structure_level: Optional technical level referenced at entry.
        - structure_direction: 'support' or 'resistance'.
        - stated_reason: Optional rationale string recorded at entry.
        - atr_period / range_windows / momentum_windows / sma_periods / volume_baseline_period: Configurable lookback windows.
        - upper_range_threshold / lower_range_threshold / momentum_negative_threshold / wick_defense_threshold / volume_expansion_threshold / structure_proximity_atr_threshold: Parametric boundary thresholds.
        - adjusted: Adjustment flag for bar store load (default True).
        - detail_level: 'compact', 'standard' (default), or 'full'.
        - include_provenance: Attach PRJ-005 provenance (default True).

        Returns:
        Structured entry audit dictionary with range percentiles, SMA distances, momentum, anatomy, and threshold flags.
        """
        parsed_bars, prov = _resolve_bars_and_provenance(
            symbol,
            bars=bars,
            timeframe="1d",
            adjusted=adjusted,
            lookback_bars=None,
            as_of=None,
        )
        direction = (
            StructureDirection.RESISTANCE
            if structure_direction.lower() in {"res", "resistance"}
            else StructureDirection.SUPPORT
        )
        cfg = _build_diagnostic_config(
            range_windows=range_windows,
            momentum_windows=momentum_windows,
            sma_periods=sma_periods,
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
        out = summarize_entry_audit(result, detail_level=detail_level)
        if include_provenance:
            out["provenance"] = prov
        return out

    @server.tool()
    def audit_lot_entry(
        lot_id: str | None = None,
        symbol: str | None = None,
        entry_date: str | None = None,
        entry_price: float | None = None,
        stated_reason: str | None = None,
        bars: list[dict[str, Any]] | None = None,
        structure_level: float | None = None,
        structure_direction: str = "support",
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
        adjusted: bool = True,
        detail_level: str = "standard",
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Audit a recorded entry lot directly by lot_id or explicit entry parameters without look-ahead bias.

        Strictly truncates historical bars at <= entry_date and raises ValueError if no bars exist on or before entry_date.

        Parameters:
        - lot_id: Optional lot ID resolved via PortfolioBackend.
        - symbol / entry_date / entry_price / stated_reason: Explicit entry attributes (used if lot_id omitted).
        - bars: Optional historical OHLCV bars; if omitted, loads from bar store up to entry_date.
        - structure_level / structure_direction: Optional reference level and side.
        - atr_period / range_windows / momentum_windows / sma_periods / volume_baseline_period: Configurable lookback parameters.
        - upper_range_threshold / lower_range_threshold / momentum_negative_threshold / wick_defense_threshold / volume_expansion_threshold / structure_proximity_atr_threshold: Parametric threshold boundaries.
        - adjusted: Adjustment flag for bar store load (default True).
        - detail_level: 'compact', 'standard' (default), or 'full'.
        - include_provenance: Attach PRJ-005 provenance (default True).

        Returns:
        Standardized entry audit measurements, range percentiles, moving average distances, and premise checks.
        """
        sym = symbol
        e_date = entry_date
        e_price = entry_price
        reason = stated_reason

        if lot_id:
            lot_row = _get_backend().get_lot_by_id(lot_id)
            if not lot_row:
                raise ValueError(f"Lot {lot_id} was not found in storage")
            sym = str(lot_row["symbol"])
            e_date = str(lot_row["entry_date"])
            e_price = float(lot_row["entry_price"])
            reason = str(lot_row["note"]) if lot_row.get("note") else reason

        if not sym or not e_date or e_price is None:
            raise ValueError(
                "symbol, entry_date, and entry_price must be provided directly or resolved via lot_id"
            )

        entry_dt = date.fromisoformat(str(e_date).strip()[:10])
        parsed_bars, prov = _resolve_bars_and_provenance(
            sym,
            bars=bars,
            timeframe="1d",
            adjusted=adjusted,
            lookback_bars=None,
            as_of=entry_dt.isoformat(),
            allow_empty=True,
        )
        surrounding_bars = tuple(b for b in parsed_bars if b.timestamp.date() <= entry_dt)
        if not surrounding_bars:
            raise ValueError(
                f"No historical bars available on or before entry_date {entry_dt.isoformat()} for {sym}; "
                "cannot audit entry without look-ahead bias."
            )

        direction = (
            StructureDirection.RESISTANCE
            if structure_direction.lower() in {"res", "resistance"}
            else StructureDirection.SUPPORT
        )
        cfg = _build_diagnostic_config(
            range_windows=range_windows,
            momentum_windows=momentum_windows,
            sma_periods=sma_periods,
            volume_baseline_period=volume_baseline_period,
            upper_range_threshold=upper_range_threshold,
            lower_range_threshold=lower_range_threshold,
            momentum_negative_threshold=momentum_negative_threshold,
            wick_defense_threshold=wick_defense_threshold,
            volume_expansion_threshold=volume_expansion_threshold,
            structure_proximity_atr_threshold=structure_proximity_atr_threshold,
        )
        res = audit_entry(
            symbol=sym,
            entry_price=e_price,
            entry_date=e_date,
            bars=surrounding_bars,
            structure_level=structure_level,
            structure_direction=direction,
            stated_reason=reason,
            atr_period=atr_period,
            config=cfg,
        )
        out = summarize_entry_audit(res, detail_level=detail_level)
        if include_provenance:
            out["provenance"] = prov
        return out

    @server.tool()
    def get_range_extrema_diagnostics(
        symbol: str,
        bars: list[dict[str, Any]] | None = None,
        lookback_bars: int | None = None,
        adjusted: bool = True,
        as_of: str | None = None,
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Compute 52-week High/Low, All-Time High/Low, moving average alignment, Wilder ATR, and volume expansion.

        Parameters:
        - symbol: Instrument identifier (e.g. 'BANKBEES.NS', '^NSEI').
        - bars: Optional inline OHLCV bars; if omitted, loads from bar store.
        - lookback_bars: Optional trailing bar limit (e.g. 252).
        - adjusted: Adjustment flag for bar store load (default True).
        - as_of: Optional ISO date cutoff.
        - include_provenance: Attach PRJ-005 provenance (default True).

        Returns:
        Structured extrema points, occurrence dates, SMA 20/50/200 distances, Wilder ATR, and volume ratios.
        """
        parsed_bars, prov = _resolve_bars_and_provenance(
            symbol,
            bars=bars,
            timeframe="1d",
            adjusted=adjusted,
            lookback_bars=None,
            as_of=as_of,
        )
        out = compute_range_extrema_and_diagnostics(
            parsed_bars, lookback_bars=lookback_bars
        )
        if include_provenance:
            out["provenance"] = prov
        return out

    @server.tool()
    def evaluate_breakout_profile(
        symbol: str,
        candidate_levels: list[float],
        bars: list[dict[str, Any]] | None = None,
        zone_atr_mult: float = 0.5,
        adjusted: bool = True,
        as_of: str | None = None,
        lookback_bars: int | None = 3000,
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Evaluate candidate horizontal levels for consecutive closes, rejection wicks, false breakouts, and volume ratios.

        Parameters:
        - symbol: Instrument identifier.
        - candidate_levels: List of price levels to evaluate (e.g. [640.0, 650.0]).
        - bars: Optional inline OHLCV bars; if omitted, loads from bar store.
        - zone_atr_mult: Half-width ATR multiplier for zone tolerance (default 0.5).
        - adjusted / as_of / lookback_bars: Bar store query parameters.
        - include_provenance: Attach PRJ-005 provenance (default True).

        Returns:
        Structured empirical profile for each level sorted by proximity.
        """
        if not candidate_levels:
            raise ValueError("candidate_levels list must not be empty")

        parsed_bars, prov = _resolve_bars_and_provenance(
            symbol,
            bars=bars,
            timeframe="1d",
            adjusted=adjusted,
            lookback_bars=lookback_bars,
            as_of=as_of,
        )
        out = evaluate_breakout_profile_for_levels(
            symbol=symbol,
            candidate_levels=candidate_levels,
            bars=parsed_bars,
            zone_atr_mult=zone_atr_mult,
        )
        if include_provenance:
            out["provenance"] = prov
        return out

    @server.tool()
    def analyze_macro_cycle(
        symbol_or_index: str,
        bars: list[dict[str, Any]] | None = None,
        period_years: int = 5,
        scale_factor: float = 1.0,
        adjusted: bool = True,
        as_of: str | None = None,
        include_provenance: bool = True,
    ) -> dict[str, object]:
        """Analyze multi-year secular cycles, calendar-year extrema, and swing sequences (HH, LH, HL, LL).

        Parameters:
        - symbol_or_index: Identifier of instrument or index (e.g. '^CNXREALTY', 'NIFTY', 'MOREALTY.NS').
        - bars: Optional inline OHLCV bars; if omitted, loads from bar store.
        - period_years: Lookback span in calendar years (default 5).
        - scale_factor: Multiplier to scale index points to ETF unit values (default 1.0).
        - adjusted / as_of: Bar store query parameters.
        - include_provenance: Attach PRJ-005 provenance (default True).

        Returns:
        Calendar-year extrema, peak/trough swing sequences, and secular cycle drawdowns.
        """
        parsed_bars, prov = _resolve_bars_and_provenance(
            symbol_or_index,
            bars=bars,
            timeframe="1d",
            adjusted=adjusted,
            lookback_bars=None,
            as_of=as_of,
        )
        out = analyze_macro_cycle_and_swings(
            symbol_or_index=symbol_or_index,
            bars=parsed_bars,
            period_years=period_years,
            scale_factor=scale_factor,
        )
        if include_provenance:
            out["provenance"] = prov
        return out

    # 5. PRJ-006 Delegated Portfolio, Alert & Feedback Tools
    @server.tool()
    def get_portfolio_position_context(
        symbol: str,
        portfolio_id: str | None = None,
        include_lots: bool = True,
    ) -> dict[str, object]:
        """Inspect active FIFO lots, blended cost basis, invested cost, unrealized P&L, breakeven %, and holding days.

        Delegates to PortfolioBackend (HTTP API when PORTFOLIO_API_URL is set, else SqliteCompatBackend).

        Parameters:
        - symbol: Instrument identifier (e.g. 'BANKBEES.NS', 'MOREALTY.NS', 'RELIANCE.NS').
        - portfolio_id: Optional portfolio ID filter. If omitted, aggregates across portfolios.
        - include_lots: Include detailed open lots and sales arrays (default True).

        Returns:
        FIFO open quantity, blended cost, current market price with PRJ-005 provenance & .BO NAV guards,
        breakeven_required_pct, holding_days, tax_holding_window, and stated_theses.
        """
        return _get_backend().get_position_context(
            symbol=symbol, portfolio_id=portfolio_id, include_lots=include_lots
        )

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
        """Record an executed sale / position exit into the portfolio ledger via PortfolioBackend.

        Parameters:
        - symbol: Instrument identifier (e.g. 'BANKBEES.NS').
        - quantity: Number of units sold.
        - sale_price: Unit execution price.
        - sold_at: Optional ISO timestamp with timezone (defaults to current UTC).
        - fees: Transaction fees or brokerage (default 0.0).
        - portfolio_id: Optional portfolio ID; when omitted, resolves the unique portfolio holding sufficient open quantity.
        - note: Execution note detailing trigger condition and timestamp.

        Returns:
        Structured confirmation with sale_id, gross/net proceeds, FIFO entry cost, realized P&L, and remaining open quantity.
        """
        return _get_backend().record_exit(
            symbol=symbol,
            quantity=quantity,
            sale_price=sale_price,
            sold_at=sold_at,
            fees=fees,
            portfolio_id=portfolio_id,
            note=note,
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
        """Create a declarative price/volatility condition alert via PortfolioBackend.

        Parameters:
        - symbol: Instrument identifier.
        - trigger_type: One of 'price_above', 'price_below', 'trailing_stop', 'atr_band', 'consecutive_breaches', 'volume_spike'.
        - target_value: Target level, threshold multiple, or reference boundary.
        - action_message: Descriptive note recorded on trigger (e.g. 'Price crossed 640.0 boundary threshold').
        - secondary_value: Optional secondary parameter (e.g. ATR band width, trailing %, streak bars, volume window).
        - severity: 'info', 'medium', 'high', or 'critical' (default 'high').
        - portfolio_id: Optional associated portfolio ID.
        - tags: Comma-separated tags.

        Returns:
        Persisted alert record.
        """
        return _get_backend().create_alert(
            symbol=symbol,
            trigger_type=trigger_type,
            target_value=target_value,
            action_message=action_message,
            secondary_value=secondary_value,
            severity=severity,
            portfolio_id=portfolio_id,
            tags=tags,
        )

    @server.tool()
    def evaluate_investment_alerts(
        symbol: str | None = None,
    ) -> dict[str, object]:
        """Evaluate active alerts against latest adjusted market bars via PortfolioBackend.

        Parameters:
        - symbol: Optional symbol filter. If omitted, evaluates all active alerts.

        Returns:
        Summary with total_evaluated, triggered_count, triggered_alerts, and active_alerts.
        """
        return _get_backend().evaluate_alerts(symbol=symbol)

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
        """Record structured feedback, bug reports, feature requests, strategy notes, or plans via PortfolioBackend.

        Parameters:
        - category: One of 'bug', 'feature', 'strategy', 'idea', 'plan', 'other'.
        - title: Short descriptive title (1 to 200 chars).
        - description: Detailed technical description.
        - source: Origin identifier (default 'model_finding').
        - endpoint: Associated tool or endpoint name.
        - priority: 'low', 'medium', 'high', or 'critical' (default 'medium').
        - tags: Comma-separated tags.
        - metadata: Optional supplementary JSON dictionary.

        Returns:
        Persisted feedback record.
        """
        return _get_backend().record_feedback(
            category=category,
            title=title,
            description=description,
            source=source,
            endpoint=endpoint,
            priority=priority,
            tags=tags,
            metadata=metadata,
        )

    @server.tool()
    def get_system_feedback_summary(
        category: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> dict[str, object]:
        """Retrieve consolidated feedback statistics, active bugs, feature backlog, strategies, and plans.

        Parameters:
        - category: Optional category filter ('bug', 'feature', 'strategy', 'idea', 'plan', 'other').
        - status: Optional status filter ('open', 'triaged', 'in_progress', 'resolved', 'deferred').
        - limit: Maximum number of recent entries to return (default 50).

        Returns:
        Structured feedback counts and filtered entries.
        """
        return _get_backend().get_feedback_summary(
            category=category, status=status, limit=limit
        )

    return server


def _ensure_stdio_streams() -> None:
    """Guard against ``pythonw.exe`` / windowless hosts where stdout/stderr are None."""
    import sys

    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main() -> None:
    _ensure_stdio_streams()
    config = get_server_config()
    create_server(config).run(transport=config.transport)


if __name__ == "__main__":
    main()
