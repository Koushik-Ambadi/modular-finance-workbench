# Market-structure MCP tool contract

Status: composable 19-tool MCP adapter supporting metric discovery, parameterized metric/group queries, unified multi-geometry structure evaluation with hoisted `bar_context`, conditional excursions, cross-market commodity parity, position payoff ladders, active portfolio structure scanning, and PRJ-006 delegated portfolio/alert/feedback tools. Exposed via stdio or local Streamable HTTP (`http://127.0.0.1:8765/mcp`, health probe at `/health`). Public ingress and reverse-proxy routing are handled by the separate dedicated tunnel/reverse-proxy project.
Created: 2026-11-07
Updated: 2026-12-15
Update trigger: tool inputs, output schema, backend boundary, or transport behavior changes.
Source of truth for: MCP boundary, tool signatures, bar-store provenance, and compact response shape.
Does not own: metric formulas (see `docs/metrics/`) or portfolio accounting internals (`portfolio-analytics/`).

## Governance & Architecture Boundaries

- **PRJ-001 (Pure Mathematical Facts)**: Software outputs, schemas, instructions, resources, and prompts strictly emit empirical counts, ratios, percentiles, ATR distances, and explicit bounds—never trade decisions, price targets, or qualitative labels.
- **PRJ-005 (Bar Store & Provenance)**: `_load_bars_from_db` strictly filters `symbol = ? AND interval = ? AND adjusted = ?` (default `adjusted=1`), queries newest `N` bars (`ORDER BY date DESC LIMIT N` reversed to chronological ASC), and attaches `{symbol, source, interval, adjusted, earliest_bar, latest_bar, fetched_at, bar_count, is_stale, is_nav_instrument, has_volume_data, zero_volume_bar_count_20d}`. All structure and metric tools accept inline `bars` OR auto-load by `symbol` from the bar store (`MSEE_BARS_DB_PATH` / `FEEDBACK_DB_PATH` / `PORTFOLIO_ANALYTICS_DB_PATH`).
- **PRJ-006 (Product Separation via `PortfolioBackend`)**: Pure structure paths execute zero portfolio SQL or DDL. Portfolio, alert, and feedback tools delegate through `PortfolioBackend` (`portfolio_backend.py`):
  - `HttpPortfolioBackend(base_url)`: active when `PORTFOLIO_API_URL` (or `MSEE_PORTFOLIO_API_URL`) is set; calls `portfolio-analytics` HTTP endpoints (`/api/portfolios/position-context`, `/api/portfolios/open-positions`, `/api/portfolios/{id}/sales`, `/api/alerts`, `/api/alerts/evaluate`, `/api/feedback`).
  - `SqliteCompatBackend(db_path)`: standalone fallback when `PORTFOLIO_API_URL` is unset (isolated `FEEDBACK_DB_PATH` tests or offline local SQLite), implementing per-portfolio FIFO lot accounting with fees matching `accounting.py`.
- **PRJ-008 (Compact, Auditable Payloads)**: Supports `detail_level="compact" | "standard" | "full"`. Multi-structure responses hoist `bar_context` once at top-level and omit duplicate legacy `observations` blocks unless `legacy_compat=True`.

---

## Composable & Domain MCP Tools

### 1. `describe_market_metrics(group=None, metric=None)`
Returns discoverable registry metadata: all groups (`price_trend`, `momentum_volatility`, `candles_compression`, `activity_volume`, `relative_cross_asset`), individual metric IDs, parameter schemas with defaults, output fields, and method versions.

### 2. `query_market_metrics`
Evaluate any combination of individual `metrics`, named `groups`, and custom `params` across 1 or `N` symbols in a single call.
- **Arguments:** `symbols` (`str | list[str]`), `groups`, `metrics`, `params`, `timeframe="1d"`, `adjusted=True`, `as_of=None`, `lookback_bars=500`, `bars=None` (list or `{symbol: list}`), `benchmark_symbol=None`, `benchmark_bars=None`, `detail_level="compact"`, `include_provenance=True`.
- **Multi-symbol behavior:** When `len(symbols) >= 2` and `rolling_correlation` / `relative_cross_asset` is requested, emits a single hoisted `cross_asset_correlation` matrix at top level.

### 3. `evaluate_structures`
Unified multi-geometry evaluator (`horizontal`, `trendline`, `parallel_channel`, `regression_channel`, `zone`) with proximity sorting, nearest support/resistance, confluence clusters (`0.5 ATR`), hoisted `bar_context`, and optional attached `groups`/`metrics`.
- **Arguments:** `symbol`, `timeframe="1d"`, `structures`, `bars=None`, `atr_period=14`, `zone_multiplier=0.5`, `groups=None`, `metrics=None`, `params=None`, `adjusted=True`, `as_of=None`, `lookback_bars=500`, `detail_level="compact"`, `legacy_compat=False`, `include_provenance=True`, `reaction_horizons=None`, `wick_threshold=0.35`, `min_atr_mult=0.5`.

### 4. `compute_conditional_excursion_distribution`
De-clustered conditional MFE/MAE percentile distributions (`%` and pre-event `ATR_{i-1}`), threshold hit rates, `censored_count`, and optional `first_hit_race`.
- **Arguments:** `symbol`, `condition=None` (`rsi_gte`, `rsi_lte`, `ret_n_gte`, `ret_n_lte`, `dist_sma_atr_gte/lte`, `dist_sma_pct_gte/lte`, or `None`/`"unconditional"`), `threshold=None`, `condition_params=None`, `min_gap_bars=10`, `horizons=[5,10,20]`, `percentiles=[25,50,75]`, `mfe_thresholds_pct=[3.0,5.0]`, `mae_thresholds_pct=[-2.0,-3.0]`, `atr_period=14`, `race=None`, `timeframe="1d"`, `adjusted=True`, `as_of=None`, `lookback_bars=1500`, `bars=None`, `include_provenance=True`.

### 5. `evaluate_cross_market_commodity_parity`
Landed INR/g and INR/10g commodity parity, Gold-to-Silver Ratio (`GSR`), ETF premium/discount %, ETF unit ratios, FX cushion vs peak, and full-history vs truncated-window drawdowns.
- **Arguments:** `gold_symbol="GC=F"`, `fx_symbol="USDINR=X"`, `silver_symbol="SI=F"`, `etf_symbols=None`, `unit_grams_per_etf=None`, `troy_oz_grams=31.1034768`, `customs_duty_pct=0.06`, `gst_pct=0.03`, `lookback_bars=252`, `truncated_window_bars=63`, `gsr_window_bars=252`, `timeframe="1d"`, `adjusted=True`, `as_of=None`, inline overrides (`gold_bars`, `fx_bars`, `silver_bars`, `etf_bars_map`), `include_provenance=True`.

### 6. `compute_position_payoff_ladder`
Computes position P&L, `% vs cost`, `breakeven_required_pct`, `distance_pct`, `distance_atr`, `upside_to_downside_ratio` across milestone levels, plus optional Chandelier ATR trailing stop (`window=22`, `atr_mult=3.0`) and tick-aligned SL-L order buffer.
- **Modes:** Pure inputs (`open_quantity`, `cost_basis`, `current_price`) OR portfolio-resolved via `PortfolioBackend` when `symbol` is supplied.

### 7. `scan_active_portfolio_structure_snapshot`
Batch-scans active FIFO holdings via `PortfolioBackend.get_open_positions`, returning `breakeven_required_pct`, `holding_days`, `tax_holding_window`, configurable technicals (`RSI`, `SMA`, `EMA`, `ATR`, `Rank252`), and automatic `20D`/`60D` swing high/low `hold_rate`s (skipping S/R zone calculations cleanly for `.BO` NAV / zero-ATR instruments).

---

## Entry Audits & Backward-Compatible Tools

All 13 legacy MCP tool names remain registered and functional:
- `evaluate_market_structure`: Single-structure wrapper (`bars` optional via bar store; `detail_level="standard"`, `legacy_compat=False`).
- `evaluate_structures`: Unified batch evaluator (above).
- `audit_trade_entry`: Configurable `DiagnosticConfig` entry audit (`bars` optional via bar store; `detail_level="standard"`).
- `audit_lot_entry`: Resolves `lot_id` via `PortfolioBackend`, exposes full `DiagnosticConfig` params, and enforces zero look-ahead bias (raises `ValueError` if no bars exist `<= entry_date`).
- `get_range_extrema_diagnostics`: 52W/ATH/ATL extrema, SMAs, Wilder ATR, and `[-21:-1]` volume ratio (`null` on zero baseline).
- `evaluate_breakout_profile`: Pure-math horizontal level consecutive closes, false breakouts, and `gt_zero_reaction_ratio_3b` (`PRJ-001` compliant).
- `analyze_macro_cycle`: Multi-year calendar extrema, `HH`/`LH`/`HL`/`LL` swings, and secular cycle drawdowns.
- **Portfolio / Alert / Feedback Tools (delegated via `PortfolioBackend`)**:
  - `get_portfolio_position_context(symbol, portfolio_id=None, include_lots=True)`
  - `record_portfolio_exit(symbol, quantity, sale_price, sold_at=None, fees=0.0, portfolio_id=None, note="")`
  - `create_investment_alert(symbol, trigger_type, target_value, action_message, secondary_value=None, severity="high", portfolio_id=None, tags="")`
  - `evaluate_investment_alerts(symbol=None)`
  - `record_system_feedback(category, title, description, source="model_finding", endpoint="", priority="medium", tags="", metadata=None)`
  - `get_system_feedback_summary(category=None, status=None, limit=50)`

---

## Resources & Prompts

- **Resources:** `methodology://metrics-catalog`, `methodology://assumptions-and-limitations`
- **Prompts:** `evaluate_structure_evidence(symbol, timeframe)`, `critique_trade_decision(symbol, decision, price, rationale)`

## Transport & Service Boundary

1. **Stdio**: Direct subprocess launch (`market-structure-mcp` with `MSEE_TRANSPORT=stdio`).
2. **Local Streamable HTTP**: Loopback listener on `http://127.0.0.1:8765/mcp` (`MSEE_TRANSPORT=streamable-http`, `MSEE_HOST=127.0.0.1`, `MSEE_PORT=8765`, `MSEE_MCP_PATH=/mcp`) plus `GET /health` readiness endpoint.
3. **External Reverse Proxy / Public Tunnel**: Routed exclusively by the separate dedicated tunnel/reverse-proxy project to `127.0.0.1:8765` (with optional `MSEE_ALLOWED_HOSTS` / `MSEE_ALLOWED_ORIGINS` env allowlists when public `Host` / `Origin` headers are forwarded). No gateway-specific path prefix is embedded in this MCP package.
4. **Companion Web UI & REST Service Separation**: `quant-portfolio-analytics` runs independently on `http://127.0.0.1:8785/` (`UI`), `/api/*` (`REST`), `/docs` (`OpenAPI`), and `/health` (with `8766` left free for the edge reverse proxy). Set `PORTFOLIO_API_URL=http://127.0.0.1:8785` when delegating MCP portfolio/alert/feedback calls over loopback HTTP.
