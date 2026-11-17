"""Plain-English metric glossary and non-technical interpretation hints."""

from __future__ import annotations

from typing import Any

METRIC_GLOSSARY: dict[str, dict[str, Any]] = {
    "annualized-return": {
        "title": "Annual Growth Rate (CAGR)",
        "summary": "Compounded annual growth rate of your investment.",
        "hint": "Tells you the average speed your money grew each year. If it is 15%, your money doubled approximately every 5 years.",
        "interpretation": "Higher is better. Compare with Bank Fixed Deposit (~7%) and Nifty 50 (~12-14%).",
        "category": "Return",
    },
    "annualized-volatility": {
        "title": "Yearly Volatility (Price Fluctuations)",
        "summary": "How wildly your portfolio value swings up and down across a year.",
        "hint": "Think of this as the bumpiness of the ride. Lower means a calmer, steadier journey; higher means a rollercoaster ride.",
        "interpretation": "10-15% is calm; 15-22% is normal equity volatility; >25% indicates high turbulence.",
        "category": "Risk",
    },
    "rolling-volatility-20d": {
        "title": "Recent Month Volatility (20-Day)",
        "summary": "Price turbulence over the most recent 20 trading days (~1 calendar month).",
        "hint": "Detects if recent days have been abnormally rocky compared to long-term history.",
        "interpretation": "If recent volatility is significantly higher than annualized volatility, the market is undergoing turbulence.",
        "category": "Risk",
    },
    "downside-deviation": {
        "title": "Downside Risk (Bad Drops Only)",
        "summary": "Measures volatility only when your portfolio drops below target return.",
        "hint": "Unlike total volatility, this ignores happy upward spikes and only counts painful drops. This is the risk that actually hurts.",
        "interpretation": "Lower is better. Used directly to calculate the Sortino ratio.",
        "category": "Risk",
    },
    "maximum-drawdown": {
        "title": "Maximum Historical Plunge",
        "summary": "The deepest drop from an all-time peak to trough in portfolio history.",
        "hint": "The worst-case paper loss you would have experienced if you invested at the absolute top before a crash.",
        "interpretation": "-5% to -10% is very mild; -10% to -20% is typical for equities; -25% or worse requires strong stomach.",
        "category": "Risk",
    },
    "current-drawdown": {
        "title": "Current Distance from Peak",
        "summary": "How far below your portfolio's highest record value you are right now.",
        "hint": "0% means your portfolio is sitting at an all-time record high today!",
        "interpretation": "Shows how much ground needs to be regained to reach a new record high.",
        "category": "Risk",
    },
    "historical-var": {
        "title": "Value at Risk (95% Daily Safety Floor)",
        "summary": "Maximum loss expected on 19 out of every 20 trading days (95% of the time).",
        "hint": "On 95% of regular days, your daily paper loss will not be worse than this number.",
        "interpretation": "E.g., -1.5% means on normal days, expect no worse than 1.5% daily drawdown.",
        "category": "Risk",
    },
    "historical-cvar": {
        "title": "Expected Crash Day Loss (CVaR / Shortfall)",
        "summary": "The average loss on the worst 5% disaster days (when severe crashes strike).",
        "hint": "When extreme market panic hits (the worst 1 day in 20), this is the average drop you suffered on those bad days.",
        "interpretation": "Lower negative percentage is safer. Shows your disaster-day exposure.",
        "category": "Risk",
    },
    "return-skewness": {
        "title": "Return Asymmetry (Skewness)",
        "summary": "Whether returns are tilted toward positive surprises or negative crashes.",
        "hint": "Negative skew means small steady gains punctuated by sudden sharp drops. Positive skew means big upside surprises.",
        "interpretation": "Values close to 0 are balanced. Highly negative values (< -0.5) warn of crash risk.",
        "category": "Distribution",
    },
    "return-excess-kurtosis": {
        "title": "Fat-Tail Risk (Black Swan Chance)",
        "summary": "How frequently extreme, unexpected freak events happen relative to normal statistics.",
        "hint": "High excess kurtosis means extreme jump days happen much more often than textbook theories predict.",
        "interpretation": ">1.0 means 'fat tails' with occasional wild surprises.",
        "category": "Distribution",
    },
    "beta": {
        "title": "Market Sensitivity (Beta)",
        "summary": "How strongly your portfolio moves with market index (Nifty 50) swings.",
        "hint": "Beta = 1.0 moves hand-in-hand with Nifty. Beta = 0.8 means if Nifty drops 10%, you drop only ~8% (defensive). Beta = 1.3 means you swing 30% more aggressively.",
        "interpretation": "<1.0 is defensive & steady; 1.0 is market-matching; >1.2 is high-beta aggressive.",
        "category": "Benchmark Comparison",
    },
    "benchmark-correlation": {
        "title": "Market Synchronization (Correlation)",
        "summary": "Linear direction and strength of daily movement with the market benchmark.",
        "hint": "1.0 means identical lockstep movement; 0.0 means completely independent behaviour.",
        "interpretation": "0.7 to 0.95 is common for diversified Indian stock portfolios.",
        "category": "Benchmark Comparison",
    },
    "regression-r-squared": {
        "title": "Market-Driven Proportion (R²)",
        "summary": "Percentage of your returns explained purely by general stock market tides.",
        "hint": "Shows whether your gains came from general market rising tides (high R²) or your own individual stock selection (lower R²).",
        "interpretation": "60-80% is typical. Lower R² means high active stock-picking divergence.",
        "category": "Benchmark Comparison",
    },
    "jensen-alpha": {
        "title": "Stock-Picking Edge (Jensen's Alpha)",
        "summary": "Excess annual return generated above what was expected for the risk taken.",
        "hint": "The true test of investment skill! Positive alpha means you beat the market after adjusting for volatility.",
        "interpretation": "+2% to +5% is solid outperformance; > +5% is exceptional.",
        "category": "Return",
    },
    "alpha-skewness": {
        "title": "Alpha Residual Skewness",
        "summary": "Directional tilt of unexplained stock-specific gains.",
        "hint": "Measures whether your stock picks generate positive or negative idiosyncratic surprises.",
        "interpretation": "Positive means good surprises happen more frequently.",
        "category": "Distribution",
    },
    "alpha-excess-kurtosis": {
        "title": "Alpha Tail Thickness",
        "summary": "Outlier tendency in stock-specific returns.",
        "hint": "High values indicate rare company-specific shocks.",
        "interpretation": "Higher means occasional large company-specific news jumps.",
        "category": "Distribution",
    },
    "stress-alpha-5pct": {
        "title": "Crash-Day Defense (Stress Alpha)",
        "summary": "How your holdings performed during the market's worst 5% crash days.",
        "hint": "Did your stocks protect you when the broader market was crashing? Positive means your portfolio acted like a shield.",
        "interpretation": "Positive values indicate superior downside defense during panic days.",
        "category": "Risk",
    },
    "tracking-error": {
        "title": "Benchmark Divergence (Tracking Error)",
        "summary": "Consistency with which your portfolio deviates from the benchmark index.",
        "hint": "A low tracking error means you hug the index closely; a high tracking error means you chart your own independent course.",
        "interpretation": "2-4% is index-like; 6-12% is an active, independent stock portfolio.",
        "category": "Benchmark Comparison",
    },
    "up-capture": {
        "title": "Bull Market Participation (Up Capture)",
        "summary": "Percentage of the market's rally you capture when stocks are rising.",
        "hint": "If this is 110%, you gained 11% whenever the market gained 10%.",
        "interpretation": "Higher is better. Aim for Up Capture > 100%.",
        "category": "Benchmark Comparison",
    },
    "down-capture": {
        "title": "Bear Market Cushion (Down Capture)",
        "summary": "Percentage of the market's decline you suffer when stocks are crashing.",
        "hint": "If this is 80%, you lost only 8% when the broader market crashed 10%. A true safety cushion!",
        "interpretation": "Lower is better. Ideally, Up Capture > Down Capture.",
        "category": "Benchmark Comparison",
    },
    "active-hit-rate": {
        "title": "Daily Win Rate vs Market",
        "summary": "Percentage of trading days your portfolio beat the benchmark index.",
        "hint": "How often you end the day ahead of Nifty 50. Above 50% means you win more days than you lose.",
        "interpretation": "52-58% is a very strong active equity hit rate.",
        "category": "Benchmark Comparison",
    },
    "sharpe-ratio": {
        "title": "Sharpe Ratio (Risk-to-Reward)",
        "summary": "Excess return earned per unit of total volatility.",
        "hint": "The industry standard scorecard. Tells you whether high returns came from smart investing or taking crazy risks.",
        "interpretation": "<1.0 is mediocre; 1.0 - 1.9 is good; 2.0+ is outstanding.",
        "category": "Derived Ratio",
    },
    "sortino-ratio": {
        "title": "Sortino Ratio (Smart Risk-to-Reward)",
        "summary": "Excess return earned per unit of downside (harmful) risk only.",
        "hint": "Better than Sharpe! It does NOT punish your portfolio for rapid upward surges. It only penalizes harmful drops.",
        "interpretation": ">1.0 is good; >2.0 is stellar. High Sortino means great upside with minimal stomach drops.",
        "category": "Derived Ratio",
    },
    "information-ratio": {
        "title": "Consistency of Alpha (Information Ratio)",
        "summary": "Active return achieved relative to tracking error risk.",
        "hint": "Measures how consistently you beat the benchmark month after month.",
        "interpretation": ">0.5 is good; >1.0 is world-class fund manager territory.",
        "category": "Derived Ratio",
    },
    "calmar-ratio": {
        "title": "Calmar Ratio (Return vs Worst Drawdown)",
        "summary": "Annual return divided by your deepest historical drawdown.",
        "hint": "Tells you if your returns are worth the deepest stomach drop you had to endure along the way.",
        "interpretation": ">1.0 is healthy; >2.0 means annual gains are more than double the deepest crash.",
        "category": "Derived Ratio",
    },
    "treynor-ratio": {
        "title": "Treynor Ratio (Return vs Market Risk)",
        "summary": "Excess return earned per unit of market sensitivity (beta).",
        "hint": "Shows how well you were compensated for taking market risk.",
        "interpretation": "Higher is better when beta is positive.",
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
            "hint": f"Shows what 100 invested exactly {horizon} ago would have become today.",
            "interpretation": "Positive means gains, negative means losses over this window.",
            "category": "Return",
        }

    return {
        "title": metric_id.replace("-", " ").title(),
        "summary": "Quantitative statistical observation.",
        "hint": "Derived from historical portfolio price series and transaction dates.",
        "interpretation": "Inspect the methodology documentation for exact formula bounds.",
        "category": "Other",
    }
