"""FastAPI composition root and typed HTTP surface."""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .analytics.metrics import metric_catalog
from .config import Settings, get_settings
from .domain import (
    Alert,
    AlertCreate,
    AlertSeverity,
    AlertStatus,
    AlertUpdate,
    Dividend,
    DividendCreate,
    DividendUpdate,
    Feedback,
    FeedbackCategory,
    FeedbackCreate,
    FeedbackPriority,
    FeedbackStatus,
    FeedbackUpdate,
    Lot,
    LotCreate,
    LotUpdate,
    Portfolio,
    PortfolioCharge,
    PortfolioChargeCreate,
    PortfolioCreate,
    PortfolioDetail,
    PortfolioUpdate,
    Sale,
    SaleCreate,
    SaleUpdate,
    TriggerType,
)
from .market_data import MarketDataError, MarketDataProvider, YahooFinanceProvider
from .service import NotFoundError, PortfolioAnalyticsService, RealizedPeriod
from .storage import seed_dummy_portfolio

STATIC_DIR = Path(__file__).resolve().parent / "static"
DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def create_app(
    settings: Settings | None = None,
    provider: MarketDataProvider | None = None,
    *,
    seed_demo: bool = True,
) -> FastAPI:
    runtime_settings = settings or get_settings()
    service = PortfolioAnalyticsService(
        runtime_settings,
        provider or YahooFinanceProvider(runtime_settings.database_path.parent / "yfinance-cache"),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        service.initialize()
        if seed_demo:
            seed_dummy_portfolio(service.portfolios, service.lots)
        yield

    application = FastAPI(
        title="Portfolio Analytics API",
        version=__version__,
        description="Facts-first portfolio and benchmark analytics; no trade recommendations.",
        root_path=runtime_settings.root_path,
        lifespan=lifespan,
    )
    application.state.service = service

    @application.middleware("http")
    async def add_no_cache_headers(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/static") or request.url.path in {"/", "/index.html"}:
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "index.html",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache", "Expires": "0"}
        )

    @application.get("/methodology", include_in_schema=False)
    def methodology() -> FileResponse:
        return FileResponse(DOCS_DIR / "metrics.md", media_type="text/markdown")

    @application.get("/health", include_in_schema=False)
    def root_health() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "quant-portfolio-analytics",
            "version": __version__,
        }

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @application.get("/api/metrics/catalog")
    def metrics_catalog() -> list[dict[str, object]]:
        return metric_catalog()

    @application.get("/api/portfolios", response_model=list[Portfolio])
    def list_portfolios() -> list[Portfolio]:
        return service.portfolios.list()

    @application.post(
        "/api/portfolios", response_model=Portfolio, status_code=status.HTTP_201_CREATED
    )
    def create_portfolio(payload: PortfolioCreate) -> Portfolio:
        try:
            return service.portfolios.create(payload)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Portfolio name already exists") from exc

    @application.get("/api/portfolios/position-context")
    def position_context(
        symbol: str = Query(min_length=1, max_length=32),
        portfolio_id: str | None = None,
        include_lots: bool = True,
        force_refresh: bool = False,
    ) -> dict[str, object]:
        try:
            return service.get_position_context(
                symbol,
                portfolio_id,
                include_lots=include_lots,
                force_refresh=force_refresh,
            )
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/api/portfolios/open-positions")
    def open_positions(
        portfolio_id: str | None = None,
        include_lots: bool = True,
        force_refresh: bool = False,
    ) -> dict[str, object]:
        try:
            return service.get_open_positions(
                portfolio_id=portfolio_id,
                include_lots=include_lots,
                force_refresh=force_refresh,
            )
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.get("/api/portfolios/{portfolio_id}", response_model=PortfolioDetail)
    def get_portfolio(portfolio_id: str) -> PortfolioDetail:
        try:
            return service.detail(portfolio_id)
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.put("/api/portfolios/{portfolio_id}", response_model=Portfolio)
    def update_portfolio(portfolio_id: str, payload: PortfolioUpdate) -> Portfolio:
        try:
            result = service.portfolios.update(portfolio_id, payload)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Portfolio name already exists") from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        return result

    @application.delete("/api/portfolios/{portfolio_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_portfolio(portfolio_id: str) -> Response:
        if not service.portfolios.delete(portfolio_id):
            raise HTTPException(status_code=404, detail="Portfolio not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.post(
        "/api/portfolios/{portfolio_id}/lots",
        response_model=Lot,
        status_code=status.HTTP_201_CREATED,
    )
    def create_lot(portfolio_id: str, payload: LotCreate) -> Lot:
        if service.portfolios.get(portfolio_id) is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        return service.lots.create(portfolio_id, payload)

    @application.put("/api/lots/{lot_id}", response_model=Lot)
    def update_lot(lot_id: str, payload: LotUpdate) -> Lot:
        try:
            result = service.update_lot(lot_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Lot not found")
        return result

    @application.delete("/api/lots/{lot_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_lot(lot_id: str) -> Response:
        try:
            deleted = service.delete_lot(lot_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="Lot not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.delete(
        "/api/portfolios/{portfolio_id}/symbols/{symbol}",
        status_code=status.HTTP_204_NO_CONTENT,
    )
    def delete_symbol(portfolio_id: str, symbol: str) -> Response:
        if service.portfolios.get(portfolio_id) is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        try:
            deleted = service.delete_symbol(portfolio_id, symbol)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Symbol not found in portfolio")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.post(
        "/api/portfolios/{portfolio_id}/sales",
        response_model=Sale,
        status_code=status.HTTP_201_CREATED,
    )
    def create_sale(portfolio_id: str, payload: SaleCreate) -> Sale:
        if service.portfolios.get(portfolio_id) is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        try:
            return service.create_sale(portfolio_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.put("/api/sales/{sale_id}", response_model=Sale)
    def update_sale(sale_id: str, payload: SaleUpdate) -> Sale:
        try:
            result = service.update_sale(sale_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Sale not found")
        return result

    @application.delete("/api/sales/{sale_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_sale(sale_id: str) -> Response:
        if not service.delete_sale(sale_id):
            raise HTTPException(status_code=404, detail="Sale not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/api/portfolios/{portfolio_id}/dividends", response_model=list[Dividend])
    def list_dividends(portfolio_id: str) -> list[Dividend]:
        if service.portfolios.get(portfolio_id) is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        return service.dividends.list_for_portfolio(portfolio_id)

    @application.post(
        "/api/portfolios/{portfolio_id}/dividends",
        response_model=Dividend,
        status_code=status.HTTP_201_CREATED,
    )
    def create_dividend(portfolio_id: str, payload: DividendCreate) -> Dividend:
        if service.portfolios.get(portfolio_id) is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        return service.dividends.create(portfolio_id, payload)

    @application.put("/api/dividends/{dividend_id}", response_model=Dividend)
    def update_dividend(dividend_id: str, payload: DividendUpdate) -> Dividend:
        result = service.dividends.update(dividend_id, payload)
        if result is None:
            raise HTTPException(status_code=404, detail="Dividend not found")
        return result

    @application.delete("/api/dividends/{dividend_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_dividend(dividend_id: str) -> Response:
        if not service.dividends.delete(dividend_id):
            raise HTTPException(status_code=404, detail="Dividend not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get("/api/portfolios/{portfolio_id}/charges", response_model=list[PortfolioCharge])
    def list_charges(portfolio_id: str) -> list[PortfolioCharge]:
        if service.portfolios.get(portfolio_id) is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        return service.charges.list_for_portfolio(portfolio_id)

    @application.post(
        "/api/portfolios/{portfolio_id}/charges",
        response_model=PortfolioCharge,
        status_code=status.HTTP_201_CREATED,
    )
    def create_charge(portfolio_id: str, payload: PortfolioChargeCreate) -> PortfolioCharge:
        if service.portfolios.get(portfolio_id) is None:
            raise HTTPException(status_code=404, detail="Portfolio not found")
        return service.charges.create(portfolio_id, payload)

    @application.delete("/api/charges/{charge_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_charge(charge_id: str) -> Response:
        if not service.charges.delete(charge_id):
            raise HTTPException(status_code=404, detail="Charge not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    def run_analysis(
        portfolio_id: str,
        lookback_years: int,
        risk_free_rate: float,
        confidence_level: float,
        force_refresh: bool,
        realized_period: RealizedPeriod,
        realized_start: date | None,
        realized_end: date | None,
        compact: bool = False,
        include_glossary: bool = True,
        include_timeseries: bool = True,
        correlation_scope: Literal["all", "open"] = "all",
        include_realized_events: bool = True,
    ) -> dict[str, object]:
        try:
            return service.analyze(
                portfolio_id,
                lookback_years=lookback_years,
                risk_free_rate=risk_free_rate,
                confidence_level=confidence_level,
                force_refresh=force_refresh,
                realized_period=realized_period,
                realized_start=realized_start,
                realized_end=realized_end,
                compact=compact,
                include_glossary=include_glossary,
                include_timeseries=include_timeseries,
                correlation_scope=correlation_scope,
                include_realized_events=include_realized_events,
            )
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValueError, MarketDataError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @application.get("/api/portfolios/{portfolio_id}/analytics")
    def analytics(
        portfolio_id: str,
        lookback_years: int = Query(default=5, ge=1, le=20),
        risk_free_rate: float = Query(default=0.06, ge=-0.25, le=1.0),
        confidence_level: float = Query(default=0.95, gt=0.5, lt=1.0),
        realized_period: Annotated[RealizedPeriod, Query()] = "all",
        realized_start: Annotated[date | None, Query()] = None,
        realized_end: Annotated[date | None, Query()] = None,
        compact: bool = False,
        mode: Literal["full", "compact"] | None = None,
        include_glossary: bool = True,
        include_timeseries: bool = True,
        correlation_scope: Literal["all", "open"] = "all",
        include_realized_events: bool = True,
    ) -> dict[str, object]:
        is_compact = compact or (mode == "compact")
        return run_analysis(
            portfolio_id,
            lookback_years,
            risk_free_rate,
            confidence_level,
            False,
            realized_period,
            realized_start,
            realized_end,
            compact=is_compact,
            include_glossary=include_glossary,
            include_timeseries=include_timeseries,
            correlation_scope=correlation_scope,
            include_realized_events=include_realized_events,
        )

    @application.post("/api/portfolios/{portfolio_id}/refresh")
    def refresh(
        portfolio_id: str,
        lookback_years: int = Query(default=5, ge=1, le=20),
        risk_free_rate: float = Query(default=0.06, ge=-0.25, le=1.0),
        confidence_level: float = Query(default=0.95, gt=0.5, lt=1.0),
        realized_period: Annotated[RealizedPeriod, Query()] = "all",
        realized_start: Annotated[date | None, Query()] = None,
        realized_end: Annotated[date | None, Query()] = None,
    ) -> dict[str, object]:
        return run_analysis(
            portfolio_id,
            lookback_years,
            risk_free_rate,
            confidence_level,
            True,
            realized_period,
            realized_start,
            realized_end,
        )

    @application.get("/api/consolidated-analytics")
    def consolidated_analytics(
        lookback_years: int = Query(default=5, ge=1, le=20),
        risk_free_rate: float = Query(default=0.06, ge=-0.25, le=1.0),
        confidence_level: float = Query(default=0.95, gt=0.5, lt=1.0),
        force_refresh: bool = False,
    ) -> dict[str, object]:
        return service.inter_portfolio_analysis(
            lookback_years=lookback_years,
            risk_free_rate=risk_free_rate,
            confidence_level=confidence_level,
            force_refresh=force_refresh,
        )

    @application.post(
        "/api/feedback",
        response_model=Feedback,
        status_code=status.HTTP_201_CREATED,
    )
    def create_feedback(payload: FeedbackCreate) -> Feedback:
        return service.record_feedback(payload)

    @application.get("/api/feedback", response_model=list[Feedback])
    def list_feedback(
        category: FeedbackCategory | None = None,
        status_filter: Annotated[FeedbackStatus | None, Query(alias="status")] = None,
        priority: FeedbackPriority | None = None,
        source: str | None = None,
        tag: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[Feedback]:
        return service.list_feedback(
            category=category,
            status=status_filter,
            priority=priority,
            source=source,
            tag=tag,
            limit=limit,
        )

    @application.get("/api/feedback/summary/consolidated")
    def consolidated_feedback() -> dict[str, object]:
        return service.consolidate_feedback()

    @application.get("/api/feedback/{feedback_id}", response_model=Feedback)
    def get_feedback(feedback_id: str) -> Feedback:
        item = service.get_feedback(feedback_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Feedback record not found")
        return item

    @application.patch("/api/feedback/{feedback_id}", response_model=Feedback)
    def update_feedback(feedback_id: str, payload: FeedbackUpdate) -> Feedback:
        item = service.update_feedback(feedback_id, payload)
        if item is None:
            raise HTTPException(status_code=404, detail="Feedback record not found")
        return item

    @application.delete("/api/feedback/{feedback_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_feedback(feedback_id: str) -> Response:
        deleted = service.delete_feedback(feedback_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Feedback record not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.post(
        "/api/alerts",
        response_model=Alert,
        status_code=status.HTTP_201_CREATED,
    )
    def create_alert(payload: AlertCreate) -> Alert:
        return service.create_alert(payload)

    @application.get("/api/alerts", response_model=list[Alert])
    def list_alerts(
        symbol: str | None = None,
        status_filter: Annotated[AlertStatus | None, Query(alias="status")] = None,
        severity: AlertSeverity | None = None,
        portfolio_id: str | None = None,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> list[Alert]:
        return service.list_alerts(
            symbol=symbol,
            status=status_filter,
            severity=severity,
            portfolio_id=portfolio_id,
            limit=limit,
        )

    @application.post("/api/alerts/evaluate")
    def evaluate_alerts(
        symbol: str | None = None,
    ) -> list[dict[str, object]]:
        return service.evaluate_alerts(symbol=symbol)

    @application.get("/api/alerts/{alert_id}", response_model=Alert)
    def get_alert(alert_id: str) -> Alert:
        item = service.get_alert(alert_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Alert record not found")
        return item

    @application.patch("/api/alerts/{alert_id}", response_model=Alert)
    def update_alert(alert_id: str, payload: AlertUpdate) -> Alert:
        item = service.update_alert(alert_id, payload)
        if item is None:
            raise HTTPException(status_code=404, detail="Alert record not found")
        return item

    @application.delete("/api/alerts/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_alert(alert_id: str) -> Response:
        deleted = service.delete_alert(alert_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Alert record not found")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return application


app = create_app()
