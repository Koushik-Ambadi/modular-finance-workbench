"""Plain-English metric glossary and non-technical interpretation hints."""

from __future__ import annotations

from typing import Any

METRIC_GLOSSARY: dict[str, dict[str, Any]] = {
    "annualized-return": {
        "title": "Annualized Return (CAGR)",
        "summary": "Compounded annual growth rate of portfolio market value.",
        "hint": "Calculated as (Ending Value / Beginning Value)^(1 / Years) - 1.",
        "interpretation": "Expressed as an annualized rate. Benchmark reference: Nifty 50 CAGR and fixed deposit rate.",
        "category": "Return",
    },
    "annualized-volatility": {
        "title": "Annualized Volatility",
        "summary": "Sample standard deviation of daily log returns annualized by multiplying by sqrt(252).",
        "hint": "Measures statistical dispersion of daily portfolio returns around their sample mean.",
        "interpretation": "Values typically range between 10% and 30% for equity portfolios.",
        "category": "Risk",
    },
    "rolling-volatility-20d": {
        "title": "Rolling Volatility (20-Day)",
        "summary": "Annualized standard deviation of daily returns over the preceding 20 trading sessions.",
        "hint": "Measures 20-session return dispersion relative to longer-term historical volatility.",
        "interpretation": "Ratio of rolling 20d to annualized volatility reflects short-term return dispersion changes.",
        "category": "Risk",
    },
    "downside-deviation": {
        "title": "Downside Deviation",
        "summary": "Root mean square of negative return deviations below the minimal acceptable return target (MAR = 0).",
        "hint": "Calculated as sqrt(mean(min(0, r_t - MAR)^2)) * sqrt(252). Ignores returns >= MAR.",
        "interpretation": "Acts as the risk denominator for the Sortino ratio; quantifies negative return dispersion.",
        "category": "Risk",
    },
    "maximum-drawdown": {
        "title": "Maximum Drawdown",
        "summary": "Largest observed peak-to-trough percentage decline in cumulative portfolio value.",
        "hint": "Calculated as min((V_t - Peak_t) / Peak_t) across the entire historical valuation series.",
        "interpretation": "Quantifies historical maximum percentage decline from an antecedent peak.",
        "category": "Risk",
    },
    "current-drawdown": {
        "title": "Current Drawdown",
        "summary": "Percentage distance from the all-time high portfolio valuation to the latest observation.",
        "hint": "Calculated as (V_latest - Peak_all_time) / Peak_all_time.",
        "interpretation": "Equals 0.0% when latest valuation equals or exceeds historical peak.",
        "category": "Risk",
    },
    "historical-var": {
        "title": "Historical Value-at-Risk (95% VaR)",
        "summary": "5th percentile of historical daily percentage return distribution.",
        "hint": "Empirical daily return cutoff such that 95% of historical daily returns were greater than or equal to this value.",
        "interpretation": "Non-parametric quantile; reflects historical 1-in-20 day return threshold.",
        "category": "Risk",
    },
    "historical-cvar": {
        "title": "Conditional Value-at-Risk (95% CVaR / Expected Shortfall)",
        "summary": "Arithmetic mean of daily returns falling strictly below the 5th percentile VaR cutoff.",
        "hint": "Calculated as E[R | R < VaR_0.95]. Measures empirical conditional mean loss given that VaR is breached.",
        "interpretation": "Quantifies the conditional mean loss in the lower 5% tail of historical returns.",
        "category": "Risk",
    },
    "return-skewness": {
        "title": "Return Distribution Skewness",
        "summary": "Normalized third standardized moment of the daily return distribution.",
        "hint": "Measures asymmetry: negative values indicate longer left tail; positive values indicate longer right tail.",
        "interpretation": "Values close to 0 indicate symmetrical return distribution around the mean.",
        "category": "Distribution",
    },
    "return-excess-kurtosis": {
        "title": "Excess Kurtosis",
        "summary": "Normalized fourth standardized moment of daily returns minus 3 (normal distribution baseline).",
        "hint": "Measures tail thickness and peakiness relative to a Gaussian distribution.",
        "interpretation": "Excess kurtosis > 0 denotes leptokurtic distribution with higher frequency of tail observations than normal.",
        "category": "Distribution",
    },
    "beta": {
        "title": "Market Beta (Slope vs Benchmark)",
        "summary": "OLS regression slope coefficient of portfolio daily returns against benchmark returns.",
        "hint": "Calculated as Cov(R_p, R_m) / Var(R_m). Reflects systematic market co-movement.",
        "interpretation": "Beta = 1.0 indicates unit sensitivity; beta < 1.0 indicates lower sensitivity; beta > 1.0 indicates amplified sensitivity.",
        "category": "Benchmark Comparison",
    },
    "benchmark-correlation": {
        "title": "Benchmark Pearson Correlation",
        "summary": "Pearson correlation coefficient (r) between portfolio daily returns and benchmark returns.",
        "hint": "Bounded between -1.0 and +1.0. Measures degree of linear co-dependence.",
        "interpretation": "Values between 0.70 and 0.95 are common for equity portfolios benchmarked to broad market indices.",
        "category": "Benchmark Comparison",
    },
    "regression-r-squared": {
        "title": "Coefficient of Determination (R²)",
        "summary": "Proportion of total portfolio return variance explained by benchmark return variance.",
        "hint": "Calculated as Correlation(R_p, R_m)^2. Bounded between 0.0 (0%) and 1.0 (100%).",
        "interpretation": "Higher R² reflects higher systematic proportion; lower R² reflects higher idiosyncratic variance.",
        "category": "Benchmark Comparison",
    },
    "jensen-alpha": {
        "title": "Jensen's Alpha",
        "summary": "Annualized intercept from the CAPM linear regression model.",
        "hint": "Calculated as Alpha = (R_p - R_f) - Beta * (R_m - R_f). Annualized by multiplying daily alpha by 252.",
        "interpretation": "Measures return differential relative to CAPM expected return given portfolio beta.",
        "category": "Return",
    },
    "alpha-skewness": {
        "title": "Residual Alpha Skewness",
        "summary": "Third standardized moment of the regression residuals (idiosyncratic error term).",
        "hint": "Measures asymmetry of asset-specific returns after stripping out systematic market beta.",
        "interpretation": "Values > 0 indicate right-skewed idiosyncratic returns; values < 0 indicate left-skewed residuals.",
        "category": "Distribution",
    },
    "alpha-excess-kurtosis": {
        "title": "Residual Alpha Excess Kurtosis",
        "summary": "Fourth standardized moment minus 3 of the regression residuals.",
        "hint": "Measures tail thickness of asset-specific shocks independent of market index movements.",
        "interpretation": "Higher values denote heavier tail probability in idiosyncratic return shocks.",
        "category": "Distribution",
    },
    "stress-alpha-5pct": {
        "title": "Tail Stress Alpha (Worst 5% Benchmark Days)",
        "summary": "Average active return differential on the 5% worst single-day drops of the benchmark index.",
        "hint": "Calculated as mean(R_p - R_m) restricted to trading days where R_m <= 5th percentile of benchmark returns.",
        "interpretation": "Measures active return divergence under extreme benchmark stress conditions.",
        "category": "Risk",
    },
    "tracking-error": {
        "title": "Tracking Error",
        "summary": "Annualized sample standard deviation of excess daily returns (R_p - R_m).",
        "hint": "Calculated as std(R_p - R_m) * sqrt(252). Measures dispersion of active returns.",
        "interpretation": "Quantifies divergence from benchmark trajectory; lower values indicate tighter index tracking.",
        "category": "Benchmark Comparison",
    },
    "up-capture": {
        "title": "Up-Market Capture Ratio",
        "summary": "Compound portfolio return divided by compound benchmark return during periods when benchmark return > 0.",
        "hint": "Expressed as percentage. Measures proportional participation during benchmark gain periods.",
        "interpretation": "Ratio > 100% indicates portfolio compound return exceeded benchmark compound return during rising periods.",
        "category": "Benchmark Comparison",
    },
    "down-capture": {
        "title": "Down-Market Capture Ratio",
        "summary": "Compound portfolio return divided by compound benchmark return during periods when benchmark return < 0.",
        "hint": "Expressed as percentage. Measures proportional participation during benchmark declining periods.",
        "interpretation": "Ratio < 100% indicates portfolio compound decline was less severe than benchmark compound decline.",
        "category": "Benchmark Comparison",
    },
    "active-hit-rate": {
        "title": "Active Daily Hit Rate",
        "summary": "Proportion of trading days where portfolio return exceeded benchmark return: Count(R_p > R_m) / Total Days.",
        "hint": "Expressed as a percentage. Baseline random binomial benchmark is 50.0%.",
        "interpretation": "Measures empirical frequency of positive active daily excess returns.",
        "category": "Benchmark Comparison",
    },
    "sharpe-ratio": {
        "title": "Sharpe Ratio",
        "summary": "Ratio of annualized excess return over risk-free rate to annualized standard deviation.",
        "hint": "Calculated as (CAGR - R_f) / Annualized Volatility.",
        "interpretation": "Quantifies excess return earned per unit of total return dispersion.",
        "category": "Derived Ratio",
    },
    "sortino-ratio": {
        "title": "Sortino Ratio",
        "summary": "Ratio of annualized excess return over risk-free rate to annualized downside deviation.",
        "hint": "Calculated as (CAGR - R_f) / Downside Deviation. Uses downside volatility only.",
        "interpretation": "Quantifies excess return earned per unit of downside negative return dispersion.",
        "category": "Derived Ratio",
    },
    "information-ratio": {
        "title": "Information Ratio",
        "summary": "Mean active return (R_p - R_m) divided by tracking error.",
        "hint": "Calculated as Annualized Active Return / Tracking Error.",
        "interpretation": "Quantifies active return generated per unit of active benchmark deviation.",
        "category": "Derived Ratio",
    },
    "calmar-ratio": {
        "title": "Calmar Ratio",
        "summary": "Annualized return (CAGR) divided by absolute value of historical maximum drawdown.",
        "hint": "Calculated as CAGR / abs(Maximum Drawdown).",
        "interpretation": "Quantifies annualized return earned per unit of maximum historical peak-to-trough drawdown.",
        "category": "Derived Ratio",
    },
    "treynor-ratio": {
        "title": "Treynor Ratio",
        "summary": "Annualized excess return over risk-free rate divided by portfolio beta.",
        "hint": "Calculated as (CAGR - R_f) / Beta. Evaluates return per unit of systematic risk.",
        "interpretation": "Quantifies excess return generated per unit of systematic market sensitivity.",
        "category": "Derived Ratio",
    },
}


def get_metric_hint(metric_id: str) -> dict[str, Any]:
    """Return plain-English non-technical explainer for any metric."""
    if metric_id in METRIC_GLOSSARY:
        return METRIC_GLOSSARY[metric_id]

    if metric_id.startswith("point-return-"):
        horizon = metric_id.replace("point-return-", "").upper()
        return {
            "title": f"{horizon} Trailing Return",
            "summary": f"Cumulative percentage gain or loss over the last {horizon} period.",
            "hint": f"Reflects the price performance of a unit allocation held over the past {horizon}.",
            "interpretation": "Positive indicates net gain, negative indicates net loss over this window.",
            "category": "Return",
        }

    return {
        "title": metric_id.replace("-", " ").title(),
        "summary": "Quantitative statistical observation.",
        "hint": "Derived from historical portfolio price series and transaction dates.",
        "interpretation": "Inspect the methodology documentation for exact formula bounds.",
        "category": "Other",
    }
