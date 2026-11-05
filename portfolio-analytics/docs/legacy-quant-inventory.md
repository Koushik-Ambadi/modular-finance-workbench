# Earlier QuantPortfolioAnalytics inventory

- Source: private repository `Koushik-Ambadi/QuantPortfolioAnalytics`
- Audited: 2026-11-05
- Source revision: `f28346c6b31aa944971e8419d51520705912bd53`
- Authority: historical reference only; the methods below are re-specified in
  [`metrics.md`](metrics.md) before emission.

| Earlier capability | G1 disposition |
|---|---|
| 1D/5D/1M/3M/6M returns and 1Y/3Y/5Y CAGR | Adopt with calendar-aware observations and explicit insufficient-data state |
| Drawdown series and maximum drawdown | Adopt |
| Daily/weekly/monthly/annual volatility | Adopt daily annualized fact plus rolling and documented resampling semantics |
| Tracking error | Adopt and annualize explicitly |
| Rolling standard deviation | Adopt as rolling annualized volatility |
| Sharpe ratio | Adopt with geometric annual return and annual effective risk-free input |
| Sortino ratio | Adopt with target-aware downside deviation |
| Information ratio | Adopt from aligned active returns |
| Beta | Adopt with aligned sample covariance/variance |
| Jensen alpha, R-squared, alpha skew/kurtosis, stress-day alpha | Adopt with annualization and regression semantics made explicit |
| Historical VaR/CVaR | Adopt 1-day historical values; do not label square-root-scaled quantiles as annual loss forecasts |
| Return skewness and kurtosis | Adopt bias-corrected skew and Fisher excess kurtosis |
| Pairwise return correlation | Adopt |
| ARIMA return forecasting | Defer to a separately evaluated prediction gate |

The earlier implementation also contained duplicated VaR/CVaR orchestration
and mixed plotting, configuration, fetching, and calculation concerns. G1
replaces those with a typed metric registry, reusable fact context, provider
adapter, and API/view separation.

