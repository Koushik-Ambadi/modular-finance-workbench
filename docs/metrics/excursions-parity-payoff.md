# Conditional Excursions, Cross-Market Parity, and Position Payoff Ladder

Status: living
Created: 2026-12-01
Last reviewed: 2026-12-01
Update trigger: formulas, de-clustering rules, parity multipliers, or payoff/buffer math change.
Source of truth for: `conditional-excursion-mfe-mae-v1`, `cross-market-commodity-parity-v1`, and `position-payoff-ladder-v1`.
Related: [`README.md`](README.md), [`structure-evidence-catalog.md`](structure-evidence-catalog.md), [`../mcp-server.md`](../mcp-server.md).

---

## 1. Conditional Excursion Distribution & First-Hit Race (`conditional-excursion-mfe-mae-v1`)

**Code owner**: `calculations/excursions.py` (`compute_conditional_excursion_distribution`)
**MCP tool**: `compute_conditional_excursion_distribution`

### Trigger & De-Clustering
Evaluates a caller-declared boolean condition at each bar $i$:
- `unconditional` (`None`), `rsi_gte`, `rsi_lte`, `ret_n_gte`, `ret_n_lte`, `dist_sma_atr_gte`, `dist_sma_atr_lte`, `dist_sma_pct_gte`, `dist_sma_pct_lte`.
- **De-clustering**: Retains trigger indices $i$ such that $(i - i_{\text{prev}}) \ge \text{min\_gap\_bars}$ (default `10`).
- **Base rate**: `raw_signal_count / eligible_bars * 100`.

### MFE / MAE & Censoring
For each de-clustered trigger index $i$ and horizon $h \in \text{horizons}$ (default `[5, 10, 20]`):
- If $i + h \ge N$ (insufficient forward bars), increment `censored_count` and exclude from quantile calculations (never coerce to `0`).
- Otherwise, using entry close $C_i$ and strictly pre-event ATR $\text{ATR}_{i-1}$:
  $$\text{MFE}_h\% = \left(\frac{\max_{j=i+1..i+h} H_j}{C_i} - 1\right) \times 100, \quad \text{MAE}_h\% = \left(\frac{\min_{j=i+1..i+h} L_j}{C_i} - 1\right) \times 100$$
  $$\text{MFE}_h^{\text{ATR}} = \frac{\max_{j=i+1..i+h} H_j - C_i}{\text{ATR}_{i-1}}, \quad \text{MAE}_h^{\text{ATR}} = \frac{\min_{j=i+1..i+h} L_j - C_i}{\text{ATR}_{i-1}}$$
- Emits requested `percentiles` (default `[25, 50, 75]`) and empirical exceedance fractions for `mfe_thresholds_pct` (`[3.0, 5.0]`) and `mae_thresholds_pct` (`[-2.0, -3.0]`).

### First-Hit Race (`race`)
When `race = {"horizon": 20, "target_pct": 3.0, "pullback_sma": 20, "stop_pct": None}` is supplied:
- Scans $j = i+1 \dots i+H$ chronologically and records the first boundary reached:
  - `target_first`: $H_j \ge C_i (1 + \text{target\_pct}/100)$ strictly before pullback/stop.
  - `pullback_first`: $L_j \le \text{SMA}_j$ (when `pullback_sma` set) or $L_j \le C_i (1 - |\text{stop\_pct}|/100)$ strictly before target.
  - `same_bar_both`: both triggered on the same daily bar (OHLC intrabar path is unobservable).
  - `neither`: neither boundary hit within $H$ bars.
- Reports counts, empirical rates (`count / evaluated_count`), `censored_count`, and median bars-to-hit.
- **Worked example**: On a 100-bar series with `C_i = 100`, `target_pct = 5.0` ($105$), `H = 20`: if `bar[i+3].high = 105.5` while `low > SMA20` on `i+1..i+3`, event counts as `target_first` with `bars_to_target = 3`.

---

## 2. Cross-Market Commodity Landed Parity (`cross-market-commodity-parity-v1`)

**Code owner**: `calculations/parity.py` (`evaluate_cross_market_commodity_parity`)
**MCP tool**: `evaluate_cross_market_commodity_parity`

### Formulas
Aligns `gold_bars`, `fx_bars`, optional `silver_bars`, and optional `etf_bars_map` on intersecting dates over `lookback_bars` (default `252`):
- **Landed INR parity**:
  $$\text{Landed}_{1\text{g}} = \frac{\text{Gold}_{\text{USD/oz}}}{\text{troy\_oz\_grams}} \times \text{USDINR} \times (1 + d_{\text{customs}}) \times (1 + d_{\text{gst}})$$
  Default constants: `troy_oz_grams = 31.1034768`, `customs_duty_pct = 0.06`, `gst_pct = 0.03` ($\text{mult} = 1.0918$).
- **Gold-to-Silver Ratio (GSR)**: `Gold_close / Silver_close` over `gsr_window_bars` (`current_gsr`, `min`, `max`, `mean`, `median`, `gsr_percentile_rank`).
- **ETF parity & unit ratio**: If `unit_grams_per_etf[sym]` is supplied, `implied_fair_value_inr = Landed_1g * unit_grams`, `premium_discount_pct = (ETF_close / fair_value - 1) * 100`. Also computes pairwise ETF close ratios and z-scores.
- **FX cushion**: `((FX_latest / FX_at_gold_peak) - 1) * 100`.
- **Un-truncated vs. truncated drawdowns**: Compares `own_peak_drawdown_pct` and `peak_synchronized_drawdown_pct` (measured from `gold_peak_date`) across full `lookback_bars` vs `truncated_window_bars` (default `63`), reporting `truncation_gap_pct` to detect continuous futures roll truncation.

---

## 3. Position Payoff Ladder, Chandelier Stop & SL-L Buffer (`position-payoff-ladder-v1`)

**Code owner**: `calculations/payoff.py` (`compute_position_payoff_ladder`)
**MCP tool**: `compute_position_payoff_ladder`

### Formulas
Given `open_quantity`, `cost_basis`, `current_price`, optional `bars` / `atr_value`, and `milestone_levels`:
- **Position snapshot**:
  - `cost_value = open_quantity * cost_basis`, `current_value = open_quantity * current_price`
  - `unrealized_pnl = current_value - cost_value`, `unrealized_pnl_pct = (current_price / cost_basis - 1) * 100`
  - `breakeven_required_pct = (cost_basis / current_price - 1) * 100`
- **Chandelier ATR trailing stop** (when `len(bars) >= chandelier_window` and `ATR > 0`):
  - `long_trailing_stop = max(H[-W:]) - chandelier_atr_mult * ATR` (default $W = 22$, $\text{mult} = 3.0$)
  - `short_trailing_stop = min(L[-W:]) + chandelier_atr_mult * ATR`
- **Tick-aligned SL-L order buffer**:
  - `trigger_price = round(ref_stop / tick_size) * tick_size` (default `tick_size = 0.05`)
  - `buf_ticks = max(stop_buffer_ticks, ceil(max(buffer_atr_mult * ATR, stop_buffer_ticks * tick_size) / tick_size))`
  - `sell_limit_price = max(tick_size, trigger_price - buf_ticks * tick_size)`
- **Payoff ladder per milestone level $L$**:
  - `position_value = open_quantity * L`, `unrealized_pnl = position_value - cost_value`
  - `distance_pct = (L - current_price) / current_price * 100`, `distance_atr = (L - current_price) / ATR`
  - `upside_to_downside_ratio = (L - current_price) / (current_price - ref_stop)` for $L > \text{current\_price} > \text{ref\_stop}$.
- **Limitations**: Gross arithmetic projections excluding brokerage, STT, taxes, and slippage.
