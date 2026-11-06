"""Application service that composes persistence, cache, and analytics."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Literal

from .analytics import AnalyticsEngine
from .analytics.accounting import build_fifo_ledger
from .config import Settings
from .domain import Lot, LotUpdate, PortfolioDetail, Sale, SaleCreate, SaleUpdate
from .market_data import CachedMarketDataService, MarketDataError, MarketDataProvider
from .storage import (
    Database,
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
        symbols = sorted(holding_symbols | {detail.benchmark_symbol})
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
