# Metric Methodology

- Status: authoritative for every emitted portfolio-analytics value
- Method family: `@1.0.0`
- Price input: yfinance auto-adjusted daily OHLC; calculations use adjusted
  close unless a method says otherwise
- Return convention: simple fractional return, not percent display units
- Annualization: 252 observations/year
- Risk-free input: annual effective rate; converted to a daily effective rate
  where regression/downside calculations require it
- Benchmark alignment: inner join on completed daily observations
- Missing output: JSON `null` plus a warning; unknown is never coerced to zero
- Intended use: historical description and investigation, not prediction or a
  trade recommendation

## Transaction-aware portfolio series

For symbol `i`, quantity on date `t` is the sum of lots whose entry date is on
or before the first available market observation at/after that date. Market
value is:

`V_t = Σ_i(q_i,t × P_i,t)`

An entry creates positive external flow
`CF_buy = quantity × entry_price + fees`. A sale reduces modeled quantity and
creates negative external flow
`CF_sell = -(quantity × sale_price - sale_fees)`. Net daily external flow is the
sum of those events. The flow-adjusted daily portfolio return is:

`r_t = (V_t - V_(t-1) - CF_t) / V_(t-1)`

This assumes buys and sales take effect at the first daily valuation on or after
their calendar date. It prevents contributions and withdrawn sale proceeds from
appearing as investment performance. G2 does not retain sale proceeds as a cash
position; dividends, taxes, FX, corporate actions, shorts, and intraday
valuation remain outside the method. The first valued day has no return.

### Position facts

| Value | Formula / unit | Meaning and interpretation limit |
|---|---|---|
| Quantity | acquired units minus FIFO-matched sale units / shares | Current modeled shares; cannot be negative. |
| Cost basis | cost of remaining FIFO units, including allocated buy fees / portfolio currency | Current modeled acquisition cost; not a jurisdictional tax basis. |
| Average entry price | remaining FIFO cost basis / quantity / currency per share | Includes allocated buy fees; compare cautiously after corporate actions. |
| Market value | quantity × latest adjusted close / currency | Latest cached daily value, not a live executable quote. |
| Unrealized P&L | market value - cost basis / currency | Open-position arithmetic; excludes dividends, tax, FX, and realized activity. |
| Unrealized P&L ratio | unrealized P&L / cost basis / ratio | Capital-relative open change, not time weighted. |
| Weight | holding market value / portfolio market value / ratio | Current modeled concentration. |
| Herfindahl index | `Σ weight_i²` / ratio | 1.0 is one position; smaller values imply more even weights, not necessarily risk diversification. |
| Effective positions | `1 / HHI` / number | Equivalent count of equally weighted positions; ignores correlations and factor exposures. |

### FIFO realized-sale facts

Sales are matched to eligible acquisition units ordered by entry date, creation
time, and stable lot identity. Buy fees are included in each lot's unit cost.
For sale `s`:

- `gross proceeds = units sold × sale price`;
- `net proceeds = gross proceeds - sale fees`;
- `matched cost = Σ(matched units × FIFO lot unit cost)`;
- `realized P&L = net proceeds - matched cost`;
- `realized P&L ratio = realized P&L / matched cost`.

All-time realized P&L sums every sale event. Current-quarter uses calendar
quarters. Current fiscal year uses 1 April through the snapshot date. Custom
ranges include sale timestamps whose local calendar dates are within both
bounds. These are deterministic portfolio records, not tax calculations; tax
lot selection, wash-sale rules, and jurisdiction-specific treatment are absent.

If a tracked symbol lacks prices, its open quantity and cost remain visible but
its market value, unrealized P&L, weight, and price-derived metrics are null.
Portfolio valuation is labeled partial and aggregates only valued open units;
the failed symbol and provider error remain in provenance.

## Return and path facts

| Method ID | Formula / window | Meaning, use, and interpretation |
|---|---|---|
| `point-return-{1d,5d,1m,3m,6m,1y,3y,5y}@1.0.0` | `Π(1+r_t)-1` over 1, 5, 21, 63, 126, 252, 756, or 1260 latest observations | Change over a trading-observation horizon. Use for recency comparisons. Calendar duration varies by market closures; insufficient history returns null. |
| `annualized-return@1.0.0` | `[Π(1+r_t)]^(252/n)-1`, `n>=2` | Geometric annualized historical growth. Useful across different observation counts; unstable for short samples and not a forecast. |
| `annualized-volatility@1.0.0` | sample SD(`r`) × `√252`, `ddof=1` | Dispersion of daily returns. It treats upside/downside symmetrically and assumes square-root scaling for comparison. |
| `rolling-volatility-20d@1.0.0` | sample SD of latest 20 returns × `√252` | Recent volatility regime indicator. One short window is noisy and should be compared with longer history. |
| `downside-deviation@1.0.0` | `√mean(min(r_t - MAR_daily,0)²) × √252`; MAR is the configured risk-free rate | Penalizes target shortfall rather than upside variation. Null with no observations; depends materially on the chosen target. |
| `maximum-drawdown@1.0.0` | minimum of `W_t / max_(s<=t)(W_s) - 1`, `W=Π(1+r)` | Worst peak-to-trough performance path in the window. It is window/path dependent and does not describe recovery duration alone. |
| `current-drawdown@1.0.0` | latest value of the drawdown series | Distance from the most recent cumulative-return peak. Zero means at a historical high, not low risk. |

## Tail and distribution facts

| Method ID | Formula / minimum | Meaning, use, and interpretation |
|---|---|---|
| `historical-var@1.0.0` | negative empirical `(1-confidence)` daily return quantile; at least 20 returns | Daily loss threshold exceeded in the historical tail at the stated rate. It is not a maximum loss and is sample/regime dependent. |
| `historical-cvar@1.0.0` | negative mean of returns at/below the VaR quantile | Average observed loss beyond VaR. More tail-sensitive, but often estimated from few observations. |
| `return-skewness@1.0.0` | SciPy bias-corrected sample skewness (`bias=False`) | Directional asymmetry of returns. Negative values indicate a heavier/longer left tendency, not a probability forecast. |
| `return-excess-kurtosis@1.0.0` | SciPy bias-corrected Fisher kurtosis (`fisher=True`, `bias=False`) | Tail/peak shape relative to a normal distribution (normal = 0). It does not identify which tail creates the value. |

The earlier project multiplied historical daily VaR/CVaR by `√252` and labeled
the result annualized. G1 intentionally does not emit that value: quantiles and
expected shortfall do not generally scale as volatility without distributional
assumptions.

## Benchmark-relative facts

Let `r`, `b`, and `a=r-b` be aligned asset, benchmark, and active daily returns.

| Method ID | Formula / window | Meaning, use, and interpretation |
|---|---|---|
| `beta@1.0.0` | sample covariance(`r`,`b`) / sample variance(`b`) | Historical linear benchmark sensitivity. Invalid for zero benchmark variance and unstable with weak/nonlinear relation. |
| `benchmark-correlation@1.0.0` | Pearson correlation(`r`,`b`) | Direction/strength of linear co-movement. Correlation is not causation and can change by regime. |
| `regression-r-squared@1.0.0` | correlation² for one-factor OLS with intercept | Fraction of sample return variance explained by the linear benchmark relation. High R² does not validate the benchmark economically. |
| `jensen-alpha@1.0.0` | `252 × [(mean(r)-rf_d) - β(mean(b)-rf_d)]` | Annualized arithmetic risk-adjusted intercept. Use to inspect benchmark-relative residual return; it depends on benchmark, risk-free rate, and linear-model assumptions. |
| `alpha-skewness@1.0.0` | bias-corrected skewness of `r-[rf_d+β(b-rf_d)]` | Asymmetry of one-factor residuals. |
| `alpha-excess-kurtosis@1.0.0` | bias-corrected Fisher kurtosis of the same residuals | Tail shape left unexplained by the selected benchmark. |
| `stress-alpha-5pct@1.0.0` | mean residual on the worst 5% benchmark days × 252 | Diagnostic of behavior on historically weak benchmark days. The annualization is a comparison scale, not an expected annual result. |
| `tracking-error@1.0.0` | sample SD(`a`) × `√252` | Variability of active returns. Small tracking error indicates benchmark-like behavior, not better performance. |
| `up-capture@1.0.0` | mean asset return / mean benchmark return on positive benchmark days | Relative participation on benchmark-up days. Values are regime/sample sensitive. |
| `down-capture@1.0.0` | mean asset return / mean benchmark return on negative benchmark days | Relative participation on benchmark-down days. Because both means may be negative, interpret signs and magnitudes together. |
| `active-hit-rate@1.0.0` | count(`a>0`) / aligned count | Frequency of daily outperformance; ignores the size of wins/losses. |

## Derived ratios

Derived values reuse the primitive facts above; their implementation must not
recalculate returns, alignment, drawdowns, or regression inputs independently.

| Method ID | Formula | Meaning and interpretation |
|---|---|---|
| `sharpe-ratio@1.0.0` | (annualized geometric return - annual risk-free rate) / annualized volatility | Excess return per unit of total volatility. Sensitive to non-normal returns and short samples. |
| `sortino-ratio@1.0.0` | (annualized geometric return - annual risk-free rate) / downside deviation | Excess return per unit of target shortfall. Compare only when target and method match. |
| `information-ratio@1.0.0` | (`mean(a)×252`) / tracking error | Arithmetic active return per unit of active risk. Requires a meaningful benchmark. |
| `calmar-ratio@1.0.0` | annualized geometric return / abs(maximum drawdown) | Return relative to the worst observed path loss. Highly window dependent. |
| `treynor-ratio@1.0.0` | (annualized geometric return - annual risk-free rate) / beta | Excess return per unit of benchmark sensitivity. Misleading when beta is near zero or the benchmark model fits poorly. |

## Correlation matrix

The matrix uses pairwise Pearson correlation of daily adjusted-close returns
with at least 20 overlapping observations. Pairwise sample sizes can differ.
Use it to locate co-movement worth investigating; do not infer causal or stable
diversification relationships from one historical window.

## Investigation heuristics

Heuristics are emitted in a separate `heuristics` collection with category
`heuristic`, stable rule ID, exact threshold, observed inputs, subject, and
message. They are triage rules, not facts or recommendations.

| Rule | Trigger | Intended investigation |
|---|---|---|
| `H-CONCENTRATION-001` | largest weight ≥35% or HHI ≥0.25 | Inspect whether position/factor concentration is intentional. |
| `H-DRAWDOWN-001` | current drawdown ≤-15% | Inspect the drawdown path, duration, and contributing holdings. |
| `H-TAIL-001` | historical 95% CVaR ≥3% daily loss | Inspect tail dates, data quality, and concentration. |
| `H-BETA-001` | holding beta ≥1.30 | Inspect amplified benchmark sensitivity and regression fit. |
| `H-ALPHA-001` | holding annualized Jensen alpha ≤-10% | Inspect benchmark choice, sample, residuals, and holding-specific history. |

Absence of a flag means only that no configured threshold fired; it is not a
quality, safety, or suitability conclusion.

## Worked transaction example

One share enters at 100 on day 1. It closes at 100. On day 2 it closes at 110
and a second share enters at 110. Values are 100 and 220; day-2 contribution is
110. Flow-adjusted return is `(220-100-110)/100 = 10%`, not the misleading
`(220/100)-1 = 120%`. This fixture is preserved in the unit tests.

