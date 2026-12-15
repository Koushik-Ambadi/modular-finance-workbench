# Technical Indicators, Range Extrema, and Volume Activity Proxies

Status: living
Created: 2026-12-01
Last reviewed: 2026-12-01
Update trigger: any indicator, extrema, breakout, macro cycle, or volume-activity primitive changes.
Source of truth for: formulas, parameters, missing-data guards, and interpretation limits for Category 4 (activity/volume proxies) and Category 5 (trend/momentum/volatility) metrics.
Related: [`README.md`](README.md), [`structure-evidence-catalog.md`](structure-evidence-catalog.md), [`../mcp-server.md`](../mcp-server.md).

All metrics emit strictly reproducible mathematical quantities in accordance with `PRJ-001`. Zero-volume or flat-NAV series (e.g. `.BO` mutual funds with `high == low` and `volume == 0`) return `null` with explicit `unavailable_reason` / `limitations` instead of fabricated fallback constants.

---

## 1. Price, Trend & Range Metrics (`price_trend` group)

### 1.1 `price_summary` (`price-summary-v1`)
- **Formula**: Latest close $C_t$, previous close $C_{t-1}$, 1-bar change $\Delta P = C_t - C_{t-1}$, percentage change $\frac{C_t - C_{t-1}}{C_{t-1}} \times 100$.
- **Missing data**: `day_change_pct` is `null` when fewer than 2 bars exist or $C_{t-1} \le 0$.

### 1.2 `returns` (`returns-v1`)
- **Parameters**: `windows` (default `[1, 5, 20, 60]`).
- **Formula**: For each window $w \ge 1$, $\left(\frac{C_t}{C_{t-w}} - 1\right) \times 100$.
- **Missing data**: `null` if fewer than $w + 1$ bars exist or $C_{t-w} \le 0$.

### 1.3 `sma` (`sma-v1`)
- **Parameters**: `periods` (default `[20, 50, 200]`), `slope_lookback` (default `5`), `atr_period` (default `14`).
- **Formula**:
  $$\text{SMA}_p(t) = \frac{1}{p}\sum_{k=0}^{p-1} C_{t-k}$$
  $$\text{distance\_pct} = \frac{C_t - \text{SMA}_p(t)}{\text{SMA}_p(t)} \times 100, \quad \text{slope\_pct} = \frac{\text{SMA}_p(t) - \text{SMA}_p(t-L)}{\text{SMA}_p(t-L)} \times 100, \quad \text{atr\_extension} = \frac{C_t - \text{SMA}_p(t)}{\text{ATR}_t}$$
- **Missing data**: `null` when history $< p$, or ATR is `null`/zero for `atr_extension`.

### 1.4 `ema` (`ema-v1`)
- **Parameters**: `periods` (default `[9, 21, 50, 200]`), `cross_pair` (default `[9, 21]`).
- **Formula**: Seeded with $\text{SMA}_p$ at index $p-1$, then $\text{EMA}_p(t) = \alpha C_t + (1-\alpha)\text{EMA}_p(t-1)$ where $\alpha = \frac{2}{p+1}$. Reports `distance_pct`, `cross_state`, `crossover_age_bars`, `cross_direction`, and `cross_spread_pct`.

### 1.5 `ma_alignment` (`ma-alignment-v1`)
- **Parameters**: `fast` (`20`), `mid` (`50`), `slow` (`200`), `ma_type` (`"sma"` or `"ema"`).
- **Outputs**: Purely structural ordering tag (`c_gt_fast_gt_mid_gt_slow`, `c_lt_fast_lt_mid_lt_slow`, `c_gt_slow_lt_fast`, `c_lt_slow_gt_fast`, `mixed`, `insufficient_history`) and explicit boolean inequalities (`close_gt_fast`, `fast_gt_mid`, `mid_gt_slow`, etc.).

### 1.6 `range_percentiles` (`range-percentiles-v2`)
- **Parameters**: `windows` (default `[20, 60, 252]`).
- **Formula**:
  $$\text{pct}_w = \frac{P_{\text{ref}} - \min(L_{t-w+1..t})}{\max(H_{t-w+1..t}) - \min(L_{t-w+1..t})} \times 100$$
- **Missing data**: Strictly `null` if `len(bars) < w` or `high == low` (flat NAV series).

### 1.7 `extrema_windows` (`extrema-windows-v2`) & `compute_range_extrema_and_diagnostics` (`range-extrema-v2`)
- **Parameters**: `windows` (default `[252]`), `include_all_time` (`True`).
- **Outputs**: Window high/low, exact occurrence ISO dates, point/percentage distances from close, `window_complete` flag, and all-time extrema across available series. `compute_range_extrema_and_diagnostics` unifies SMA 20/50/200, Wilder ATR 14, and volume ratio (`[-21:-1]`, `null` on zero baseline).

### 1.8 `swing_levels` (`swing-levels-v1`)
- **Parameters**: `windows` (default `[20, 60]`).
- **Outputs**: Trailing window `swing_high`, `swing_high_date`, `swing_low`, `swing_low_date`, `midpoint`, `range_pct`, `distance_to_high_pct`, `distance_to_low_pct`. Used by `scan_active_portfolio_structure_snapshot` to auto-generate S/R structures.

### 1.9 `time_in_band` (`time-in-band-v1`)
- **Parameters**: `lower`, `upper`, `window` (default `60`).
- **Outputs**: Counts and percentages of closes inside `[lower, upper]`, bars whose `[low, high]` intersects `[lower, upper]`, and closes below/above.

---

## 2. Momentum & Volatility Metrics (`momentum_volatility` group)

### 2.1 `rsi` (`rsi-wilder-v1`)
- **Parameters**: `period` (default `14`), `method` (`"wilder"` or `"sma"`), `divergence_lookback` (default `14`).
- **Formula**: $\text{RSI} = 100 - \frac{100}{1 + \text{avg\_gain}/\text{avg\_loss}}$. Wilder mode seeds at index `period` with arithmetic mean and applies RMA smoothing $\frac{(p-1)\cdot\text{prev} + x_t}{p}$. Also reports factual boolean divergence flags comparing recent vs prior half of `divergence_lookback`: `price_higher_high_rsi_lower_high` and `price_lower_low_rsi_higher_low`.
- **Missing data**: `null` when `len(bars) < period + 1` or when all price changes are zero.

### 2.2 `atr` (`atr-regime-v1`)
- **Parameters**: `period` (default `14`), `regime_window` (default `252`).
- **Formula**: Wilder ATR (`sr-zone-atr-wilder-v1`), `atr_percent = (ATR / close) * 100`, and `atr_pct_rank` empirical percentile within trailing `regime_window` valid ATR% values (`null` if sample count `< regime_window` or ATR is zero).

### 2.3 `realized_vol` (`realized-vol-v1`)
- **Parameters**: `windows` (default `[20, 60]`), `annualization` (default `252`).
- **Formula**: Sample standard deviation of daily log returns $r_t = \ln(C_t / C_{t-1})$:
  $$\sigma_{\text{daily}} = \sqrt{\frac{1}{w-1}\sum (r_i - \bar{r})^2} \times 100, \quad \sigma_{\text{ann}} = \sigma_{\text{daily}} \times \sqrt{\text{annualization}}$$

### 2.4 `bollinger` (`bollinger-v1`)
- **Parameters**: `period` (`20`), `num_std` (`2.0`), `bandwidth_window` (`252`).
- **Formula**: Middle band $\text{SMA}_p$, population std $\sigma_p = \sqrt{\frac{1}{p}\sum (C_i - \text{SMA}_p)^2}$, $\text{upper/lower} = \text{mid} \pm k\sigma_p$, $\%B = \frac{C_t - \text{lower}}{\text{upper} - \text{lower}}$, $\text{bandwidth\_pct} = \frac{\text{upper} - \text{lower}}{\text{mid}} \times 100$, plus `bandwidth_percentile` over trailing `bandwidth_window` (`null` if insufficient history).

### 2.5 `macd` (`macd-v1`)
- **Parameters**: `fast` (`12`), `slow` (`26`), `signal` (`9`), `hist_slope_bars` (`3`).
- **Formula**: $\text{MACD} = \text{EMA}_{\text{fast}} - \text{EMA}_{\text{slow}}$, $\text{Signal} = \text{EMA}_{\text{signal}}(\text{MACD})$, $\text{Histogram} = \text{MACD} - \text{Signal}$, plus OLS slope of trailing `hist_slope_bars`.

### 2.6 `adx` (`adx-wilder-v1`)
- **Parameters**: `period` (default `14`).
- **Formula**: Wilder directional movement ($+DM$, $-DM$, $TR$) smoothed over `period`, yielding $+DI = 100\cdot \frac{SM(+DM)}{SM(TR)}$, $-DI = 100\cdot \frac{SM(-DM)}{SM(TR)}$, $DX = 100\cdot \frac{|+DI - -DI|}{+DI + -DI}$, and Wilder-smoothed $ADX$ (requires `2 * period` bars). Returns `null` on zero true range.

### 2.7 `compression_ratio` (`compression-ratio-v1`)
- **Parameters**: `windows` (default `[30, 60]`), `atr_period` (`14`).
- **Outputs**: `range_width_pct` $= \frac{\max(H_w) - \min(L_w)}{C_t} \times 100$, `range_width_atr` $= \frac{\max(H_w) - \min(L_w)}{\text{ATR}_t}$, and `atr_change_pct` $= \left(\frac{\text{ATR}_t}{\text{ATR}_{t-w}} - 1\right) \times 100$.

---

## 3. Activity & Turnover Proxies (`activity_volume` group)

All volume metrics strictly measure OHLCV activity/turnover proxies, **not** bid-ask depth or order-book liquidity.

- `volume_guards` (`volume-guards-v1`): Reports `has_volume_data`, `is_nav_instrument`, `zero_volume_bar_count`, and `zero_volume_bar_count_window`.
- `volume_ratio` (`volume-ratio-v2`): $\frac{V_t}{\text{mean}(V_{t-B..t-1})}$ strictly excluding latest bar `t`. `null` when baseline is zero or missing.
- `volume_zscore` (`volume-zscore-v1`): Sample z-score $\frac{V_t - \mu_{\text{prior}}}{\sigma_{\text{prior}}}$ over `[-window-1:-1]`. `null` on zero variance.
- `turnover` (`turnover-v1`): $C_t \cdot V_t$ and trailing median turnover over `window` (`null` when no volume data).
- `up_down_volume_ratio` (`up-down-volume-v1`): $\frac{\sum V_{\text{up-close}}}{\sum V_{\text{down-close}}}$ over `window` (`null` if `down_volume == 0` or no volume).
- `obv_slope` (`obv-slope-v1`): OLS slope of On-Balance Volume (`obv_slope`, `obv_slope_normalized` divided by mean volume) and close price (`price_slope`, `price_slope_pct`).
- `rolling_vwap` (`rolling-vwap-v1`): $\frac{\sum TP_i \cdot V_i}{\sum V_i}$ where $TP_i = \frac{H_i + L_i + C_i}{3}$ over trailing `window`, plus `%` and `ATR` distances.
- `avwap` (`avwap-v1`): Cumulative $\frac{\sum TP_i \cdot V_i}{\sum V_i}$ from `anchor_date` (or earliest bar) to latest bar.
- `vap_poc` (`vap-poc-v1`): Volume-at-Price profile across `bins` (default `20`) over `window` (default `60`). Identifies Point of Control (`poc_price`), High-Volume Nodes (`hvn_levels`), Low-Volume Nodes (`lvn_levels`), and 70% Value Area (`[value_area_low, value_area_high]`).
- `amihud_illiquidity` (`amihud-v1`): $\text{mean}\left(\frac{|r_i|}{\text{turnover}_i}\right)$ (`amihud_raw` and `amihud_per_million`).
- `absorption_ratio` (`absorption-ratio-v1`): $\frac{\text{volume\_ratio}}{\text{range\_atr\_ratio}}$ where `range_atr_ratio = TR_t / ATR_{t-1}` (`null` when `TR_t` or `ATR_{t-1}` or baseline volume is zero).

---

## 4. Cross-Asset, Breakout & Macro Cycle Metrics

- `relative_strength` (`relative-strength-v1`): Over aligned timestamps between asset and `benchmark_bars`, computes `asset_return_pct`, `benchmark_return_pct`, `excess_return_pct`, and `relative_ratio_return_pct` for each window in `[5, 20, 60, 252]`.
- `rolling_correlation` (`rolling-correlation-v1`): Pairwise Pearson correlation matrix on aligned simple daily returns over trailing `window` (default `60`).
- `evaluate_breakout_profile_for_levels` (`breakout-profile-v2`): Pure-math horizontal boundary check returning `consecutive_closes_above`, `consecutive_closes_below`, `volume_expansion_at_breach`, `false_breakout_count`, `gt_zero_reaction_ratio_3b`, and `breach_follow_through_rate` (`PRJ-001` compliant; omits qualitative `is_confirmed_breakout` and `failure_risk` labels).
- `analyze_macro_cycle_and_swings` (`macro-cycle-swings-v2`): Multi-year calendar extrema, `HH`/`LH`/`HL`/`LL` swing tags, secular peak/trough distances, maximum drawdown cycle, and factual `swing_sequence_tag` (`HH_HL`, `LH_LL`, `LH_HL`, `HH_LL`, `insufficient_cycles`).
