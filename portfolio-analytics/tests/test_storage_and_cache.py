from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from quant_portfolio_analytics.domain import LotCreate, PortfolioCreate, PortfolioUpdate
from quant_portfolio_analytics.market_data import (
    CachedMarketDataService,
    MarketDataError,
    YahooFinanceProvider,
)
from quant_portfolio_analytics.storage import (
    Database,
    LotRepository,
    MarketBarRepository,
    PortfolioRepository,
)


class FakeProvider:
    source_id = "fake-adjusted-v1"

    def __init__(self) -> None:
        self.calls: list[tuple[str, date, date]] = []

    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        self.calls.append((symbol, start, end))
        index = pd.bdate_range(start, end)
        base = pd.Series(range(len(index)), index=index, dtype=float) + 100.0
        return pd.DataFrame(
            {
                "open": base,
                "high": base + 1,
                "low": base - 1,
                "close": base + 0.5,
                "volume": 1000.0,
            },
            index=index,
        )


class UnavailableProvider:
    source_id = "fake-adjusted-v1"

    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        raise MarketDataError(f"no observations for {symbol} in requested range")


def repositories(tmp_path: Path) -> tuple[PortfolioRepository, LotRepository, MarketBarRepository]:
    database = Database(tmp_path / "analytics.sqlite3")
    database.initialize()
    return PortfolioRepository(database), LotRepository(database), MarketBarRepository(database)


def test_multiple_portfolios_and_multiple_symbol_lots(tmp_path: Path) -> None:
    portfolios, lots, _ = repositories(tmp_path)
    first = portfolios.create(PortfolioCreate(name="One", benchmark_symbol="^NSEI", currency="INR"))
    second = portfolios.create(
        PortfolioCreate(name="Two", benchmark_symbol="^GSPC", currency="USD")
    )
    lots.create(
        first.id,
        LotCreate(
            symbol="RELIANCE.NS",
            entry_date=date(2025, 1, 1),
            quantity=Decimal("2"),
            entry_price=Decimal("1200"),
        ),
    )
    lots.create(
        first.id,
        LotCreate(
            symbol="RELIANCE.NS",
            entry_date=date(2025, 6, 1),
            quantity=Decimal("3"),
            entry_price=Decimal("1400"),
        ),
    )
    assert len(portfolios.list()) == 2
    assert len(lots.list_for_portfolio(first.id)) == 2
    assert lots.list_for_portfolio(second.id) == []
    updated = portfolios.update(
        first.id,
        PortfolioUpdate(
            name="One edited", benchmark_symbol="^NSEI", currency="INR", description="changed"
        ),
    )
    assert updated is not None and updated.name == "One edited"
    assert lots.delete_symbol(first.id, "RELIANCE.NS") == 2
    assert portfolios.delete(second.id)


def test_cache_is_checked_before_provider_download(tmp_path: Path) -> None:
    _, _, bars = repositories(tmp_path)
    provider = FakeProvider()
    service = CachedMarketDataService(bars, provider, stale_tolerance_days=0)
    start, end = date(2025, 1, 1), date(2025, 1, 31)
    first = service.ensure("TEST", start, end)
    second = service.ensure("TEST", start, end)
    assert first.cache_status == "miss"
    assert second.cache_status == "hit"
    assert len(provider.calls) == 1
    assert len(first.frame) == len(second.frame)


def test_cache_extends_only_missing_tail(tmp_path: Path) -> None:
    _, _, bars = repositories(tmp_path)
    provider = FakeProvider()
    service = CachedMarketDataService(bars, provider, stale_tolerance_days=0)
    service.ensure("TEST", date(2025, 1, 1), date(2025, 1, 15))
    result = service.ensure("TEST", date(2025, 1, 1), date(2025, 1, 31))
    assert result.cache_status == "extended"
    assert provider.calls[-1][1] == date(2025, 1, 16)
    assert provider.calls[-1][2] == date(2025, 1, 31)


def test_cache_accepts_non_trading_day_gap_at_requested_start(tmp_path: Path) -> None:
    _, _, bars = repositories(tmp_path)
    provider = FakeProvider()
    service = CachedMarketDataService(bars, provider, stale_tolerance_days=4)
    service.ensure("TEST", date(2025, 1, 6), date(2025, 1, 31))
    call_count = len(provider.calls)
    result = service.ensure("TEST", date(2025, 1, 4), date(2025, 1, 31))
    assert result.cache_status == "hit"
    assert len(provider.calls) == call_count
    assert result.available_start == date(2025, 1, 6)


def test_cached_post_inception_history_survives_unfillable_head_gap(tmp_path: Path) -> None:
    _, _, bars = repositories(tmp_path)
    initial = CachedMarketDataService(bars, FakeProvider(), stale_tolerance_days=4)
    initial.ensure("NEWETF", date(2024, 3, 18), date(2025, 1, 31))
    resilient = CachedMarketDataService(bars, UnavailableProvider(), stale_tolerance_days=4)
    result = resilient.ensure("NEWETF", date(2021, 1, 1), date(2025, 1, 31))
    assert result.cache_status == "partial"
    assert result.available_start == date(2024, 3, 18)
    assert not result.frame.empty
    assert result.warning is not None and "instrument inception" in result.warning


def test_yahoo_provider_places_its_internal_cache_in_writable_product_data(
    tmp_path: Path,
) -> None:
    location = tmp_path / "yfinance-cache"
    with patch("quant_portfolio_analytics.market_data.yf.set_tz_cache_location") as configure:
        YahooFinanceProvider(location)
    assert location.is_dir()
    configure.assert_called_once_with(str(location))


def test_yahoo_download_avoids_optional_repair_dependency(tmp_path: Path) -> None:
    index = pd.to_datetime(["2026-01-02", "2026-01-05"])
    downloaded = pd.DataFrame(
        {
            "Open": [100.0, 101.0],
            "High": [101.0, 102.0],
            "Low": [99.0, 100.0],
            "Close": [100.5, 101.5],
            "Volume": [1000.0, 1100.0],
        },
        index=index,
    )
    with (
        patch("quant_portfolio_analytics.market_data.yf.set_tz_cache_location"),
        patch(
            "quant_portfolio_analytics.market_data.yf.download", return_value=downloaded
        ) as fetch,
    ):
        provider = YahooFinanceProvider(tmp_path / "yf")
        result = provider.download("TEST", date(2026, 1, 1), date(2026, 1, 6))
    assert len(result) == 2
    assert fetch.call_args.kwargs["repair"] is False


def test_yahoo_download_retries_one_empty_response(tmp_path: Path) -> None:
    index = pd.to_datetime(["2026-01-02", "2026-01-05"])
    downloaded = pd.DataFrame(
        {
            "Open": [100.0, 101.0],
            "High": [101.0, 102.0],
            "Low": [99.0, 100.0],
            "Close": [100.5, 101.5],
            "Volume": [1000.0, 1100.0],
        },
        index=index,
    )
    with (
        patch("quant_portfolio_analytics.market_data.yf.set_tz_cache_location"),
        patch(
            "quant_portfolio_analytics.market_data.yf.download",
            side_effect=[pd.DataFrame(), downloaded],
        ) as fetch,
    ):
        provider = YahooFinanceProvider(tmp_path / "yf")
        result = provider.download("TEST", date(2026, 1, 1), date(2026, 1, 6))
    assert len(result) == 2
    assert fetch.call_count == 2


def test_initialize_migrates_existing_lots_with_asset_name(tmp_path: Path) -> None:
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE portfolios (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, benchmark_symbol TEXT NOT NULL,
                currency TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE lots (
                id TEXT PRIMARY KEY, portfolio_id TEXT NOT NULL, symbol TEXT NOT NULL,
                entry_date TEXT NOT NULL, quantity TEXT NOT NULL, entry_price TEXT NOT NULL,
                fees TEXT NOT NULL DEFAULT '0', note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            """
        )
    Database(path).initialize()
    with sqlite3.connect(path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(lots)")}
        sales_table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='sales'"
        ).fetchone()
    assert "asset_name" in columns
    assert sales_table is not None
