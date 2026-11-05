"""Reusable return facts materialized once per instrument and benchmark pair."""

from __future__ import annotations

from functools import cached_property

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, skew


class ReturnFacts:
    def __init__(
        self,
        returns: pd.Series,
        benchmark_returns: pd.Series | None = None,
        *,
        periods_per_year: int = 252,
        risk_free_rate: float = 0.06,
        confidence_level: float = 0.95,
    ) -> None:
        self.returns = pd.to_numeric(returns, errors="coerce").dropna().astype(float).sort_index()
        self.benchmark_returns = (
            pd.to_numeric(benchmark_returns, errors="coerce").dropna().astype(float).sort_index()
            if benchmark_returns is not None
            else None
        )
        self.periods_per_year = periods_per_year
        self.risk_free_rate = risk_free_rate
        self.confidence_level = confidence_level

    @cached_property
    def wealth(self) -> pd.Series:
        return (1.0 + self.returns).cumprod()

    @cached_property
    def drawdown(self) -> pd.Series:
        if self.wealth.empty:
            return self.wealth
        return self.wealth / self.wealth.cummax() - 1.0

    @cached_property
    def aligned(self) -> pd.DataFrame:
        if self.benchmark_returns is None:
            return pd.DataFrame(columns=["asset", "benchmark"])
        return pd.concat(
            [self.returns.rename("asset"), self.benchmark_returns.rename("benchmark")],
            axis=1,
            join="inner",
        ).dropna()

    @cached_property
    def active_returns(self) -> pd.Series:
        if self.aligned.empty:
            return pd.Series(dtype=float)
        return self.aligned["asset"] - self.aligned["benchmark"]

    @cached_property
    def annualized_return(self) -> float | None:
        if len(self.returns) < 2 or (self.returns <= -1.0).any():
            return None
        total_growth = float(np.prod(1.0 + self.returns.to_numpy(dtype=float)))
        return float(total_growth ** (self.periods_per_year / len(self.returns)) - 1.0)

    @cached_property
    def annualized_volatility(self) -> float | None:
        if len(self.returns) < 2:
            return None
        return float(
            np.std(self.returns.to_numpy(dtype=float), ddof=1) * np.sqrt(self.periods_per_year)
        )

    @cached_property
    def downside_deviation(self) -> float | None:
        if self.returns.empty:
            return None
        target = (1.0 + self.risk_free_rate) ** (1.0 / self.periods_per_year) - 1.0
        shortfall = np.minimum(self.returns.to_numpy() - target, 0.0)
        return float(np.sqrt(np.mean(np.square(shortfall))) * np.sqrt(self.periods_per_year))

    @cached_property
    def maximum_drawdown(self) -> float | None:
        if self.drawdown.empty:
            return None
        return float(np.min(self.drawdown.to_numpy(dtype=float)))

    @cached_property
    def current_drawdown(self) -> float | None:
        return float(self.drawdown.to_numpy(dtype=float)[-1]) if not self.drawdown.empty else None

    @cached_property
    def value_at_risk(self) -> float | None:
        if len(self.returns) < 20:
            return None
        quantile = float(np.quantile(self.returns, 1.0 - self.confidence_level))
        return -quantile

    @cached_property
    def conditional_value_at_risk(self) -> float | None:
        if self.value_at_risk is None:
            return None
        threshold = -self.value_at_risk
        tail = self.returns[self.returns <= threshold]
        return float(-tail.mean()) if not tail.empty else None

    @cached_property
    def skewness(self) -> float | None:
        return float(skew(self.returns, bias=False)) if len(self.returns) >= 3 else None

    @cached_property
    def excess_kurtosis(self) -> float | None:
        return (
            float(kurtosis(self.returns, fisher=True, bias=False))
            if len(self.returns) >= 4
            else None
        )

    @cached_property
    def beta(self) -> float | None:
        if len(self.aligned) < 2:
            return None
        asset = self.aligned["asset"].to_numpy(dtype=float)
        benchmark = self.aligned["benchmark"].to_numpy(dtype=float)
        benchmark_variance = float(np.var(benchmark, ddof=1))
        if benchmark_variance == 0.0:
            return None
        covariance = float(np.cov(asset, benchmark, ddof=1)[0, 1])
        return covariance / benchmark_variance

    @cached_property
    def correlation(self) -> float | None:
        if len(self.aligned) < 2:
            return None
        result = float(
            np.corrcoef(
                self.aligned["asset"].to_numpy(dtype=float),
                self.aligned["benchmark"].to_numpy(dtype=float),
            )[0, 1]
        )
        return result if np.isfinite(result) else None

    @cached_property
    def r_squared(self) -> float | None:
        return self.correlation**2 if self.correlation is not None else None

    @cached_property
    def tracking_error(self) -> float | None:
        if len(self.active_returns) < 2:
            return None
        return float(
            np.std(self.active_returns.to_numpy(dtype=float), ddof=1)
            * np.sqrt(self.periods_per_year)
        )

    @cached_property
    def jensen_alpha(self) -> float | None:
        beta = self.beta
        if beta is None or self.aligned.empty:
            return None
        risk_free_daily = (1.0 + self.risk_free_rate) ** (1.0 / self.periods_per_year) - 1.0
        alpha_daily = (
            float(np.mean(self.aligned["asset"].to_numpy(dtype=float)))
            - risk_free_daily
            - beta
            * (float(np.mean(self.aligned["benchmark"].to_numpy(dtype=float))) - risk_free_daily)
        )
        return float(alpha_daily * self.periods_per_year)

    @cached_property
    def alpha_residuals(self) -> pd.Series:
        if self.beta is None or self.aligned.empty:
            return pd.Series(dtype=float)
        risk_free_daily = (1.0 + self.risk_free_rate) ** (1.0 / self.periods_per_year) - 1.0
        expected = risk_free_daily + self.beta * (self.aligned["benchmark"] - risk_free_daily)
        residuals: pd.Series = self.aligned["asset"] - expected
        return residuals

    @cached_property
    def alpha_skewness(self) -> float | None:
        return (
            float(skew(self.alpha_residuals, bias=False))
            if len(self.alpha_residuals) >= 3
            else None
        )

    @cached_property
    def alpha_excess_kurtosis(self) -> float | None:
        return (
            float(kurtosis(self.alpha_residuals, fisher=True, bias=False))
            if len(self.alpha_residuals) >= 4
            else None
        )

    @cached_property
    def stress_alpha(self) -> float | None:
        if self.alpha_residuals.empty:
            return None
        threshold = float(np.quantile(self.aligned["benchmark"].to_numpy(dtype=float), 0.05))
        values = self.alpha_residuals[self.aligned["benchmark"] <= threshold]
        return (
            float(np.mean(values.to_numpy(dtype=float)) * self.periods_per_year)
            if not values.empty
            else None
        )

    @cached_property
    def up_capture(self) -> float | None:
        if self.aligned.empty:
            return None
        up = self.aligned[self.aligned["benchmark"] > 0]
        denominator = float(np.mean(up["benchmark"].to_numpy(dtype=float))) if not up.empty else 0.0
        return (
            float(np.mean(up["asset"].to_numpy(dtype=float)) / denominator) if denominator else None
        )

    @cached_property
    def down_capture(self) -> float | None:
        if self.aligned.empty:
            return None
        down = self.aligned[self.aligned["benchmark"] < 0]
        denominator = (
            float(np.mean(down["benchmark"].to_numpy(dtype=float))) if not down.empty else 0.0
        )
        return (
            float(np.mean(down["asset"].to_numpy(dtype=float)) / denominator)
            if denominator
            else None
        )

    @cached_property
    def active_hit_rate(self) -> float | None:
        return (
            float(np.mean(self.active_returns.to_numpy(dtype=float) > 0))
            if not self.active_returns.empty
            else None
        )

    @cached_property
    def rolling_volatility_20d(self) -> float | None:
        if len(self.returns) < 20:
            return None
        return float(
            np.std(self.returns.tail(20).to_numpy(dtype=float), ddof=1)
            * np.sqrt(self.periods_per_year)
        )
