"""Portfolio analytics orchestration over normalized cached market data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from ..domain import Lot, Portfolio
from ..market_data import MarketDataResult
from .facts import ReturnFacts
from .heuristics import investigation_flags
from .metrics import metric_snapshot, point_returns


@dataclass(frozen=True, slots=True)
class PortfolioSeries:
    value: pd.Series
    contributions: pd.Series
    returns: pd.Series


def _close_series(result: MarketDataResult) -> pd.Series:
    return result.frame["close"].astype(float).rename(result.symbol)


def build_portfolio_series(lots: list[Lot], prices: dict[str, pd.Series]) -> PortfolioSeries:
    if not lots:
        empty = pd.Series(dtype=float)
        return PortfolioSeries(empty, empty, empty)
    indices = [series.index for series in prices.values() if not series.empty]
    if not indices:
        empty = pd.Series(dtype=float)
        return PortfolioSeries(empty, empty, empty)
    common_index = indices[0]
    for index in indices[1:]:
        common_index = common_index.union(index)
    common_index = pd.DatetimeIndex(common_index).sort_values().unique()
    values = pd.DataFrame(index=common_index)
    contributions = pd.Series(0.0, index=common_index, name="contributions")

    by_symbol: dict[str, list[Lot]] = {}
    for lot in lots:
        by_symbol.setdefault(lot.symbol, []).append(lot)

    for symbol, symbol_lots in by_symbol.items():
        close = prices[symbol].reindex(common_index).ffill()
        quantity = pd.Series(0.0, index=common_index)
        for lot in symbol_lots:
            eligible = common_index[common_index >= pd.Timestamp(lot.entry_date)]
            if eligible.empty:
                continue
            activation_position = int(
                np.searchsorted(common_index.to_numpy(), eligible[0].to_datetime64())
            )
            quantity.iloc[activation_position:] += float(lot.quantity)
            contribution = float(lot.quantity * lot.entry_price + lot.fees)
            contributions.iloc[activation_position] = (
                float(contributions.iloc[activation_position]) + contribution
            )
        values[symbol] = close * quantity

    total_value = values.fillna(0.0).sum(axis=1)
    active = total_value > 0.0
    total_value = total_value[active].rename("portfolio_value")
    contributions = contributions.reindex(total_value.index).fillna(0.0)
    previous = total_value.shift(1)
    returns = (
        ((total_value - previous - contributions) / previous)
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )
    returns.name = "portfolio_return"
    return PortfolioSeries(total_value, contributions, returns)


def _serialize_metrics(facts: ReturnFacts) -> list[dict[str, object]]:
    return [item.to_dict() for item in [*point_returns(facts), *metric_snapshot(facts)]]


def _position_facts(
    lots: list[Lot], prices: dict[str, pd.Series]
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    rows: list[dict[str, Any]] = []
    for symbol in sorted({lot.symbol for lot in lots}):
        symbol_lots = [lot for lot in lots if lot.symbol == symbol]
        quantity = sum(float(lot.quantity) for lot in symbol_lots)
        cost_basis = sum(float(lot.quantity * lot.entry_price + lot.fees) for lot in symbol_lots)
        latest_price = float(prices[symbol].dropna().iloc[-1])
        market_value = quantity * latest_price
        unrealized_pnl = market_value - cost_basis
        rows.append(
            {
                "symbol": symbol,
                "lot_count": len(symbol_lots),
                "quantity": quantity,
                "cost_basis": cost_basis,
                "average_entry_price": cost_basis / quantity if quantity else None,
                "latest_price": latest_price,
                "market_value": market_value,
                "unrealized_pnl": unrealized_pnl,
                "unrealized_pnl_ratio": unrealized_pnl / cost_basis if cost_basis else None,
                "latest_price_date": prices[symbol].dropna().index[-1].date().isoformat(),
            }
        )
    total_value = sum(row["market_value"] for row in rows)
    for row in rows:
        row["weight"] = row["market_value"] / total_value if total_value else 0.0
    weights = [float(row["weight"]) for row in rows]
    concentration = {
        "largest_weight": max(weights, default=0.0),
        "herfindahl_index": float(sum(weight**2 for weight in weights)),
        "effective_positions": 1.0 / sum(weight**2 for weight in weights)
        if weights and sum(weight**2 for weight in weights)
        else 0.0,
    }
    return rows, concentration


class AnalyticsEngine:
    def __init__(
        self,
        *,
        periods_per_year: int = 252,
        risk_free_rate: float = 0.06,
        confidence_level: float = 0.95,
    ) -> None:
        self.periods_per_year = periods_per_year
        self.risk_free_rate = risk_free_rate
        self.confidence_level = confidence_level

    def _facts(self, returns: pd.Series, benchmark_returns: pd.Series | None = None) -> ReturnFacts:
        return ReturnFacts(
            returns,
            benchmark_returns,
            periods_per_year=self.periods_per_year,
            risk_free_rate=self.risk_free_rate,
            confidence_level=self.confidence_level,
        )

    def analyze(
        self,
        portfolio: Portfolio,
        lots: list[Lot],
        market_data: dict[str, MarketDataResult],
    ) -> dict[str, Any]:
        benchmark_result = market_data[portfolio.benchmark_symbol]
        benchmark_close = _close_series(benchmark_result)
        benchmark_returns = benchmark_close.pct_change(fill_method=None).dropna()
        prices = {
            symbol: _close_series(result)
            for symbol, result in market_data.items()
            if symbol != portfolio.benchmark_symbol
        }
        series = build_portfolio_series(lots, prices)
        if series.returns.empty:
            raise ValueError("Portfolio requires at least two valued observations for analytics")

        portfolio_facts = self._facts(series.returns, benchmark_returns)
        benchmark_facts = self._facts(benchmark_returns)
        portfolio_metrics = _serialize_metrics(portfolio_facts)
        benchmark_metrics = _serialize_metrics(benchmark_facts)
        positions, concentration = _position_facts(lots, prices)

        holding_analytics: list[dict[str, Any]] = []
        for position in positions:
            symbol = position["symbol"]
            holding_returns = prices[symbol].pct_change(fill_method=None).dropna()
            facts = self._facts(holding_returns, benchmark_returns)
            holding_analytics.append({**position, "metrics": _serialize_metrics(facts)})

        correlation_series = {
            symbol: series.pct_change(fill_method=None) for symbol, series in prices.items()
        }
        correlation_series[portfolio.benchmark_symbol] = benchmark_returns
        correlation = pd.DataFrame(correlation_series).corr(min_periods=20)
        correlation_matrix = [
            [None if pd.isna(value) else float(value) for value in row]
            for row in correlation.to_numpy()
        ]

        aligned_benchmark = benchmark_returns.reindex(series.returns.index).dropna()
        portfolio_returns = series.returns.reindex(aligned_benchmark.index)
        portfolio_growth = (1.0 + portfolio_returns).cumprod()
        benchmark_growth = (1.0 + aligned_benchmark).cumprod()
        chart = [
            {
                "date": timestamp.date().isoformat(),
                "portfolio_growth": float(portfolio_growth.loc[timestamp]),
                "benchmark_growth": float(benchmark_growth.loc[timestamp]),
                "portfolio_value": float(series.value.reindex([timestamp], method="ffill").iloc[0]),
            }
            for timestamp in portfolio_growth.index
        ]

        source_rows = [
            {
                "symbol": result.symbol,
                "source": result.source,
                "cache_status": result.cache_status,
                "available_start": result.available_start.isoformat(),
                "available_end": result.available_end.isoformat(),
                "downloaded_rows": result.downloaded_rows,
            }
            for result in market_data.values()
        ]
        warnings = [
            f"{result.symbol} latest cached session is {result.available_end.isoformat()}"
            for result in market_data.values()
            if result.available_end < datetime.now(UTC).date()
        ]
        total_cost = sum(float(row["cost_basis"]) for row in positions)
        current_value = sum(float(row["market_value"]) for row in positions)
        summary = {
            "current_value": current_value,
            "total_cost_basis": total_cost,
            "unrealized_pnl": current_value - total_cost,
            "unrealized_pnl_ratio": (current_value - total_cost) / total_cost
            if total_cost
            else None,
            "symbols": len(positions),
            "lots": len(lots),
            **concentration,
        }
        return {
            "schema_version": "portfolio-analytics-snapshot@1.0.0",
            "generated_at": datetime.now(UTC).isoformat(),
            "portfolio": portfolio.model_dump(mode="json"),
            "summary": summary,
            "portfolio_metrics": portfolio_metrics,
            "benchmark": {
                "symbol": portfolio.benchmark_symbol,
                "metrics": benchmark_metrics,
            },
            "holdings": holding_analytics,
            "correlation": {
                "labels": list(correlation.columns),
                "matrix": correlation_matrix,
            },
            "timeseries": chart,
            "heuristics": investigation_flags(portfolio_metrics, holding_analytics, concentration),
            "market_data": source_rows,
            "parameters": {
                "periods_per_year": self.periods_per_year,
                "risk_free_rate": self.risk_free_rate,
                "confidence_level": self.confidence_level,
                "price_adjustment": "auto-adjusted OHLC",
            },
            "warnings": warnings,
        }
