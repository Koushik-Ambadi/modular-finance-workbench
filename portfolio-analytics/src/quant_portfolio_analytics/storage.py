"""SQLite persistence for user state and normalized daily market bars."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd

from .analytics.names import resolve_asset_name
from .domain import (
    Feedback,
    FeedbackCreate,
    FeedbackUpdate,
    Lot,
    LotCreate,
    LotUpdate,
    Portfolio,
    PortfolioCreate,
    PortfolioUpdate,
    Sale,
    SaleCreate,
    SaleUpdate,
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS portfolios (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    benchmark_symbol TEXT NOT NULL,
                    currency TEXT NOT NULL CHECK(length(currency) = 3),
                    description TEXT NOT NULL DEFAULT '',
                    group_name TEXT NOT NULL DEFAULT 'Main',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS lots (
                    id TEXT PRIMARY KEY,
                    portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
                    symbol TEXT NOT NULL,
                    asset_name TEXT NOT NULL DEFAULT '',
                    entry_date TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    entry_price TEXT NOT NULL,
                    fees TEXT NOT NULL DEFAULT '0',
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_lots_portfolio_symbol_date
                    ON lots(portfolio_id, symbol, entry_date);

                CREATE TABLE IF NOT EXISTS sales (
                    id TEXT PRIMARY KEY,
                    portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
                    symbol TEXT NOT NULL,
                    sold_at TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    sale_price TEXT NOT NULL,
                    fees TEXT NOT NULL DEFAULT '0',
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sales_portfolio_symbol_date
                    ON sales(portfolio_id, symbol, sold_at);

                CREATE TABLE IF NOT EXISTS market_bars (
                    symbol TEXT NOT NULL,
                    interval TEXT NOT NULL,
                    adjusted INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL NOT NULL,
                    source TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    PRIMARY KEY(symbol, interval, adjusted, date)
                );
                CREATE INDEX IF NOT EXISTS idx_market_bars_coverage
                    ON market_bars(symbol, interval, adjusted, date);
                """
            )
            lot_columns = {
                str(row["name"]) for row in connection.execute("PRAGMA table_info(lots)")
            }
            if "asset_name" not in lot_columns:
                connection.execute(
                    "ALTER TABLE lots ADD COLUMN asset_name TEXT NOT NULL DEFAULT ''"
                )
            portfolio_columns = {
                str(row["name"]) for row in connection.execute("PRAGMA table_info(portfolios)")
            }
            if "group_name" not in portfolio_columns:
                connection.execute(
                    "ALTER TABLE portfolios ADD COLUMN group_name TEXT NOT NULL DEFAULT 'Main'"
                )
            empty_lots = connection.execute(
                "SELECT id, symbol FROM lots WHERE asset_name IS NULL OR asset_name = ''"
            ).fetchall()
            for row in empty_lots:
                connection.execute(
                    "UPDATE lots SET asset_name = ? WHERE id = ?",
                    (resolve_asset_name(row["symbol"]), row["id"]),
                )

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


def _portfolio_from_row(row: sqlite3.Row) -> Portfolio:
    values = dict(row)
    values.setdefault("group_name", "Main")
    return Portfolio(**values)


def _lot_from_row(row: sqlite3.Row) -> Lot:
    values = dict(row)
    values["quantity"] = Decimal(values["quantity"])
    values["entry_price"] = Decimal(values["entry_price"])
    values["fees"] = Decimal(values["fees"])
    return Lot(**values)


def _sale_from_row(row: sqlite3.Row) -> Sale:
    values = dict(row)
    values["quantity"] = Decimal(values["quantity"])
    values["sale_price"] = Decimal(values["sale_price"])
    values["fees"] = Decimal(values["fees"])
    return Sale(**values)


class PortfolioRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self) -> list[Portfolio]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM portfolios ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [_portfolio_from_row(row) for row in rows]

    def get(self, portfolio_id: str) -> Portfolio | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM portfolios WHERE id = ?", (portfolio_id,)
            ).fetchone()
        return _portfolio_from_row(row) if row else None

    def create(self, payload: PortfolioCreate) -> Portfolio:
        portfolio_id = str(uuid4())
        now = _utc_now()
        with self.database.connect() as connection:
            connection.execute(
                """INSERT INTO portfolios
                (id, name, benchmark_symbol, currency, description, group_name, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    portfolio_id,
                    payload.name,
                    payload.benchmark_symbol,
                    payload.currency,
                    payload.description,
                    payload.group_name or "Main",
                    now,
                    now,
                ),
            )
        result = self.get(portfolio_id)
        assert result is not None
        return result

    def update(self, portfolio_id: str, payload: PortfolioUpdate) -> Portfolio | None:
        with self.database.connect() as connection:
            cursor = connection.execute(
                """UPDATE portfolios SET name = ?, benchmark_symbol = ?, currency = ?,
                description = ?, group_name = ?, updated_at = ? WHERE id = ?""",
                (
                    payload.name,
                    payload.benchmark_symbol,
                    payload.currency,
                    payload.description,
                    payload.group_name or "Main",
                    _utc_now(),
                    portfolio_id,
                ),
            )
        return self.get(portfolio_id) if cursor.rowcount else None

    def delete(self, portfolio_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM portfolios WHERE id = ?", (portfolio_id,))
        return bool(cursor.rowcount)


class LotRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list_for_portfolio(self, portfolio_id: str) -> list[Lot]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM lots WHERE portfolio_id = ? ORDER BY entry_date, symbol, created_at",
                (portfolio_id,),
            ).fetchall()
        return [_lot_from_row(row) for row in rows]

    def get(self, lot_id: str) -> Lot | None:
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM lots WHERE id = ?", (lot_id,)).fetchone()
        return _lot_from_row(row) if row else None

    def create(self, portfolio_id: str, payload: LotCreate) -> Lot:
        lot_id = str(uuid4())
        now = _utc_now()
        asset_name = resolve_asset_name(payload.symbol, payload.asset_name)
        with self.database.connect() as connection:
            connection.execute(
                """INSERT INTO lots
                (id, portfolio_id, symbol, asset_name, entry_date, quantity,
                 entry_price, fees, note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    lot_id,
                    portfolio_id,
                    payload.symbol,
                    asset_name,
                    payload.entry_date.isoformat(),
                    str(payload.quantity),
                    str(payload.entry_price),
                    str(payload.fees),
                    payload.note,
                    now,
                    now,
                ),
            )
        result = self.get(lot_id)
        assert result is not None
        return result

    def update(self, lot_id: str, payload: LotUpdate) -> Lot | None:
        with self.database.connect() as connection:
            cursor = connection.execute(
                """UPDATE lots SET symbol = ?, entry_date = ?, quantity = ?, entry_price = ?,
                asset_name = ?, fees = ?, note = ?, updated_at = ? WHERE id = ?""",
                (
                    payload.symbol,
                    payload.entry_date.isoformat(),
                    str(payload.quantity),
                    str(payload.entry_price),
                    payload.asset_name,
                    str(payload.fees),
                    payload.note,
                    _utc_now(),
                    lot_id,
                ),
            )
        return self.get(lot_id) if cursor.rowcount else None

    def delete(self, lot_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM lots WHERE id = ?", (lot_id,))
        return bool(cursor.rowcount)

    def delete_symbol(self, portfolio_id: str, symbol: str) -> int:
        with self.database.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM lots WHERE portfolio_id = ? AND symbol = ?",
                (portfolio_id, symbol.strip().upper()),
            )
        return int(cursor.rowcount)


class SaleRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list_for_portfolio(self, portfolio_id: str) -> list[Sale]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM sales WHERE portfolio_id = ? ORDER BY sold_at, created_at",
                (portfolio_id,),
            ).fetchall()
        return [_sale_from_row(row) for row in rows]

    def get(self, sale_id: str) -> Sale | None:
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        return _sale_from_row(row) if row else None

    def create(self, portfolio_id: str, payload: SaleCreate) -> Sale:
        sale_id = str(uuid4())
        now = _utc_now()
        with self.database.connect() as connection:
            connection.execute(
                """INSERT INTO sales
                (id, portfolio_id, symbol, sold_at, quantity, sale_price,
                 fees, note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    sale_id,
                    portfolio_id,
                    payload.symbol,
                    payload.sold_at.isoformat(),
                    str(payload.quantity),
                    str(payload.sale_price),
                    str(payload.fees),
                    payload.note,
                    now,
                    now,
                ),
            )
        result = self.get(sale_id)
        assert result is not None
        return result

    def update(self, sale_id: str, payload: SaleUpdate) -> Sale | None:
        with self.database.connect() as connection:
            cursor = connection.execute(
                """UPDATE sales SET symbol = ?, sold_at = ?, quantity = ?,
                sale_price = ?, fees = ?, note = ?, updated_at = ? WHERE id = ?""",
                (
                    payload.symbol,
                    payload.sold_at.isoformat(),
                    str(payload.quantity),
                    str(payload.sale_price),
                    str(payload.fees),
                    payload.note,
                    _utc_now(),
                    sale_id,
                ),
            )
        return self.get(sale_id) if cursor.rowcount else None

    def delete(self, sale_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM sales WHERE id = ?", (sale_id,))
        return bool(cursor.rowcount)


class MarketBarRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def coverage(
        self, symbol: str, interval: str = "1d", adjusted: bool = True
    ) -> tuple[date, date, datetime] | None:
        with self.database.connect() as connection:
            row = connection.execute(
                """SELECT MIN(date) AS start_date, MAX(date) AS end_date,
                MAX(fetched_at) AS fetched_at FROM market_bars
                WHERE symbol = ? AND interval = ? AND adjusted = ?""",
                (symbol, interval, int(adjusted)),
            ).fetchone()
        if not row or row["start_date"] is None:
            return None
        return (
            date.fromisoformat(row["start_date"]),
            date.fromisoformat(row["end_date"]),
            datetime.fromisoformat(row["fetched_at"]),
        )

    def load(
        self, symbol: str, start: date, end: date, interval: str = "1d", adjusted: bool = True
    ) -> pd.DataFrame:
        with self.database.connect() as connection:
            rows = connection.execute(
                """SELECT date, open, high, low, close, volume, source, fetched_at
                FROM market_bars WHERE symbol = ? AND interval = ? AND adjusted = ?
                AND date >= ? AND date <= ? ORDER BY date""",
                (symbol, interval, int(adjusted), start.isoformat(), end.isoformat()),
            ).fetchall()
        if not rows:
            return pd.DataFrame(
                columns=["open", "high", "low", "close", "volume", "source", "fetched_at"]
            )
        frame = pd.DataFrame([dict(row) for row in rows])
        frame["date"] = pd.to_datetime(frame["date"])
        return frame.set_index("date")

    def upsert(
        self,
        symbol: str,
        bars: pd.DataFrame,
        source: str,
        interval: str = "1d",
        adjusted: bool = True,
    ) -> int:
        if bars.empty:
            return 0
        fetched_at = _utc_now()
        records: list[tuple[Any, ...]] = []
        for timestamp, (_, row) in zip(pd.DatetimeIndex(bars.index), bars.iterrows(), strict=True):
            records.append(
                (
                    symbol,
                    interval,
                    int(adjusted),
                    timestamp.date().isoformat(),
                    float(row["open"]),
                    float(row["high"]),
                    float(row["low"]),
                    float(row["close"]),
                    float(row.get("volume", 0.0)),
                    source,
                    fetched_at,
                )
            )
        with self.database.connect() as connection:
            connection.executemany(
                """INSERT INTO market_bars
                (symbol, interval, adjusted, date, open, high, low, close,
                 volume, source, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol, interval, adjusted, date) DO UPDATE SET
                open=excluded.open, high=excluded.high, low=excluded.low,
                close=excluded.close, volume=excluded.volume, source=excluded.source,
                fetched_at=excluded.fetched_at""",
                records,
            )
        return len(records)


def seed_dummy_portfolio(portfolios: PortfolioRepository, lots: LotRepository) -> Portfolio:
    existing = next((item for item in portfolios.list() if item.name == "India Quality Demo"), None)
    if existing:
        return existing
    portfolio = portfolios.create(
        PortfolioCreate(
            name="India Quality Demo",
            benchmark_symbol="^NSEI",
            currency="INR",
            description="Editable dummy portfolio with multiple dated entry lots.",
            group_name="Demo",
        )
    )
    seeds: Iterable[LotCreate] = (
        LotCreate(
            symbol="RELIANCE.NS",
            asset_name="Reliance Industries",
            entry_date=date(2023, 4, 3),
            quantity=Decimal("12"),
            entry_price=Decimal("2198.45"),
            note="First entry",
        ),
        LotCreate(
            symbol="RELIANCE.NS",
            asset_name="Reliance Industries",
            entry_date=date(2024, 3, 4),
            quantity=Decimal("8"),
            entry_price=Decimal("2987.10"),
            note="Second entry",
        ),
        LotCreate(
            symbol="ICICIBANK.NS",
            asset_name="ICICI Bank",
            entry_date=date(2023, 8, 1),
            quantity=Decimal("35"),
            entry_price=Decimal("997.35"),
        ),
        LotCreate(
            symbol="SUNPHARMA.NS",
            asset_name="Sun Pharmaceutical",
            entry_date=date(2024, 1, 15),
            quantity=Decimal("20"),
            entry_price=Decimal("1332.80"),
        ),
    )
    for payload in seeds:
        lots.create(portfolio.id, payload)
    return portfolio
