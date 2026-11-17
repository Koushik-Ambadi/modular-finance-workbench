"""Application service that composes persistence, cache, and analytics."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Any, Literal

from .analytics import AnalyticsEngine
from .analytics.accounting import build_fifo_ledger
from .analytics.names import resolve_asset_name
from .config import Settings
from .domain import (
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
    Database,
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
        loaded_results = {}
        data_errors: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=min(4, len(symbols))) as executor:
            pending = {
                executor.submit(
                    self.market_data.ensure, symbol, start, today, force=force_refresh
                ): symbol
                for symbol in symbols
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
        return engine.analyze(
            detail,
            detail.lots,
            detail.sales,
            results,
            data_errors=data_errors,
            realized_period_start=period_start,
            realized_period_end=period_end,
            realized_period_label=period_label,
        )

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
            top_holding = max(holdings, key=lambda h: float(h.get("weight") or 0.0), default=None)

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
                "holdings_count": len(holdings),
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
            # 1. Best performing portfolio
            valid_returns = [c for c in portfolio_scorecards if c["annualized_return"] is not None]
            if valid_returns:
                best_ret = max(valid_returns, key=lambda c: c["annualized_return"])
                insights.append({
                    "tag": "Top Performer",
                    "badge": "success",
                    "icon": "🏆",
                    "title": f"'{best_ret['name']}' is leading total performance",
                    "text": (
                        f"Delivering an annualized return of {best_ret['annualized_return']:+.1%} "
                        f"with a Sortino ratio of {best_ret['sortino_ratio'] or 0:.2f}. "
                        f"It currently accounts for {best_ret['share_of_wealth']:.1%} of your overall wealth."
                    ),
                })

            # 2. Defensive anchor
            valid_betas = [c for c in portfolio_scorecards if c["beta"] is not None]
            if valid_betas:
                defensive = min(valid_betas, key=lambda c: c["beta"])
                insights.append({
                    "tag": "Defensive Cushion",
                    "badge": "neutral",
                    "icon": "🛡️",
                    "title": f"'{defensive['name']}' provides portfolio stability",
                    "text": (
                        f"With a market beta of {defensive['beta']:.2f} and maximum historical drawdown of "
                        f"{defensive['maximum_drawdown'] or 0:.1%}, this portfolio helps insulate your assets during market pullbacks."
                    ),
                })

            # 3. Capital allocation & dominant portfolio
            dominant = max(portfolio_scorecards, key=lambda c: c["share_of_wealth"])
            if dominant["share_of_wealth"] > 0.6 and len(portfolio_scorecards) > 1:
                insights.append({
                    "tag": "Capital Concentration",
                    "badge": "warning",
                    "icon": "⚖️",
                    "title": f"Heavy concentration in '{dominant['name']}'",
                    "text": (
                        f"{dominant['share_of_wealth']:.1%} of your total wealth is held in '{dominant['name']}'. "
                        f"Be aware that your aggregate net worth is largely driven by this portfolio's trajectory."
                    ),
                })
            elif len(portfolio_scorecards) > 1:
                insights.append({
                    "tag": "Balanced Allocation",
                    "badge": "neutral",
                    "icon": "⚖️",
                    "title": "Healthy capital diversification across portfolios",
                    "text": (
                        f"Your wealth is divided across {len(portfolio_scorecards)} portfolios across "
                        f"{len(groups_map)} group(s). No single portfolio exceeds 60% concentration."
                    ),
                })

            # 4. Overlap insight
            if overlaps:
                top_overlap = overlaps[0]
                names = ", ".join(o["asset_name"] for o in overlaps[:3])
                insights.append({
                    "tag": "Duplicate Exposure",
                    "badge": "warning",
                    "icon": "🔍",
                    "title": f"{len(overlaps)} asset(s) held across multiple portfolios",
                    "text": (
                        f"You hold overlapping positions in {names}. "
                        f"Your largest common asset '{top_overlap['asset_name']}' represents "
                        f"{top_overlap['aggregate_share']:.1%} of your total net worth across {len(top_overlap['occurrences'])} portfolios."
                    ),
                })
            else:
                insights.append({
                    "tag": "No Overlaps",
                    "badge": "success",
                    "icon": "✨",
                    "title": "Clean separation of holdings",
                    "text": "None of your stocks are duplicated across portfolios. Each portfolio holds distinct assets.",
                })

            # 5. Booked profit summary
            if total_realized_pnl > 0:
                insights.append({
                    "tag": "Booked Wealth",
                    "badge": "success",
                    "icon": "💰",
                    "title": "Total realized gains across all accounts",
                    "text": f"You have booked a total of {total_realized_pnl:,.2f} in realized profits from exits across your portfolios.",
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
