"""Portfolio analytics orchestration over normalized cached market data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal

import numpy as np
import pandas as pd

from ..domain import Lot, Portfolio, Sale
from ..market_data import MarketDataResult
from .accounting import FifoLedger, RealizedSale, build_fifo_ledger
from .facts import ReturnFacts
from .heuristics import investigation_flags
from .metrics import metric_snapshot, point_returns
from .names import resolve_asset_name


@dataclass(frozen=True, slots=True)
class PortfolioSeries:
    value: pd.Series
    external_flows: pd.Series
    returns: pd.Series


def _close_series(result: MarketDataResult) -> pd.Series:
    return result.frame["close"].astype(float).rename(result.symbol)


def build_portfolio_series(
    lots: list[Lot], prices: dict[str, pd.Series], sales: list[Sale] | None = None
) -> PortfolioSeries:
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
    external_flows = pd.Series(0.0, index=common_index, name="external_flows")

    by_symbol: dict[str, list[Lot]] = {}
    for lot in lots:
        by_symbol.setdefault(lot.symbol, []).append(lot)

    for symbol, symbol_lots in by_symbol.items():
        close = prices[symbol].reindex(common_index).ffill()
        valid_dates = close.dropna().index
        quantity = pd.Series(0.0, index=common_index)
        if not valid_dates.empty:
            for lot in symbol_lots:
                eligible = valid_dates[valid_dates >= pd.Timestamp(lot.entry_date)]
                if eligible.empty:
                    continue
                activation_position = int(
                    np.searchsorted(common_index.to_numpy(), eligible[0].to_datetime64())
                )
                quantity.iloc[activation_position:] += float(lot.quantity)
                contribution = float(lot.quantity * lot.entry_price + lot.fees)
                external_flows.iloc[activation_position] = (
                    float(external_flows.iloc[activation_position]) + contribution
                )
            for sale in [item for item in sales or [] if item.symbol == symbol]:
                eligible = valid_dates[valid_dates >= pd.Timestamp(sale.sold_at.date())]
                if eligible.empty:
                    continue
                activation_position = int(
                    np.searchsorted(common_index.to_numpy(), eligible[0].to_datetime64())
                )
                quantity.iloc[activation_position:] -= float(sale.quantity)
                net_proceeds = float(sale.quantity * sale.sale_price - sale.fees)
                external_flows.iloc[activation_position] = (
                    float(external_flows.iloc[activation_position]) - net_proceeds
                )
        values[symbol] = close * quantity

    total_value = values.fillna(0.0).sum(axis=1)
    active = (total_value > 0.0) | (external_flows.abs() > 1e-12)
    total_value = total_value[active].rename("portfolio_value")
    external_flows = external_flows.reindex(total_value.index).fillna(0.0)
    previous = total_value.shift(1)
    valid_previous = previous.where(previous > 1e-12)
    returns = (
        ((total_value - valid_previous - external_flows) / valid_previous)
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )
    returns.name = "portfolio_return"
    return PortfolioSeries(total_value, external_flows, returns)


def _serialize_metrics(
    facts: ReturnFacts, *, include_glossary: bool = True, compact: bool = False
) -> list[dict[str, object]]:
    items = [*point_returns(facts), *metric_snapshot(facts)]
    if compact:
        result: list[dict[str, object]] = []
        for item in items:
            entry: dict[str, object] = {"id": item.id, "value": item.value}
            if item.warning and item.value is None:
                entry["warning"] = item.warning
            result.append(entry)
        return result
    return [item.to_dict(include_glossary=include_glossary) for item in items]


def _position_facts(
    lots: list[Lot],
    ledger: FifoLedger,
    prices: dict[str, pd.Series],
    data_errors: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    rows: list[dict[str, Any]] = []
    for symbol in sorted({lot.symbol for lot in lots}):
        symbol_lots = [lot for lot in lots if lot.symbol == symbol]
        position = ledger.positions[symbol]
        realized_pnl = sum(
            item.realized_pnl for item in ledger.realized_sales if item.symbol == symbol
        )
        realized_count = sum(1 for item in ledger.realized_sales if item.symbol == symbol)
        is_ipo = any("IPO ALLOTMENT" in (lot.note or "").upper() for lot in symbol_lots) or any(
            "IPO LISTING" in (item.note or "").upper()
            for item in ledger.realized_sales
            if item.symbol == symbol
        )
        asset_name = resolve_asset_name(
            symbol, next((lot.asset_name for lot in reversed(symbol_lots) if lot.asset_name), "")
        )
        row: dict[str, Any] = {
            "symbol": symbol,
            "asset_name": asset_name,
            "is_ipo": is_ipo,
            "status": (
                "closed"
                if position.quantity <= 1e-9
                else ("unavailable" if symbol not in prices else "open")
            ),
            "market_data_error": data_errors.get(symbol),
            "lot_count": len(symbol_lots),
            "sale_count": realized_count,
            "quantity": position.quantity,
            "cost_basis": position.cost_basis,
            "average_entry_price": position.average_entry_price,
            "realized_pnl": realized_pnl,
            "latest_price": None,
            "market_value": None,
            "unrealized_pnl": None,
            "unrealized_pnl_ratio": None,
            "latest_price_date": None,
        }
        if symbol in prices and not prices[symbol].dropna().empty:
            latest_price = float(prices[symbol].dropna().iloc[-1])
            market_value = position.quantity * latest_price
            unrealized_pnl = market_value - position.cost_basis
            row.update(
                {
                    "status": "closed" if position.quantity <= 1e-9 else "open",
                    "latest_price": latest_price,
                    "market_value": market_value,
                    "unrealized_pnl": unrealized_pnl,
                    "unrealized_pnl_ratio": (
                        unrealized_pnl / position.cost_basis if position.cost_basis else None
                    ),
                    "latest_price_date": prices[symbol].dropna().index[-1].date().isoformat(),
                }
            )
        rows.append(row)
    total_value = sum(float(row["market_value"] or 0.0) for row in rows)
    for row in rows:
        row["weight"] = (
            float(row["market_value"]) / total_value
            if total_value and row["market_value"] is not None
            else None
        )
    weights = [float(row["weight"]) for row in rows if row["weight"] is not None]
    concentration = {
        "largest_weight": max(weights, default=0.0),
        "herfindahl_index": float(sum(weight**2 for weight in weights)),
        "effective_positions": 1.0 / sum(weight**2 for weight in weights)
        if weights and sum(weight**2 for weight in weights)
        else 0.0,
    }
    return rows, concentration


def _serialize_realized_sale(item: RealizedSale) -> dict[str, object]:
    return {
        "id": item.id,
        "symbol": item.symbol,
        "asset_name": resolve_asset_name(item.symbol),
        "sold_at": item.sold_at.isoformat(),
        "quantity": item.quantity,
        "sale_price": item.sale_price,
        "fees": item.fees,
        "gross_proceeds": item.gross_proceeds,
        "net_proceeds": item.net_proceeds,
        "cost_basis": item.cost_basis,
        "realized_pnl": item.realized_pnl,
        "realized_pnl_ratio": item.realized_pnl_ratio,
        "note": item.note,
    }


def _realized_summary(
    items: list[RealizedSale],
    start: date | None,
    end: date | None,
    label: str,
    *,
    include_events: bool = True,
) -> dict[str, object]:
    selected = [
        item
        for item in items
        if (start is None or item.sold_at.date() >= start)
        and (end is None or item.sold_at.date() <= end)
    ]
    cost_basis = sum(item.cost_basis for item in selected)
    pnl = sum(item.realized_pnl for item in selected)
    return {
        "label": label,
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "sale_count": len(selected),
        "quantity": sum(item.quantity for item in selected),
        "cost_basis": cost_basis,
        "net_proceeds": sum(item.net_proceeds for item in selected),
        "realized_pnl": pnl,
        "realized_pnl_ratio": pnl / cost_basis if cost_basis else None,
        "events": (
            [_serialize_realized_sale(item) for item in reversed(selected)]
            if include_events
            else []
        ),
    }


def _build_ipo_analytics(
    lots: list[Lot],
    sales: list[Sale],
    ledger: FifoLedger,
) -> dict[str, Any]:
    ipo_symbols = set()
    for lot in lots:
        if "IPO ALLOTMENT" in (lot.note or "").upper():
            ipo_symbols.add(lot.symbol)
    for sale in sales:
        if "IPO LISTING" in (sale.note or "").upper():
            ipo_symbols.add(sale.symbol)

    items: list[dict[str, Any]] = []
    for symbol in sorted(ipo_symbols):
        sym_lots = [lot for lot in lots if lot.symbol == symbol]
        sym_sales = [sale for sale in sales if sale.symbol == symbol]
        realized_sales = [rs for rs in ledger.realized_sales if rs.symbol == symbol]

        quantity = sum(float(lot.quantity) for lot in sym_lots)
        cost_basis = sum(float(lot.quantity * lot.entry_price + lot.fees) for lot in sym_lots)
        proceeds = sum(float(sale.quantity * sale.sale_price - sale.fees) for sale in sym_sales)
        realized_pnl = (
            sum(rs.realized_pnl for rs in realized_sales)
            if realized_sales
            else (proceeds - cost_basis)
        )
        realized_pnl_ratio = (realized_pnl / cost_basis) if cost_basis else 0.0

        allotment_date = min((lot.entry_date for lot in sym_lots), default=None)
        exit_date_dt = max((sale.sold_at for sale in sym_sales), default=None)
        exit_date = exit_date_dt.date() if hasattr(exit_date_dt, "date") else None

        holding_days = (
            (exit_date - allotment_date).days if (allotment_date and exit_date) else 0
        )
        asset_name = resolve_asset_name(
            symbol, next((lot.asset_name for lot in reversed(sym_lots) if lot.asset_name), "")
        )
        allotment_price = (cost_basis / quantity) if quantity else 0.0
        exit_price = (proceeds / quantity) if quantity else 0.0

        items.append(
            {
                "symbol": symbol,
                "asset_name": asset_name,
                "quantity": quantity,
                "allotment_price": allotment_price,
                "exit_price": exit_price,
                "allotment_date": allotment_date.isoformat() if allotment_date else None,
                "exit_date": exit_date.isoformat() if exit_date else None,
                "holding_days": holding_days,
                "cost_basis": cost_basis,
                "proceeds": proceeds,
                "realized_pnl": realized_pnl,
                "realized_pnl_ratio": realized_pnl_ratio,
            }
        )

    # Sort descending by allotment date so latest IPO appears first
    items.sort(key=lambda x: str(x.get("allotment_date") or ""), reverse=True)

    total_cost = sum(item["cost_basis"] for item in items)
    total_proceeds = sum(item["proceeds"] for item in items)
    total_pnl = sum(item["realized_pnl"] for item in items)
    return {
        "summary": {
            "count": len(items),
            "total_cost": total_cost,
            "total_proceeds": total_proceeds,
            "realized_pnl": total_pnl,
            "realized_pnl_ratio": (total_pnl / total_cost) if total_cost else 0.0,
            "gains_count": sum(1 for item in items if item["realized_pnl"] > 0),
            "losses_count": sum(1 for item in items if item["realized_pnl"] < 0),
        },
        "items": items,
    }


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
        sales: list[Sale],
        market_data: dict[str, MarketDataResult],
        *,
        data_errors: dict[str, str] | None = None,
        realized_period_start: date | None = None,
        realized_period_end: date | None = None,
        realized_period_label: str = "All time",
        compact: bool = False,
        include_glossary: bool = True,
        include_timeseries: bool = True,
        correlation_scope: Literal["all", "open"] = "all",
        include_realized_events: bool = True,
    ) -> dict[str, Any]:
        if compact:
            include_glossary = False
            include_timeseries = False
            correlation_scope = "open"
            include_realized_events = False
        if correlation_scope not in ("all", "open"):
            raise ValueError("correlation_scope must be 'all' or 'open'")

        errors = data_errors or {}
        holding_symbols = {lot.symbol for lot in lots}
        benchmark_result = market_data.get(portfolio.benchmark_symbol)
        benchmark_returns: pd.Series | None = None
        if benchmark_result is not None:
            benchmark_close = _close_series(benchmark_result)
            benchmark_returns = benchmark_close.pct_change(fill_method=None).dropna()

        gold_symbol = "GOLDBEES.NS"
        gold_result = market_data.get(gold_symbol)
        gold_returns: pd.Series | None = None
        if gold_result is not None:
            gold_close = _close_series(gold_result)
            gold_returns = gold_close.pct_change(fill_method=None).dropna()

        prices = {
            symbol: _close_series(result)
            for symbol, result in market_data.items()
            if symbol in holding_symbols
        }
        valued_lots = [lot for lot in lots if lot.symbol in prices]
        valued_sales = [sale for sale in sales if sale.symbol in prices]
        ledger = build_fifo_ledger(lots, sales, as_of=datetime.now(UTC).date())
        series = build_portfolio_series(valued_lots, prices, valued_sales)
        if series.returns.empty:
            raise ValueError("Portfolio requires at least two valued observations for analytics")

        portfolio_facts = self._facts(series.returns, benchmark_returns)
        portfolio_metrics = _serialize_metrics(
            portfolio_facts, include_glossary=include_glossary, compact=compact
        )
        benchmark_metrics = (
            _serialize_metrics(
                self._facts(benchmark_returns), include_glossary=include_glossary, compact=compact
            )
            if benchmark_returns is not None and not benchmark_returns.empty
            else []
        )
        positions, concentration = _position_facts(lots, ledger, prices, errors)

        holding_analytics: list[dict[str, Any]] = []
        for position in positions:
            symbol = position["symbol"]
            is_open = float(position.get("quantity") or 0.0) > 1e-9
            if compact and not is_open:
                continue
            if symbol not in prices or not is_open:
                holding_analytics.append({**position, "metrics": []})
                continue
            holding_returns = prices[symbol].pct_change(fill_method=None).dropna()
            facts = self._facts(holding_returns, benchmark_returns)
            holding_analytics.append(
                {
                    **position,
                    "metrics": _serialize_metrics(
                        facts, include_glossary=include_glossary, compact=compact
                    ),
                }
            )

        corr_symbols = (
            {
                symbol
                for symbol, pos in ledger.positions.items()
                if pos.quantity > 1e-9 and symbol in prices
            }
            if correlation_scope == "open"
            else set(prices.keys())
        )
        correlation_series = {
            symbol: prices[symbol].pct_change(fill_method=None) for symbol in sorted(corr_symbols)
        }
        if benchmark_returns is not None:
            correlation_series[portfolio.benchmark_symbol] = benchmark_returns
        if correlation_series:
            correlation = pd.DataFrame(correlation_series).corr(min_periods=20)
            correlation_matrix = [
                [None if pd.isna(value) else float(value) for value in row]
                for row in correlation.to_numpy()
            ]
            correlation_labels = [resolve_asset_name(col) for col in correlation.columns]
            correlation_columns = list(correlation.columns)
        else:
            correlation_matrix = []
            correlation_labels = []
            correlation_columns = []

        if benchmark_returns is not None:
            aligned_benchmark = benchmark_returns.reindex(series.returns.index).dropna()
            portfolio_returns = series.returns.reindex(aligned_benchmark.index)
        else:
            aligned_benchmark = None
            portfolio_returns = series.returns

        aligned_gold = (
            gold_returns.reindex(portfolio_returns.index).dropna()
            if gold_returns is not None
            else None
        )

        portfolio_growth = (1.0 + portfolio_returns).cumprod()
        benchmark_growth = (
            (1.0 + aligned_benchmark).cumprod()
            if aligned_benchmark is not None and not aligned_benchmark.empty
            else None
        )
        gold_growth = (
            (1.0 + aligned_gold).cumprod()
            if aligned_gold is not None and not aligned_gold.empty
            else None
        )
        fd_rate = 0.07
        fd_daily_rate = (1.0 + fd_rate) ** (1.0 / self.periods_per_year) - 1.0
        fd_growth = (1.0 + pd.Series(fd_daily_rate, index=portfolio_growth.index)).cumprod()

        chart = (
            [
                {
                    "date": timestamp.date().isoformat(),
                    "portfolio_growth": float(portfolio_growth.loc[timestamp]),
                    "benchmark_growth": (
                        float(benchmark_growth.loc[timestamp])
                        if benchmark_growth is not None and timestamp in benchmark_growth.index
                        else None
                    ),
                    "gold_growth": (
                        float(gold_growth.loc[timestamp])
                        if gold_growth is not None and timestamp in gold_growth.index
                        else None
                    ),
                    "fd_growth": (
                        float(fd_growth.loc[timestamp])
                        if timestamp in fd_growth.index
                        else None
                    ),
                    "portfolio_value": float(series.value.reindex([timestamp], method="ffill").iloc[0]),
                }
                for timestamp in portfolio_growth.index
            ]
            if include_timeseries
            else []
        )

        benchmark_facts = (
            self._facts(aligned_benchmark)
            if aligned_benchmark is not None and not aligned_benchmark.empty
            else None
        )
        gold_facts = (
            self._facts(aligned_gold)
            if aligned_gold is not None and not aligned_gold.empty
            else None
        )

        port_ann_ret = portfolio_facts.annualized_return
        port_tot_ret = float(portfolio_growth.iloc[-1] - 1.0) if not portfolio_growth.empty else 0.0

        nifty_ann_ret = benchmark_facts.annualized_return if benchmark_facts else None
        nifty_tot_ret = (
            float(benchmark_growth.iloc[-1] - 1.0)
            if benchmark_growth is not None and not benchmark_growth.empty
            else None
        )

        gold_ann_ret = gold_facts.annualized_return if gold_facts else None
        gold_tot_ret = (
            float(gold_growth.iloc[-1] - 1.0)
            if gold_growth is not None and not gold_growth.empty
            else None
        )

        fd_tot_ret = float(fd_growth.iloc[-1] - 1.0) if not fd_growth.empty else 0.0

        benchmark_spreads: list[str] = []
        if port_ann_ret is not None:
            diff_fd = port_ann_ret - fd_rate
            sign_fd = "+" if diff_fd >= 0 else ""
            benchmark_spreads.append(f"Annualized return vs Bank FD (7.0%): {sign_fd}{diff_fd:.1%}")

            if nifty_ann_ret is not None:
                diff_nifty = port_ann_ret - nifty_ann_ret
                sign_nifty = "+" if diff_nifty >= 0 else ""
                benchmark_spreads.append(f"Annualized return vs Nifty 50: {sign_nifty}{diff_nifty:.1%}")

            if gold_ann_ret is not None:
                diff_gold = port_ann_ret - gold_ann_ret
                sign_gold = "+" if diff_gold >= 0 else ""
                benchmark_spreads.append(f"Annualized return vs Gold ETF: {sign_gold}{diff_gold:.1%}")

        benchmark_comparison = {
            "portfolio": {
                "name": portfolio.name,
                "total_return": port_tot_ret,
                "annualized_return": port_ann_ret,
                "volatility": portfolio_facts.annualized_volatility,
                "max_drawdown": portfolio_facts.maximum_drawdown,
            },
            "benchmarks": [
                {
                    "id": "equity",
                    "name": resolve_asset_name(portfolio.benchmark_symbol),
                    "symbol": portfolio.benchmark_symbol,
                    "available": benchmark_result is not None,
                    "total_return": nifty_tot_ret,
                    "annualized_return": nifty_ann_ret,
                    "volatility": benchmark_facts.annualized_volatility if benchmark_facts else None,
                    "max_drawdown": benchmark_facts.maximum_drawdown if benchmark_facts else None,
                    "diff_annualized": (
                        port_ann_ret - nifty_ann_ret
                        if port_ann_ret is not None and nifty_ann_ret is not None
                        else None
                    ),
                },
                {
                    "id": "gold",
                    "name": "Gold (Nippon Gold ETF)",
                    "symbol": gold_symbol,
                    "available": gold_result is not None,
                    "total_return": gold_tot_ret,
                    "annualized_return": gold_ann_ret,
                    "volatility": gold_facts.annualized_volatility if gold_facts else None,
                    "max_drawdown": gold_facts.maximum_drawdown if gold_facts else None,
                    "diff_annualized": (
                        port_ann_ret - gold_ann_ret
                        if port_ann_ret is not None and gold_ann_ret is not None
                        else None
                    ),
                },
                {
                    "id": "fd",
                    "name": "Bank Fixed Deposit (7.0% p.a.)",
                    "symbol": "BANK_FD",
                    "available": True,
                    "total_return": fd_tot_ret,
                    "annualized_return": fd_rate,
                    "volatility": 0.0,
                    "max_drawdown": 0.0,
                    "diff_annualized": (
                        port_ann_ret - fd_rate
                        if port_ann_ret is not None
                        else None
                    ),
                },
            ],
            "benchmark_spreads": benchmark_spreads,
        }

        open_or_ref = {
            symbol
            for symbol, pos in ledger.positions.items()
            if pos.quantity > 1e-9
        } | {portfolio.benchmark_symbol, gold_symbol}
        source_rows = [
            {
                "symbol": result.symbol,
                "source": result.source,
                "cache_status": result.cache_status,
                "available_start": result.available_start.isoformat(),
                "available_end": result.available_end.isoformat(),
                "downloaded_rows": result.downloaded_rows,
                "warning": result.warning,
            }
            for result in market_data.values()
            if not compact or result.symbol in open_or_ref
        ]
        source_rows.extend(
            {
                "symbol": symbol,
                "source": "yahoo-yfinance-adjusted-v1",
                "cache_status": "error",
                "available_start": None,
                "available_end": None,
                "downloaded_rows": 0,
                "error": error,
            }
            for symbol, error in errors.items()
            if not compact or symbol in open_or_ref
        )
        warnings = [
            f"{result.symbol} latest cached session is {result.available_end.isoformat()}"
            for result in market_data.values()
            if result.available_end < datetime.now(UTC).date()
            and (not compact or result.symbol in open_or_ref)
        ]
        warnings.extend(
            f"{result.symbol}: {result.warning}"
            for result in market_data.values()
            if result.warning and (not compact or result.symbol in open_or_ref)
        )
        warnings.extend(
            f"{symbol}: {error}"
            for symbol, error in errors.items()
            if not compact or symbol in open_or_ref
        )
        valued_rows = [row for row in positions if row["market_value"] is not None]
        unavailable_open_rows = [
            row
            for row in positions
            if row["market_value"] is None and float(row["quantity"]) > 1e-9
        ]
        valued_cost = sum(float(row["cost_basis"]) for row in valued_rows)
        tracked_cost = sum(float(row["cost_basis"]) for row in positions)
        current_value = sum(float(row["market_value"]) for row in valued_rows)
        all_time_realized = _realized_summary(
            ledger.realized_sales,
            None,
            None,
            "All time",
            include_events=include_realized_events,
        )
        selected_realized = _realized_summary(
            ledger.realized_sales,
            realized_period_start,
            realized_period_end,
            realized_period_label,
            include_events=include_realized_events,
        )
        ipo_analytics = _build_ipo_analytics(lots, sales, ledger)
        ipo_realized_pnl = ipo_analytics["summary"]["realized_pnl"]
        secondary_realized_pnl = all_time_realized["realized_pnl"] - ipo_realized_pnl

        summary = {
            "current_value": current_value,
            "total_cost_basis": valued_cost,
            "tracked_cost_basis": tracked_cost,
            "unavailable_cost_basis": tracked_cost - valued_cost,
            "unrealized_pnl": current_value - valued_cost,
            "unrealized_pnl_ratio": (current_value - valued_cost) / valued_cost
            if valued_cost
            else None,
            "realized_pnl": all_time_realized["realized_pnl"],
            "secondary_realized_pnl": secondary_realized_pnl,
            "ipo_realized_pnl": ipo_realized_pnl,
            "symbols": sum(1 for row in positions if float(row["quantity"]) > 1e-9),
            "valued_symbols": sum(1 for row in valued_rows if float(row["quantity"]) > 1e-9),
            "unavailable_symbols": len(unavailable_open_rows),
            "lots": len(lots),
            "sales": len(sales),
            "partial_valuation": bool(unavailable_open_rows),
            **concentration,
        }
        portfolio_dump = (
            portfolio.model_dump(mode="json", exclude={"lots", "sales"})
            if compact
            else portfolio.model_dump(mode="json")
        )
        return {
            "schema_version": "portfolio-analytics-snapshot@1.1.0",
            "generated_at": datetime.now(UTC).isoformat(),
            "portfolio": portfolio_dump,
            "summary": summary,
            "portfolio_metrics": portfolio_metrics,
            "benchmark": {
                "symbol": portfolio.benchmark_symbol,
                "available": benchmark_result is not None,
                "error": errors.get(portfolio.benchmark_symbol),
                "metrics": benchmark_metrics,
            },
            "holdings": holding_analytics,
            "ipos": ipo_analytics,
            "realized": {
                "all_time": all_time_realized,
                "selected": selected_realized,
            },
            "correlation": {
                "scope": correlation_scope,
                "labels": correlation_labels,
                "symbols": correlation_columns,
                "matrix": correlation_matrix,
            },
            "benchmark_comparison": benchmark_comparison,
            "timeseries": chart,
            "heuristics": investigation_flags(
                portfolio_metrics,
                [item for item in holding_analytics if item["metrics"]],
                concentration,
            ),
            "market_data": sorted(source_rows, key=lambda item: str(item["symbol"])),
            "parameters": {
                "periods_per_year": self.periods_per_year,
                "risk_free_rate": self.risk_free_rate,
                "confidence_level": self.confidence_level,
                "price_adjustment": "auto-adjusted OHLC",
            },
            "warnings": warnings,
        }
