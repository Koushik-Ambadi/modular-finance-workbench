"""Application service that composes persistence, cache, and analytics."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

import pandas as pd

from .analytics import AnalyticsEngine
from .analytics.accounting import OpenLotDetail, build_fifo_ledger
from .analytics.names import resolve_asset_name
from .config import Settings
from .domain import (
    Alert,
    AlertCreate,
    AlertUpdate,
    Feedback,
    FeedbackCreate,
    FeedbackUpdate,
    Lot,
    LotUpdate,
    Portfolio,
    PortfolioDetail,
    Sale,
    SaleCreate,
    SaleUpdate,
)
from .market_data import CachedMarketDataService, MarketDataError, MarketDataProvider
from .storage import (
    AlertRepository,
    ChargesRepository,
    Database,
    DividendRepository,
    FeedbackRepository,
    LotRepository,
    MarketBarRepository,
    PortfolioRepository,
    SaleRepository,
)

RealizedPeriod = Literal["all", "quarter", "fiscal_year", "custom"]


class NotFoundError(LookupError):
    pass


class PortfolioAnalyticsService:
    def __init__(self, settings: Settings, provider: MarketDataProvider) -> None:
        self.settings = settings
        self.database = Database(settings.database_path)
        self.portfolios = PortfolioRepository(self.database)
        self.lots = LotRepository(self.database)
        self.sales = SaleRepository(self.database)
        self.bars = MarketBarRepository(self.database)
        self.feedback = FeedbackRepository(self.database)
        self.alerts = AlertRepository(self.database)
        self.dividends = DividendRepository(self.database)
        self.charges = ChargesRepository(self.database)
        self.market_data = CachedMarketDataService(
            self.bars,
            provider,
            stale_tolerance_days=settings.cache_stale_days,
        )

    def initialize(self) -> None:
        self.database.initialize()

    def detail(self, portfolio_id: str) -> PortfolioDetail:
        portfolio = self.portfolios.get(portfolio_id)
        if portfolio is None:
            raise NotFoundError(f"Portfolio {portfolio_id} was not found")
        return PortfolioDetail(
            **portfolio.model_dump(),
            lots=self.lots.list_for_portfolio(portfolio_id),
            sales=self.sales.list_for_portfolio(portfolio_id),
        )

    def _validate_ledger(
        self,
        portfolio_id: str,
        *,
        lots: list[Lot] | None = None,
        sales: list[Sale | SaleCreate] | None = None,
    ) -> None:
        build_fifo_ledger(
            lots if lots is not None else self.lots.list_for_portfolio(portfolio_id),
            sales if sales is not None else self.sales.list_for_portfolio(portfolio_id),
        )

    def update_lot(self, lot_id: str, payload: LotUpdate) -> Lot | None:
        current = self.lots.get(lot_id)
        if current is None:
            return None
        candidate = current.model_copy(update=payload.model_dump())
        lots = [
            candidate if item.id == lot_id else item
            for item in self.lots.list_for_portfolio(current.portfolio_id)
        ]
        self._validate_ledger(current.portfolio_id, lots=lots)
        return self.lots.update(lot_id, payload)

    def delete_lot(self, lot_id: str) -> bool:
        current = self.lots.get(lot_id)
        if current is None:
            return False
        lots = [
            item for item in self.lots.list_for_portfolio(current.portfolio_id) if item.id != lot_id
        ]
        self._validate_ledger(current.portfolio_id, lots=lots)
        return self.lots.delete(lot_id)

    def delete_symbol(self, portfolio_id: str, symbol: str) -> int:
        normalized = symbol.strip().upper()
        lots = [
            item for item in self.lots.list_for_portfolio(portfolio_id) if item.symbol != normalized
        ]
        self._validate_ledger(portfolio_id, lots=lots)
        return self.lots.delete_symbol(portfolio_id, normalized)

    def create_sale(self, portfolio_id: str, payload: SaleCreate) -> Sale:
        sales: list[Sale | SaleCreate] = [
            *self.sales.list_for_portfolio(portfolio_id),
            payload,
        ]
        self._validate_ledger(portfolio_id, sales=sales)
        return self.sales.create(portfolio_id, payload)

    def update_sale(self, sale_id: str, payload: SaleUpdate) -> Sale | None:
        current = self.sales.get(sale_id)
        if current is None:
            return None
        candidate = current.model_copy(update=payload.model_dump())
        sales: list[Sale | SaleCreate] = [
            candidate if item.id == sale_id else item
            for item in self.sales.list_for_portfolio(current.portfolio_id)
        ]
        self._validate_ledger(current.portfolio_id, sales=sales)
        return self.sales.update(sale_id, payload)

    def delete_sale(self, sale_id: str) -> bool:
        return self.sales.delete(sale_id)

    @staticmethod
    def _realized_period_bounds(
        period: RealizedPeriod,
        today: date,
        custom_start: date | None,
        custom_end: date | None,
    ) -> tuple[date | None, date | None, str]:
        if period == "all":
            return None, None, "All time"
        if period == "quarter":
            start_month = ((today.month - 1) // 3) * 3 + 1
            return date(today.year, start_month, 1), today, "Current quarter"
        if period == "fiscal_year":
            start_year = today.year if today.month >= 4 else today.year - 1
            return date(start_year, 4, 1), today, f"FY {start_year}/{str(start_year + 1)[-2:]}"
        if custom_start is None or custom_end is None:
            raise ValueError("custom realized period requires both start and end dates")
        if custom_end < custom_start:
            raise ValueError("realized period end must be on or after start")
        return custom_start, custom_end, "Custom range"

    def analyze(
        self,
        portfolio_id: str,
        *,
        lookback_years: int | None = None,
        risk_free_rate: float | None = None,
        confidence_level: float | None = None,
        force_refresh: bool = False,
        realized_period: RealizedPeriod = "all",
        realized_start: date | None = None,
        realized_end: date | None = None,
        compact: bool = False,
        include_glossary: bool = True,
        include_timeseries: bool = True,
        correlation_scope: Literal["all", "open"] = "all",
        include_realized_events: bool = True,
    ) -> dict[str, object]:
        detail = self.detail(portfolio_id)
        if not detail.lots:
            raise ValueError("Portfolio has no entry lots")
        years = lookback_years or self.settings.default_lookback_years
        today = date.today()
        lookback_start = today - timedelta(days=round(years * 365.25))
        earliest_entry = min(lot.entry_date for lot in detail.lots)
        start = min(lookback_start, earliest_entry)
        holding_symbols = {lot.symbol for lot in detail.lots}
        gold_symbol = "GOLDBEES.NS"
        symbols = sorted(holding_symbols | {detail.benchmark_symbol, gold_symbol})

        # Determine remaining quantity and exit dates to avoid requesting future bars for closed holdings
        symbol_remaining: dict[str, Decimal] = {}
        for lot in detail.lots:
            symbol_remaining[lot.symbol] = symbol_remaining.get(lot.symbol, Decimal("0")) + lot.quantity
        for sale in detail.sales:
            symbol_remaining[sale.symbol] = symbol_remaining.get(sale.symbol, Decimal("0")) - sale.quantity

        last_sale_dates: dict[str, date] = {}
        for sale in detail.sales:
            sold_date = sale.sold_at.date() if hasattr(sale.sold_at, "date") else sale.sold_at
            if sale.symbol not in last_sale_dates or sold_date > last_sale_dates[sale.symbol]:
                last_sale_dates[sale.symbol] = sold_date

        has_open_or_cached_holding = any(
            (symbol_remaining.get(sym, Decimal("0")) > Decimal("1e-9"))
            or (self.bars.coverage(sym) is not None)
            for sym in holding_symbols
        )

        symbols_to_load: list[tuple[str, date]] = []
        for symbol in symbols:
            is_open = symbol_remaining.get(symbol, Decimal("0")) > Decimal("1e-9")
            is_reference = symbol in {detail.benchmark_symbol, gold_symbol}
            if (
                not is_open
                and not is_reference
                and not force_refresh
                and has_open_or_cached_holding
                and self.bars.coverage(symbol) is None
            ):
                # Skip live Yahoo downloads for fully closed positions with no cached bars
                # whenever at least one open or cached holding is available to value the portfolio.
                continue
            req_end = (
                today
                if (is_open or is_reference)
                else max(start, last_sale_dates.get(symbol, today))
            )
            symbols_to_load.append((symbol, req_end))

        loaded_results = {}
        data_errors: dict[str, str] = {}
        if symbols_to_load:
            with ThreadPoolExecutor(max_workers=min(4, len(symbols_to_load))) as executor:
                pending = {
                    executor.submit(
                        self.market_data.ensure, symbol, start, req_end, force=force_refresh
                    ): symbol
                    for symbol, req_end in symbols_to_load
                }
                for future in as_completed(pending):
                    symbol = pending[future]
                    try:
                        loaded_results[symbol] = future.result()
                    except MarketDataError as exc:
                        data_errors[symbol] = str(exc)
        results = {symbol: loaded_results[symbol] for symbol in symbols if symbol in loaded_results}
        if not holding_symbols.intersection(results):
            joined = "; ".join(f"{symbol}: {error}" for symbol, error in data_errors.items())
            raise MarketDataError(f"No holding market data could be loaded. {joined}")
        period_start, period_end, period_label = self._realized_period_bounds(
            realized_period, today, realized_start, realized_end
        )
        engine = AnalyticsEngine(
            periods_per_year=self.settings.periods_per_year,
            risk_free_rate=risk_free_rate
            if risk_free_rate is not None
            else self.settings.default_risk_free_rate,
            confidence_level=(
                confidence_level
                if confidence_level is not None
                else self.settings.default_confidence_level
            ),
        )
        analysis = engine.analyze(
            detail,
            detail.lots,
            detail.sales,
            results,
            data_errors=data_errors,
            realized_period_start=period_start,
            realized_period_end=period_end,
            realized_period_label=period_label,
            compact=compact,
            include_glossary=include_glossary,
            include_timeseries=include_timeseries,
            correlation_scope=correlation_scope,
            include_realized_events=include_realized_events,
        )
        charges = self.charges.list_for_portfolio(portfolio_id)
        dividends = self.dividends.list_for_portfolio(portfolio_id)
        total_charges = sum(float(c.amount) for c in charges)
        total_dividends = sum(float(d.net_amount) for d in dividends)
        gross_realized = float(analysis["summary"]["realized_pnl"])
        analysis["charges"] = {
            "total": total_charges,
            "count": len(charges),
            "items": [] if compact else [c.model_dump(mode="json") for c in charges],
        }
        analysis["dividends"] = {
            "total": total_dividends,
            "count": len(dividends),
            "items": [] if compact else [d.model_dump(mode="json") for d in dividends],
        }
        analysis["summary"]["total_charges"] = total_charges
        analysis["summary"]["total_dividends"] = total_dividends
        analysis["summary"]["net_realized_pnl"] = gross_realized - total_charges
        return analysis

    def inter_portfolio_analysis(
        self,
        *,
        lookback_years: int | None = None,
        risk_free_rate: float | None = None,
        confidence_level: float | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        portfolios = self.portfolios.list()
        if not portfolios:
            return {
                "portfolios": [],
                "groups": [],
                "summary": {
                    "total_market_value": 0.0,
                    "total_cost_basis": 0.0,
                    "total_unrealized_pnl": 0.0,
                    "total_unrealized_pnl_ratio": None,
                    "total_realized_pnl": 0.0,
                    "total_charges": 0.0,
                    "total_dividends": 0.0,
                    "net_realized_pnl": 0.0,
                    "portfolio_count": 0,
                    "active_portfolio_count": 0,
                },
                "overlaps": [],
                "insights": ["No portfolios created yet."],
                "errors": {},
            }

        analyzed: list[dict[str, Any]] = []
        errors: dict[str, str] = {}

        for p in portfolios:
            try:
                data = self.analyze(
                    p.id,
                    lookback_years=lookback_years,
                    risk_free_rate=risk_free_rate,
                    confidence_level=confidence_level,
                    force_refresh=force_refresh,
                )
                analyzed.append(data)
            except Exception as exc:
                errors[p.id] = str(exc)

        successful = [item for item in analyzed if item.get("summary")]
        total_market_value = sum(float(item["summary"]["current_value"]) for item in successful)
        total_cost_basis = sum(float(item["summary"]["total_cost_basis"]) for item in successful)
        total_unrealized_pnl = total_market_value - total_cost_basis
        total_unrealized_pnl_ratio = (
            total_unrealized_pnl / total_cost_basis if total_cost_basis else None
        )
        total_realized_pnl = sum(float(item["summary"]["realized_pnl"]) for item in successful)
        total_charges = sum(float(item["summary"].get("total_charges") or 0.0) for item in successful)
        total_dividends = sum(
            float(item["summary"].get("total_dividends") or 0.0) for item in successful
        )
        net_realized_pnl = total_realized_pnl - total_charges

        portfolio_scorecards: list[dict[str, Any]] = []
        symbol_occurrences: dict[str, list[dict[str, Any]]] = {}

        for item in successful:
            p_obj = item["portfolio"]
            p_summary = item["summary"]
            p_metrics = item["portfolio_metrics"]
            m_dict = {m["id"]: m["value"] for m in p_metrics if "id" in m and "value" in m}

            val = float(p_summary["current_value"])
            share = val / total_market_value if total_market_value else 0.0

            holdings = item.get("holdings", [])
            open_holdings = [h for h in holdings if float(h.get("quantity") or 0.0) > 1e-9]
            top_holding = max(open_holdings, key=lambda h: float(h.get("weight") or 0.0), default=None)

            scorecard = {
                "id": p_obj["id"],
                "name": p_obj["name"],
                "group_name": p_obj.get("group_name", "Main") or "Main",
                "currency": p_obj["currency"],
                "market_value": val,
                "cost_basis": float(p_summary["total_cost_basis"]),
                "unrealized_pnl": float(p_summary["unrealized_pnl"]),
                "unrealized_pnl_ratio": p_summary["unrealized_pnl_ratio"],
                "realized_pnl": float(p_summary["realized_pnl"]),
                "total_charges": float(p_summary.get("total_charges") or 0.0),
                "total_dividends": float(p_summary.get("total_dividends") or 0.0),
                "net_realized_pnl": float(
                    p_summary.get("net_realized_pnl")
                    if p_summary.get("net_realized_pnl") is not None
                    else float(p_summary["realized_pnl"]) - float(p_summary.get("total_charges") or 0.0)
                ),
                "share_of_wealth": share,
                "annualized_return": m_dict.get("annualized-return"),
                "annualized_volatility": m_dict.get("annualized-volatility"),
                "maximum_drawdown": m_dict.get("maximum-drawdown"),
                "sharpe_ratio": m_dict.get("sharpe-ratio"),
                "sortino_ratio": m_dict.get("sortino-ratio"),
                "beta": m_dict.get("beta"),
                "holdings_count": len(open_holdings),
                "top_holding_name": top_holding.get("asset_name") or top_holding.get("symbol") if top_holding else "None",
                "top_holding_weight": top_holding.get("weight") if top_holding else 0.0,
            }
            portfolio_scorecards.append(scorecard)

            for h in holdings:
                sym = h["symbol"]
                qty = float(h.get("quantity") or 0.0)
                if qty > 1e-9:
                    symbol_occurrences.setdefault(sym, []).append({
                        "portfolio_id": p_obj["id"],
                        "portfolio_name": p_obj["name"],
                        "group_name": p_obj.get("group_name", "Main") or "Main",
                        "quantity": qty,
                        "market_value": float(h.get("market_value") or 0.0),
                        "weight": float(h.get("weight") or 0.0),
                        "asset_name": h.get("asset_name") or resolve_asset_name(sym),
                    })

        # Group allocation breakdown
        groups_map: dict[str, dict[str, Any]] = {}
        for card in portfolio_scorecards:
            grp = card["group_name"]
            if grp not in groups_map:
                groups_map[grp] = {
                    "group_name": grp,
                    "market_value": 0.0,
                    "portfolios": [],
                    "share_of_wealth": 0.0,
                }
            groups_map[grp]["market_value"] += card["market_value"]
            groups_map[grp]["portfolios"].append(card["name"])

        for g in groups_map.values():
            g["share_of_wealth"] = (
                g["market_value"] / total_market_value if total_market_value else 0.0
            )

        # Cross-portfolio overlapping holdings
        overlaps: list[dict[str, Any]] = []
        for sym, occurrences in symbol_occurrences.items():
            if len(occurrences) > 1:
                tot_qty = sum(item["quantity"] for item in occurrences)
                tot_val = sum(item["market_value"] for item in occurrences)
                overlaps.append({
                    "symbol": sym,
                    "asset_name": occurrences[0]["asset_name"],
                    "total_quantity": tot_qty,
                    "total_market_value": tot_val,
                    "aggregate_share": tot_val / total_market_value if total_market_value else 0.0,
                    "occurrences": occurrences,
                })
        overlaps.sort(key=lambda o: o["total_market_value"], reverse=True)

        # Generate factual cross-portfolio summaries
        insights: list[dict[str, Any]] = []

        if portfolio_scorecards:
            # 1. Highest annualized return
            valid_returns = [c for c in portfolio_scorecards if c["annualized_return"] is not None]
            if valid_returns:
                best_ret = max(valid_returns, key=lambda c: c["annualized_return"])
                insights.append({
                    "tag": "Max Annualized Return",
                    "badge": "neutral",
                    "icon": "📊",
                    "title": f"'{best_ret['name']}' has highest annualized return ({best_ret['annualized_return']:+.1%})",
                    "text": (
                        f"Annualized return: {best_ret['annualized_return']:+.1%} | "
                        f"Sortino ratio: {best_ret['sortino_ratio'] or 0:.2f} | "
                        f"Share of aggregate capital: {best_ret['share_of_wealth']:.1%}."
                    ),
                })

            # 2. Lowest market beta
            valid_betas = [c for c in portfolio_scorecards if c["beta"] is not None]
            if valid_betas:
                defensive = min(valid_betas, key=lambda c: c["beta"])
                insights.append({
                    "tag": "Min Market Beta",
                    "badge": "neutral",
                    "icon": "📉",
                    "title": f"'{defensive['name']}' has lowest benchmark sensitivity (Beta {defensive['beta']:.2f})",
                    "text": (
                        f"Market beta: {defensive['beta']:.2f} | "
                        f"Maximum historical drawdown: {defensive['maximum_drawdown'] or 0:.1%}."
                    ),
                })

            # 3. Capital allocation & dominant portfolio
            dominant = max(portfolio_scorecards, key=lambda c: c["share_of_wealth"])
            if dominant["share_of_wealth"] > 0.6 and len(portfolio_scorecards) > 1:
                insights.append({
                    "tag": "Capital Distribution",
                    "badge": "neutral",
                    "icon": "⚖️",
                    "title": f"Concentration in '{dominant['name']}' exceeds 60%",
                    "text": (
                        f"{dominant['share_of_wealth']:.1%} of aggregate capital is allocated to '{dominant['name']}'."
                    ),
                })
            elif len(portfolio_scorecards) > 1:
                insights.append({
                    "tag": "Capital Distribution",
                    "badge": "neutral",
                    "icon": "⚖️",
                    "title": "Capital distributed across multiple portfolios",
                    "text": (
                        f"Aggregate capital is divided across {len(portfolio_scorecards)} portfolios across "
                        f"{len(groups_map)} group(s). No single portfolio exceeds 60% of total assets."
                    ),
                })

            # 4. Overlap insight
            if overlaps:
                top_overlap = overlaps[0]
                names = ", ".join(o["asset_name"] for o in overlaps[:3])
                insights.append({
                    "tag": "Overlapping Holdings",
                    "badge": "neutral",
                    "icon": "🔍",
                    "title": f"{len(overlaps)} asset(s) held across multiple portfolios",
                    "text": (
                        f"Positions present in multiple accounts: {names}. "
                        f"Largest overlapping asset '{top_overlap['asset_name']}' represents "
                        f"{top_overlap['aggregate_share']:.1%} of aggregate assets across {len(top_overlap['occurrences'])} portfolios."
                    ),
                })
            else:
                insights.append({
                    "tag": "Disjoint Holdings",
                    "badge": "neutral",
                    "icon": "◽",
                    "title": "Zero overlapping assets across portfolios",
                    "text": "Every portfolio holds disjoint ticker symbols with no cross-portfolio position duplication.",
                })

            # 5. Booked profit summary
            if total_realized_pnl > 0:
                insights.append({
                    "tag": "Cumulative Realized PnL",
                    "badge": "neutral",
                    "icon": "📊",
                    "title": "Cumulative realized PnL across all accounts",
                    "text": f"Aggregate realized gain from completed position exits totals {total_realized_pnl:,.2f}.",
                })

        return {
            "summary": {
                "total_market_value": total_market_value,
                "total_cost_basis": total_cost_basis,
                "total_unrealized_pnl": total_unrealized_pnl,
                "total_unrealized_pnl_ratio": total_unrealized_pnl_ratio,
                "total_realized_pnl": total_realized_pnl,
                "total_charges": total_charges,
                "total_dividends": total_dividends,
                "net_realized_pnl": net_realized_pnl,
                "portfolio_count": len(portfolios),
                "active_portfolio_count": len(successful),
            },
            "portfolios": portfolio_scorecards,
            "groups": list(groups_map.values()),
            "overlaps": overlaps,
            "insights": insights,
            "errors": errors,
        }

    def record_feedback(self, payload: FeedbackCreate) -> Feedback:
        return self.feedback.create(payload)

    def get_feedback(self, feedback_id: str) -> Feedback | None:
        return self.feedback.get(feedback_id)

    def list_feedback(
        self,
        category: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        source: str | None = None,
        tag: str | None = None,
        limit: int = 100,
    ) -> list[Feedback]:
        return self.feedback.list(
            category=category,
            status=status,
            priority=priority,
            source=source,
            tag=tag,
            limit=limit,
        )

    def update_feedback(self, feedback_id: str, payload: FeedbackUpdate) -> Feedback | None:
        return self.feedback.update(feedback_id, payload)

    def delete_feedback(self, feedback_id: str) -> bool:
        return self.feedback.delete(feedback_id)

    def consolidate_feedback(self) -> dict[str, Any]:
        return self.feedback.consolidate()

    def create_alert(self, payload: AlertCreate) -> Alert:
        return self.alerts.create(payload)

    def get_alert(self, alert_id: str) -> Alert | None:
        return self.alerts.get(alert_id)

    def list_alerts(
        self,
        symbol: str | None = None,
        status: str | None = None,
        severity: str | None = None,
        portfolio_id: str | None = None,
        limit: int = 100,
    ) -> list[Alert]:
        return self.alerts.list(
            symbol=symbol,
            status=status,
            severity=severity,
            portfolio_id=portfolio_id,
            limit=limit,
        )

    def update_alert(self, alert_id: str, payload: AlertUpdate) -> Alert | None:
        return self.alerts.update(alert_id, payload)

    def delete_alert(self, alert_id: str) -> bool:
        return self.alerts.delete(alert_id)

    def _inspect_market_snapshot(
        self,
        symbol: str,
        *,
        allow_download: bool = True,
        lookback_days: int = 60,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        norm_sym = symbol.strip().upper()
        today = date.today()
        start = today - timedelta(days=lookback_days)
        nav_prefix_guard = bool(norm_sym.endswith(".BO") and norm_sym.startswith("0P"))

        if not allow_download and not force_refresh and self.bars.coverage(norm_sym) is None:
            return {
                "frame": None,
                "current_price": None,
                "latest_price_date": None,
                "price_as_of_timestamp": None,
                "price_source": None,
                "fetched_at": None,
                "adjusted": True,
                "is_stale": True,
                "market_data_error": "No cached market data for closed symbol",
                "is_nav_instrument": nav_prefix_guard,
                "has_volume_data": False,
                "zero_volume_bar_count_20d": None,
            }

        try:
            result = self.market_data.ensure(norm_sym, start, today, force=force_refresh)
            frame = result.frame
        except Exception as exc:
            return {
                "frame": None,
                "current_price": None,
                "latest_price_date": None,
                "price_as_of_timestamp": None,
                "price_source": None,
                "fetched_at": None,
                "adjusted": True,
                "is_stale": True,
                "market_data_error": str(exc),
                "is_nav_instrument": nav_prefix_guard,
                "has_volume_data": False,
                "zero_volume_bar_count_20d": None,
            }

        if frame.empty:
            return {
                "frame": frame,
                "current_price": None,
                "latest_price_date": None,
                "price_as_of_timestamp": None,
                "price_source": result.source,
                "fetched_at": None,
                "adjusted": True,
                "is_stale": True,
                "market_data_error": f"No market bars available for {norm_sym}",
                "is_nav_instrument": nav_prefix_guard,
                "has_volume_data": False,
                "zero_volume_bar_count_20d": None,
            }

        latest_ts = pd.Timestamp(frame.index[-1])
        latest_date = latest_ts.date()
        latest_date_iso = latest_date.isoformat()
        current_price = float(frame["close"].iloc[-1])
        price_source = (
            str(frame["source"].iloc[-1])
            if "source" in frame.columns and pd.notna(frame["source"].iloc[-1])
            else result.source
        )
        fetched_at = (
            str(frame["fetched_at"].iloc[-1])
            if "fetched_at" in frame.columns and pd.notna(frame["fetched_at"].iloc[-1])
            else None
        )
        is_stale = (today - latest_date).days > self.settings.cache_stale_days

        tail_20 = frame.tail(20)
        volumes = pd.to_numeric(tail_20["volume"], errors="coerce").fillna(0.0)
        zero_volume_bar_count_20d = int((volumes <= 0.0).sum())
        has_volume_data = bool((volumes > 0.0).any())
        zero_range_20d = bool(((tail_20["high"] - tail_20["low"]).abs() <= 1e-9).all())
        is_nav_instrument = bool(
            nav_prefix_guard
            or (norm_sym.endswith(".BO") and not has_volume_data and zero_range_20d)
            or (not has_volume_data and zero_range_20d)
        )

        return {
            "frame": frame,
            "current_price": current_price,
            "latest_price_date": latest_date_iso,
            "price_as_of_timestamp": latest_date_iso,
            "price_source": price_source,
            "fetched_at": fetched_at,
            "adjusted": True,
            "is_stale": is_stale,
            "market_data_error": result.warning,
            "is_nav_instrument": is_nav_instrument,
            "has_volume_data": has_volume_data,
            "zero_volume_bar_count_20d": zero_volume_bar_count_20d,
        }

    def evaluate_alerts(self, symbol: str | None = None) -> list[dict[str, Any]]:
        active_alerts = self.alerts.list(symbol=symbol, status="active")
        results: list[dict[str, Any]] = []
        snapshots: dict[str, dict[str, Any]] = {}

        for alert in active_alerts:
            sym = alert.symbol
            lookback_days = 60
            if alert.trigger_type == "volume_spike" and alert.secondary_value:
                lookback_days = max(60, int(alert.secondary_value) * 2 + 20)
            if sym not in snapshots:
                snapshots[sym] = self._inspect_market_snapshot(
                    sym, allow_download=True, lookback_days=lookback_days
                )
            snap = snapshots[sym]
            frame: pd.DataFrame | None = snap["frame"]
            current_price: float | None = snap["current_price"]

            if current_price is None or frame is None or frame.empty:
                results.append({
                    "alert_id": alert.id,
                    "symbol": sym,
                    "status": "error",
                    "message": snap.get("market_data_error") or "Market price unavailable",
                })
                continue

            triggered = False
            updated_target: float | None = None
            updated_metadata: dict[str, Any] | None = None
            extra_fields: dict[str, Any] = {
                "latest_price_date": snap["latest_price_date"],
                "price_source": snap["price_source"],
                "fetched_at": snap["fetched_at"],
                "is_stale": snap["is_stale"],
                "adjusted": snap["adjusted"],
            }

            if alert.trigger_type == "price_above":
                triggered = current_price >= alert.target_value
            elif alert.trigger_type == "price_below":
                triggered = current_price <= alert.target_value
            elif alert.trigger_type == "atr_band":
                band = alert.secondary_value or 0.0
                triggered = abs(current_price - alert.target_value) <= band
            elif alert.trigger_type == "trailing_stop":
                meta = dict(alert.metadata or {})
                stored_peak = float(meta.get("peak_price") or 0.0)
                created_date = alert.created_at.date()
                post_creation = frame[frame.index.date >= created_date]
                bar_peak = (
                    float(post_creation["close"].max()) if not post_creation.empty else current_price
                )
                peak_price = max(stored_peak, current_price, bar_peak)

                trail_mode = str(meta.get("trail_mode") or "").lower()
                if "trail_points" in meta:
                    computed_stop = peak_price - float(meta["trail_points"])
                elif "trail_pct" in meta:
                    computed_stop = peak_price * (1.0 - float(meta["trail_pct"]) / 100.0)
                elif alert.secondary_value is not None and alert.secondary_value > 0:
                    if trail_mode == "points":
                        computed_stop = peak_price - float(alert.secondary_value)
                    else:
                        computed_stop = peak_price * (1.0 - float(alert.secondary_value) / 100.0)
                else:
                    computed_stop = float(alert.target_value)

                effective_stop = max(float(alert.target_value), computed_stop)
                updated_target = round(effective_stop, 4)
                meta["peak_price"] = round(peak_price, 4)
                meta["effective_stop"] = updated_target
                updated_metadata = meta
                triggered = current_price <= effective_stop
                extra_fields["peak_price"] = meta["peak_price"]
                extra_fields["effective_stop"] = updated_target
            elif alert.trigger_type == "consecutive_breaches":
                streak_len = int(alert.secondary_value) if alert.secondary_value is not None else 2
                streak_len = max(1, streak_len)
                closes = [float(x) for x in frame["close"].tolist()]
                if len(closes) < streak_len:
                    extra_fields["consecutive_breaches_required"] = streak_len
                    extra_fields["available_bars"] = len(closes)
                else:
                    direction = str((alert.metadata or {}).get("direction", "")).lower()
                    if direction not in ("above", "below"):
                        if len(closes) > streak_len and closes[-(streak_len + 1)] > alert.target_value:
                            direction = "below"
                        else:
                            direction = "above"
                    tail = closes[-streak_len:]
                    if direction == "below":
                        triggered = all(c <= alert.target_value for c in tail)
                    else:
                        triggered = all(c >= alert.target_value for c in tail)
                    extra_fields["direction"] = direction
                    extra_fields["consecutive_breaches_required"] = streak_len
            elif alert.trigger_type == "volume_spike":
                lookback = int(alert.secondary_value) if alert.secondary_value is not None else 20
                lookback = max(2, lookback)
                if len(frame) < lookback + 1:
                    results.append({
                        "alert_id": alert.id,
                        "symbol": sym,
                        "status": "error",
                        "message": f"Insufficient bars ({len(frame)}) for {lookback}-bar volume baseline",
                    })
                    continue
                volumes = pd.to_numeric(frame["volume"], errors="coerce").fillna(0.0)
                baseline_mean = float(volumes.iloc[-(lookback + 1) : -1].mean())
                latest_volume = float(volumes.iloc[-1])
                if baseline_mean <= 0.0:
                    results.append({
                        "alert_id": alert.id,
                        "symbol": sym,
                        "status": "error",
                        "message": "Volume data unavailable for volume_spike evaluation",
                    })
                    continue
                volume_ratio = latest_volume / baseline_mean
                triggered = volume_ratio >= alert.target_value
                extra_fields["volume_ratio"] = round(volume_ratio, 4)
                extra_fields["baseline_volume_mean"] = round(baseline_mean, 2)
                extra_fields["latest_volume"] = latest_volume

            effective_target = updated_target if updated_target is not None else alert.target_value
            if triggered:
                updated = self.alerts.trigger(
                    alert.id,
                    current_price,
                    target_value=updated_target,
                    metadata=updated_metadata,
                )
                results.append({
                    "alert_id": alert.id,
                    "symbol": sym,
                    "status": "triggered",
                    "current_price": current_price,
                    "target_value": effective_target,
                    "severity": alert.severity,
                    "action_message": alert.action_message,
                    **extra_fields,
                    "alert": updated.model_dump(mode="json") if updated else None,
                })
            else:
                self.alerts.update_check(
                    alert.id,
                    current_price,
                    target_value=updated_target,
                    metadata=updated_metadata,
                )
                results.append({
                    "alert_id": alert.id,
                    "symbol": sym,
                    "status": "active",
                    "current_price": current_price,
                    "target_value": effective_target,
                    "distance_points": round(current_price - effective_target, 2),
                    **extra_fields,
                })

        return results

    def _assemble_position_context(
        self,
        norm_sym: str,
        portfolio_entries: list[tuple[Portfolio, list[OpenLotDetail], list[Sale], int]],
        snap: dict[str, Any],
        *,
        include_lots: bool = True,
        as_of_date: date | None = None,
    ) -> dict[str, Any]:
        today = as_of_date or date.today()
        portfolios_found: list[dict[str, str]] = []
        open_lot_dicts: list[dict[str, Any]] = []
        matching_sales: list[dict[str, Any]] = []
        total_lot_count = 0

        total_open_qty = 0.0
        total_invested_cost = 0.0
        lt_365d_qty = 0.0
        gte_365d_qty = 0.0
        holding_days_list: list[int] = []
        earliest_entry: date | None = None
        resolved_name = resolve_asset_name(norm_sym)

        for p, sym_open_lots, sym_sales, sym_lot_count in portfolio_entries:
            total_lot_count += sym_lot_count
            if sym_open_lots or sym_sales or sym_lot_count > 0:
                portfolios_found.append({"id": p.id, "name": p.name, "currency": p.currency})
            for open_lot in sym_open_lots:
                h_days = max(0, (today - open_lot.entry_date).days)
                tax_window = "gte_365d" if h_days >= 365 else "lt_365d"
                holding_days_list.append(h_days)
                if earliest_entry is None or open_lot.entry_date < earliest_entry:
                    earliest_entry = open_lot.entry_date
                if tax_window == "gte_365d":
                    gte_365d_qty += open_lot.remaining_quantity
                else:
                    lt_365d_qty += open_lot.remaining_quantity
                total_open_qty += open_lot.remaining_quantity
                total_invested_cost += open_lot.remaining_cost_basis
                lot_asset_name = resolve_asset_name(norm_sym, open_lot.asset_name)
                if open_lot.asset_name:
                    resolved_name = lot_asset_name
                open_lot_dicts.append({
                    "id": open_lot.lot_id,
                    "portfolio_id": p.id,
                    "portfolio_name": p.name,
                    "entry_date": open_lot.entry_date.isoformat(),
                    "quantity": round(open_lot.remaining_quantity, 8),
                    "original_quantity": round(open_lot.original_quantity, 8),
                    "remaining_quantity": round(open_lot.remaining_quantity, 8),
                    "entry_price": round(open_lot.entry_price, 4),
                    "fees": round(open_lot.fees, 4),
                    "unit_cost": round(open_lot.unit_cost, 4),
                    "remaining_cost_basis": round(open_lot.remaining_cost_basis, 2),
                    "holding_days": h_days,
                    "tax_holding_window": tax_window,
                    "note": open_lot.note,
                    "asset_name": lot_asset_name,
                })
            for s in sym_sales:
                matching_sales.append({
                    "id": s.id,
                    "portfolio_id": p.id,
                    "portfolio_name": p.name,
                    "sold_at": s.sold_at.isoformat(),
                    "quantity": float(s.quantity),
                    "sale_price": float(s.sale_price),
                    "fees": float(s.fees),
                    "note": s.note,
                })

        blended_cost_basis = (
            total_invested_cost / total_open_qty if total_open_qty > 1e-9 else 0.0
        )
        current_price: float | None = snap["current_price"]
        if current_price is not None:
            current_value: float | None = total_open_qty * current_price
            unrealized_pnl: float | None = current_value - total_invested_cost
            unrealized_pnl_pct: float | None = (
                (unrealized_pnl / total_invested_cost) * 100.0
                if total_invested_cost > 1e-9
                else 0.0
            )
            breakeven_required_pct: float | None = (
                ((blended_cost_basis / current_price) - 1.0) * 100.0
                if current_price > 0.0 and total_open_qty > 1e-9
                else None
            )
        else:
            current_value = None
            unrealized_pnl = None
            unrealized_pnl_pct = None
            breakeven_required_pct = None

        if lt_365d_qty > 1e-9 and gte_365d_qty > 1e-9:
            position_tax_window: str | None = "mixed"
        elif gte_365d_qty > 1e-9:
            position_tax_window = "gte_365d"
        elif lt_365d_qty > 1e-9:
            position_tax_window = "lt_365d"
        else:
            position_tax_window = None

        holding_days_max = max(holding_days_list) if holding_days_list else None
        holding_days_min = min(holding_days_list) if holding_days_list else None
        theses = [lot["note"] for lot in open_lot_dicts if lot["note"].strip()]

        return {
            "symbol": norm_sym,
            "asset_name": resolved_name,
            "portfolio_id": portfolios_found[0]["id"] if len(portfolios_found) == 1 else None,
            "total_open_quantity": round(total_open_qty, 8),
            "blended_cost_basis": round(blended_cost_basis, 2),
            "total_invested_cost": round(total_invested_cost, 2),
            "current_market_price": round(current_price, 2) if current_price is not None else None,
            "latest_price_date": snap["latest_price_date"],
            "price_as_of_timestamp": snap["price_as_of_timestamp"],
            "price_source": snap["price_source"],
            "fetched_at": snap["fetched_at"],
            "is_stale": snap["is_stale"],
            "adjusted": snap["adjusted"],
            "market_data_error": snap["market_data_error"],
            "is_nav_instrument": snap["is_nav_instrument"],
            "has_volume_data": snap["has_volume_data"],
            "zero_volume_bar_count_20d": snap["zero_volume_bar_count_20d"],
            "current_market_value": round(current_value, 2) if current_value is not None else None,
            "unrealized_pnl": round(unrealized_pnl, 2) if unrealized_pnl is not None else None,
            "unrealized_pnl_percent": (
                round(unrealized_pnl_pct, 2) if unrealized_pnl_pct is not None else None
            ),
            "breakeven_required_pct": (
                round(breakeven_required_pct, 2) if breakeven_required_pct is not None else None
            ),
            "holding_days": holding_days_max,
            "holding_days_min": holding_days_min,
            "holding_days_max": holding_days_max,
            "earliest_entry_date": earliest_entry.isoformat() if earliest_entry else None,
            "tax_holding_window": position_tax_window,
            "tax_holding_summary": {
                "lt_365d_quantity": round(lt_365d_qty, 8),
                "gte_365d_quantity": round(gte_365d_qty, 8),
            },
            "lot_summaries": {
                "open_lot_count": len(open_lot_dicts),
                "total_lot_count": total_lot_count,
                "sale_count": len(matching_sales),
                "earliest_entry_date": earliest_entry.isoformat() if earliest_entry else None,
                "holding_days_min": holding_days_min,
                "holding_days_max": holding_days_max,
                "lt_365d_quantity": round(lt_365d_qty, 8),
                "gte_365d_quantity": round(gte_365d_qty, 8),
            },
            "portfolios": portfolios_found,
            "lots": open_lot_dicts if include_lots else [],
            "sales": matching_sales if include_lots else [],
            "stated_theses": theses,
        }

    def get_position_context(
        self,
        symbol: str,
        portfolio_id: str | None = None,
        *,
        include_lots: bool = True,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        norm_sym = symbol.strip().upper()
        if portfolio_id:
            portfolio = self.portfolios.get(portfolio_id)
            if portfolio is None:
                raise NotFoundError(f"Portfolio {portfolio_id} was not found")
            portfolios = [portfolio]
        else:
            portfolios = self.portfolios.list()

        today = date.today()
        portfolio_entries: list[tuple[Portfolio, list[OpenLotDetail], list[Sale], int]] = []
        has_open = False
        for p in portfolios:
            p_lots = [lot for lot in self.lots.list_for_portfolio(p.id) if lot.symbol == norm_sym]
            p_sales = [s for s in self.sales.list_for_portfolio(p.id) if s.symbol == norm_sym]
            if not p_lots and not p_sales:
                continue
            ledger = build_fifo_ledger(p_lots, p_sales, as_of=today)
            sym_open_lots = ledger.open_lots.get(norm_sym, [])
            if sym_open_lots:
                has_open = True
            portfolio_entries.append((p, sym_open_lots, p_sales, len(p_lots)))

        snap = self._inspect_market_snapshot(
            norm_sym,
            allow_download=has_open or not portfolio_entries or force_refresh,
            force_refresh=force_refresh,
        )
        return self._assemble_position_context(
            norm_sym,
            portfolio_entries,
            snap,
            include_lots=include_lots,
            as_of_date=today,
        )

    def get_open_positions(
        self,
        portfolio_id: str | None = None,
        *,
        include_lots: bool = True,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        if portfolio_id:
            portfolio = self.portfolios.get(portfolio_id)
            if portfolio is None:
                raise NotFoundError(f"Portfolio {portfolio_id} was not found")
            portfolios = [portfolio]
        else:
            portfolios = self.portfolios.list()

        today = date.today()
        by_symbol: dict[str, list[tuple[Portfolio, list[OpenLotDetail], list[Sale], int]]] = {}
        active_portfolios: list[dict[str, str]] = []

        for p in portfolios:
            p_lots = self.lots.list_for_portfolio(p.id)
            p_sales = self.sales.list_for_portfolio(p.id)
            if not p_lots:
                continue
            ledger = build_fifo_ledger(p_lots, p_sales, as_of=today)
            p_has_open = False
            for sym, pos in ledger.positions.items():
                if pos.quantity <= 1e-9:
                    continue
                p_has_open = True
                sym_open_lots = ledger.open_lots.get(sym, [])
                sym_sales = [s for s in p_sales if s.symbol == sym]
                sym_lot_count = sum(1 for lot in p_lots if lot.symbol == sym)
                by_symbol.setdefault(sym, []).append((p, sym_open_lots, sym_sales, sym_lot_count))
            if p_has_open:
                active_portfolios.append({"id": p.id, "name": p.name, "currency": p.currency})

        open_symbols = sorted(by_symbol.keys())
        snapshots: dict[str, dict[str, Any]] = {}
        if open_symbols:
            with ThreadPoolExecutor(max_workers=min(4, len(open_symbols))) as executor:
                pending = {
                    executor.submit(
                        self._inspect_market_snapshot,
                        sym,
                        allow_download=True,
                        force_refresh=force_refresh,
                    ): sym
                    for sym in open_symbols
                }
                for future in as_completed(pending):
                    sym = pending[future]
                    snapshots[sym] = future.result()

        positions = [
            self._assemble_position_context(
                sym,
                by_symbol[sym],
                snapshots[sym],
                include_lots=include_lots,
                as_of_date=today,
            )
            for sym in open_symbols
        ]
        positions.sort(
            key=lambda item: (
                float(item["current_market_value"])
                if item["current_market_value"] is not None
                else float(item["total_invested_cost"])
            ),
            reverse=True,
        )

        total_invested = sum(float(p["total_invested_cost"]) for p in positions)
        valued_positions = [p for p in positions if p["current_market_value"] is not None]
        total_market_value = sum(float(p["current_market_value"]) for p in valued_positions)
        valued_cost = sum(float(p["total_invested_cost"]) for p in valued_positions)
        total_unrealized_pnl = total_market_value - valued_cost
        total_unrealized_pct = (
            (total_unrealized_pnl / valued_cost) * 100.0 if valued_cost > 1e-9 else None
        )

        return {
            "generated_at": datetime.now(UTC).isoformat(),
            "portfolio_id": portfolio_id,
            "portfolios": active_portfolios,
            "open_position_count": len(positions),
            "total_invested_cost": round(total_invested, 2),
            "total_market_value": round(total_market_value, 2),
            "total_unrealized_pnl": round(total_unrealized_pnl, 2),
            "total_unrealized_pnl_percent": (
                round(total_unrealized_pct, 2) if total_unrealized_pct is not None else None
            ),
            "positions": positions,
        }
