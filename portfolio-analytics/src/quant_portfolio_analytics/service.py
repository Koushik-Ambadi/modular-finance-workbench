"""Application service that composes persistence, cache, and analytics."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal

from .analytics import AnalyticsEngine
from .analytics.accounting import build_fifo_ledger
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

        loaded_results = {}
        data_errors: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=min(4, len(symbols))) as executor:
            pending = {}
            for symbol in symbols:
                is_open = symbol_remaining.get(symbol, Decimal("0")) > Decimal("1e-9")
                req_end = (
                    today
                    if (is_open or symbol in {detail.benchmark_symbol, gold_symbol})
                    else last_sale_dates.get(symbol, today)
                )
                pending[
                    executor.submit(
                        self.market_data.ensure, symbol, start, req_end, force=force_refresh
                    )
                ] = symbol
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
        )
        charges = self.charges.list_for_portfolio(portfolio_id)
        dividends = self.dividends.list_for_portfolio(portfolio_id)
        total_charges = sum(float(c.amount) for c in charges)
        total_dividends = sum(float(d.net_amount) for d in dividends)
        gross_realized = float(analysis["summary"]["realized_pnl"])
        analysis["charges"] = {
            "total": total_charges,
            "items": [c.model_dump(mode="json") for c in charges],
        }
        analysis["dividends"] = {
            "total": total_dividends,
            "count": len(dividends),
            "items": [d.model_dump(mode="json") for d in dividends],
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
                "summary": {},
                "overlaps": [],
                "insights": ["No portfolios created yet."],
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

        # Generate intelligent plain-English insights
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
                "portfolio_count": len(portfolios),
                "active_portfolio_count": len(successful),
            },
            "portfolios": portfolio_scorecards,
            "groups": list(groups_map.values()),
            "overlaps": overlaps,
            "insights": insights,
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

    def evaluate_alerts(self, symbol: str | None = None) -> list[dict[str, Any]]:
        active_alerts = self.alerts.list(symbol=symbol, status="active")
        results: list[dict[str, Any]] = []
        today = date.today()

        for alert in active_alerts:
            sym = alert.symbol
            current_price = None
            try:
                frame = self.market_data.get_history(
                    sym, start=today - timedelta(days=30), end=today
                )
                if not frame.empty:
                    current_price = float(frame["close"].iloc[-1])
            except Exception:
                pass

            if current_price is None:
                results.append({
                    "alert_id": alert.id,
                    "symbol": sym,
                    "status": "error",
                    "message": "Market price unavailable",
                })
                continue

            triggered = False
            if alert.trigger_type == "price_above" and current_price >= alert.target_value:
                triggered = True
            elif alert.trigger_type == "price_below" and current_price <= alert.target_value:
                triggered = True
            elif alert.trigger_type == "trailing_stop" and current_price <= alert.target_value:
                triggered = True
            elif alert.trigger_type == "atr_band":
                band = alert.secondary_value or 0.0
                if abs(current_price - alert.target_value) <= band:
                    triggered = True

            if triggered:
                updated = self.alerts.trigger(alert.id, current_price)
                results.append({
                    "alert_id": alert.id,
                    "symbol": sym,
                    "status": "triggered",
                    "current_price": current_price,
                    "target_value": alert.target_value,
                    "severity": alert.severity,
                    "action_message": alert.action_message,
                    "alert": updated.model_dump(mode="json") if updated else None,
                })
            else:
                self.alerts.update_check(alert.id, current_price)
                results.append({
                    "alert_id": alert.id,
                    "symbol": sym,
                    "status": "active",
                    "current_price": current_price,
                    "target_value": alert.target_value,
                    "distance_points": round(current_price - alert.target_value, 2),
                })

        return results

    def get_position_context(
        self, symbol: str, portfolio_id: str | None = None
    ) -> dict[str, Any]:
        norm_sym = symbol.strip().upper()
        if portfolio_id:
            portfolios = [self.portfolios.get(portfolio_id)]
            portfolios = [p for p in portfolios if p is not None]
        else:
            portfolios = self.portfolios.list()

        matching_lots: list[dict[str, Any]] = []
        matching_sales: list[dict[str, Any]] = []
        portfolios_found: list[dict[str, str]] = []

        total_bought_qty = Decimal("0")
        total_bought_cost = Decimal("0")
        total_sold_qty = Decimal("0")

        for p in portfolios:
            p_lots = [lot for lot in self.lots.list_for_portfolio(p.id) if lot.symbol == norm_sym]
            p_sales = [s for s in self.sales.list_for_portfolio(p.id) if s.symbol == norm_sym]
            if p_lots or p_sales:
                portfolios_found.append({"id": p.id, "name": p.name, "currency": p.currency})
                for lot in p_lots:
                    total_bought_qty += lot.quantity
                    total_bought_cost += (lot.quantity * lot.entry_price) + lot.fees
                    matching_lots.append({
                        "id": lot.id,
                        "portfolio_id": p.id,
                        "portfolio_name": p.name,
                        "entry_date": lot.entry_date.isoformat(),
                        "quantity": float(lot.quantity),
                        "entry_price": float(lot.entry_price),
                        "fees": float(lot.fees),
                        "note": lot.note,
                        "asset_name": lot.asset_name or resolve_asset_name(lot.symbol),
                    })
                for s in p_sales:
                    total_sold_qty += s.quantity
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

        remaining_qty = max(Decimal("0"), total_bought_qty - total_sold_qty)
        blended_cost_basis = (
            float(total_bought_cost / total_bought_qty) if total_bought_qty > 0 else 0.0
        )
        total_cost = float(remaining_qty * Decimal(str(blended_cost_basis)))

        current_price = blended_cost_basis
        latest_date = None
        try:
            today = date.today()
            bars_frame = self.market_data.get_history(
                norm_sym, start=today - timedelta(days=30), end=today
            )
            if not bars_frame.empty:
                current_price = float(bars_frame["close"].iloc[-1])
                latest_date = bars_frame.index[-1].date().isoformat()
        except Exception:
            pass

        current_value = float(remaining_qty) * current_price
        unrealized_pnl = current_value - total_cost
        unrealized_pnl_pct = (
            ((current_value - total_cost) / total_cost) * 100.0 if total_cost > 0 else 0.0
        )

        theses = [lot["note"] for lot in matching_lots if lot["note"].strip()]

        return {
            "symbol": norm_sym,
            "asset_name": resolve_asset_name(norm_sym),
            "total_open_quantity": float(remaining_qty),
            "blended_cost_basis": round(blended_cost_basis, 2),
            "total_invested_cost": round(total_cost, 2),
            "current_market_price": round(current_price, 2),
            "latest_price_date": latest_date,
            "current_market_value": round(current_value, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "unrealized_pnl_percent": round(unrealized_pnl_pct, 2),
            "portfolios": portfolios_found,
            "lots": matching_lots,
            "sales": matching_sales,
            "stated_theses": theses,
        }
