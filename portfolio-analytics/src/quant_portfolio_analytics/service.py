"""Application service that composes persistence, cache, and analytics."""

from __future__ import annotations

from datetime import date, timedelta

from .analytics import AnalyticsEngine
from .config import Settings
from .domain import PortfolioDetail
from .market_data import CachedMarketDataService, MarketDataProvider
from .storage import Database, LotRepository, MarketBarRepository, PortfolioRepository


class NotFoundError(LookupError):
    pass


class PortfolioAnalyticsService:
    def __init__(self, settings: Settings, provider: MarketDataProvider) -> None:
        self.settings = settings
        self.database = Database(settings.database_path)
        self.portfolios = PortfolioRepository(self.database)
        self.lots = LotRepository(self.database)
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
            **portfolio.model_dump(), lots=self.lots.list_for_portfolio(portfolio_id)
        )

    def analyze(
        self,
        portfolio_id: str,
        *,
        lookback_years: int | None = None,
        risk_free_rate: float | None = None,
        confidence_level: float | None = None,
        force_refresh: bool = False,
    ) -> dict[str, object]:
        detail = self.detail(portfolio_id)
        if not detail.lots:
            raise ValueError("Portfolio has no entry lots")
        years = lookback_years or self.settings.default_lookback_years
        today = date.today()
        lookback_start = today - timedelta(days=round(years * 365.25))
        earliest_entry = min(lot.entry_date for lot in detail.lots)
        start = min(lookback_start, earliest_entry)
        symbols = sorted({lot.symbol for lot in detail.lots} | {detail.benchmark_symbol})
        results = {
            symbol: self.market_data.ensure(symbol, start, today, force=force_refresh)
            for symbol in symbols
        }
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
        return engine.analyze(detail, detail.lots, results)
