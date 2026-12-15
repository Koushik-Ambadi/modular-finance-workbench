"""Versioned metric registry built exclusively from reusable ReturnFacts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np
import pandas as pd

from .facts import ReturnFacts
from .glossary import get_metric_hint

MetricCategory = Literal["fact", "derived"]


def _safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0.0:
        return None
    return numerator / denominator


@dataclass(frozen=True, slots=True)
class MetricValue:
    id: str
    label: str
    category: MetricCategory
    value: float | None
    unit: str
    method: str
    observations: int
    warning: str | None = None
    plain_title: str | None = None
    plain_hint: str | None = None
    interpretation: str | None = None

    def to_dict(self, *, include_glossary: bool = True) -> dict[str, object]:
        payload = asdict(self)
        if not include_glossary:
            payload.pop("plain_title", None)
            payload.pop("plain_hint", None)
            payload.pop("interpretation", None)
        return payload


def _metric(
    metric_id: str,
    label: str,
    category: MetricCategory,
    value: float | None,
    unit: str,
    observations: int,
    *,
    warning: str | None = None,
) -> MetricValue:
    if value is not None and not np.isfinite(value):
        value = None
        warning = warning or "Result was non-finite."
    if value is None and warning is None:
        warning = "Insufficient or degenerate observations."
    hint_info = get_metric_hint(metric_id)
    return MetricValue(
        metric_id,
        label,
        category,
        value,
        unit,
        f"{metric_id}@1.0.0",
        observations,
        warning,
        hint_info.get("title"),
        hint_info.get("hint"),
        hint_info.get("interpretation"),
    )


def metric_snapshot(facts: ReturnFacts) -> list[MetricValue]:
    count = len(facts.returns)
    aligned_count = len(facts.aligned)
    annual_return = facts.annualized_return
    volatility = facts.annualized_volatility
    downside = facts.downside_deviation
    maximum_drawdown = facts.maximum_drawdown
    beta = facts.beta
    tracking_error = facts.tracking_error
    annual_active_return = (
        float(facts.active_returns.mean() * facts.periods_per_year)
        if not facts.active_returns.empty
        else None
    )
    values = [
        _metric("annualized-return", "Annualized return", "fact", annual_return, "ratio", count),
        _metric(
            "annualized-volatility", "Annualized volatility", "fact", volatility, "ratio", count
        ),
        _metric(
            "rolling-volatility-20d",
            "20-day rolling volatility",
            "fact",
            facts.rolling_volatility_20d,
            "ratio",
            count,
        ),
        _metric("downside-deviation", "Downside deviation", "fact", downside, "ratio", count),
        _metric("maximum-drawdown", "Maximum drawdown", "fact", maximum_drawdown, "ratio", count),
        _metric(
            "current-drawdown", "Current drawdown", "fact", facts.current_drawdown, "ratio", count
        ),
        _metric(
            "historical-var",
            f"Historical VaR {facts.confidence_level:.0%}",
            "fact",
            facts.value_at_risk,
            "ratio",
            count,
        ),
        _metric(
            "historical-cvar",
            f"Historical CVaR {facts.confidence_level:.0%}",
            "fact",
            facts.conditional_value_at_risk,
            "ratio",
            count,
        ),
        _metric("return-skewness", "Return skewness", "fact", facts.skewness, "number", count),
        _metric(
            "return-excess-kurtosis",
            "Return excess kurtosis",
            "fact",
            facts.excess_kurtosis,
            "number",
            count,
        ),
        _metric("beta", "Beta", "fact", beta, "number", aligned_count),
        _metric(
            "benchmark-correlation",
            "Benchmark correlation",
            "fact",
            facts.correlation,
            "number",
            aligned_count,
        ),
        _metric(
            "regression-r-squared", "Regression R²", "fact", facts.r_squared, "ratio", aligned_count
        ),
        _metric("jensen-alpha", "Jensen alpha", "fact", facts.jensen_alpha, "ratio", aligned_count),
        _metric(
            "alpha-skewness",
            "Alpha residual skewness",
            "fact",
            facts.alpha_skewness,
            "number",
            aligned_count,
        ),
        _metric(
            "alpha-excess-kurtosis",
            "Alpha residual excess kurtosis",
            "fact",
            facts.alpha_excess_kurtosis,
            "number",
            aligned_count,
        ),
        _metric(
            "stress-alpha-5pct",
            "Stress alpha (worst 5% benchmark days)",
            "fact",
            facts.stress_alpha,
            "ratio",
            aligned_count,
        ),
        _metric("tracking-error", "Tracking error", "fact", tracking_error, "ratio", aligned_count),
        _metric("up-capture", "Up capture", "fact", facts.up_capture, "ratio", aligned_count),
        _metric("down-capture", "Down capture", "fact", facts.down_capture, "ratio", aligned_count),
        _metric(
            "active-hit-rate",
            "Active return hit rate",
            "fact",
            facts.active_hit_rate,
            "ratio",
            aligned_count,
        ),
    ]
    excess_return = annual_return - facts.risk_free_rate if annual_return is not None else None
    sharpe = _safe_ratio(excess_return, volatility)
    sortino = _safe_ratio(excess_return, downside)
    information = _safe_ratio(annual_active_return, tracking_error)
    calmar = _safe_ratio(annual_return, abs(maximum_drawdown) if maximum_drawdown else None)
    treynor = _safe_ratio(excess_return, beta)
    values.extend(
        [
            _metric("sharpe-ratio", "Sharpe ratio", "derived", sharpe, "number", count),
            _metric("sortino-ratio", "Sortino ratio", "derived", sortino, "number", count),
            _metric(
                "information-ratio",
                "Information ratio",
                "derived",
                information,
                "number",
                aligned_count,
            ),
            _metric("calmar-ratio", "Calmar ratio", "derived", calmar, "number", count),
            _metric("treynor-ratio", "Treynor ratio", "derived", treynor, "number", aligned_count),
        ]
    )
    return values


def point_returns(facts: ReturnFacts) -> list[MetricValue]:
    horizons = (
        (1, "1D"),
        (5, "5D"),
        (21, "1M"),
        (63, "3M"),
        (126, "6M"),
        (252, "1Y"),
        (756, "3Y"),
        (1260, "5Y"),
    )
    results: list[MetricValue] = []
    for observations, label in horizons:
        if len(facts.returns) < observations:
            value = None
        else:
            returns = facts.returns.tail(observations).to_numpy(dtype=float)
            value = float(np.prod(1.0 + returns) - 1.0)
        results.append(
            _metric(
                f"point-return-{label.lower()}",
                f"{label} return",
                "fact",
                value,
                "ratio",
                min(len(facts.returns), observations),
            )
        )
    return results


def metric_catalog() -> list[dict[str, object]]:
    """Return stable runtime metadata without calculating portfolio data."""
    empty = ReturnFacts(pd.Series(dtype=float))
    return [
        {
            "id": item.id,
            "label": item.label,
            "category": item.category,
            "unit": item.unit,
            "method": item.method,
            "plain_title": item.plain_title,
            "plain_hint": item.plain_hint,
            "interpretation": item.interpretation,
            "methodology_url": "/methodology",
        }
        for item in [*point_returns(empty), *metric_snapshot(empty)]
    ]
