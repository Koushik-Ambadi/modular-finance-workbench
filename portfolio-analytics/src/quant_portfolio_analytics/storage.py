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
    Alert,
    AlertCreate,
    AlertUpdate,
    Dividend,
    DividendCreate,
    DividendUpdate,
    Feedback,
    FeedbackCreate,
    FeedbackUpdate,
    Lot,
    LotCreate,
    LotUpdate,
    Portfolio,
    PortfolioCharge,
    PortfolioChargeCreate,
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

                CREATE TABLE IF NOT EXISTS feedback (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'user_interaction',
                    endpoint TEXT NOT NULL DEFAULT '',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    status TEXT NOT NULL DEFAULT 'open',
                    tags TEXT NOT NULL DEFAULT '',
                    resolution_note TEXT NOT NULL DEFAULT '',
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_feedback_category_status
                    ON feedback(category, status);
                CREATE INDEX IF NOT EXISTS idx_feedback_created_at
                    ON feedback(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_feedback_priority
                    ON feedback(priority);

                CREATE TABLE IF NOT EXISTS alerts (
                    id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    portfolio_id TEXT,
                    trigger_type TEXT NOT NULL,
                    target_value REAL NOT NULL,
                    secondary_value REAL,
                    severity TEXT NOT NULL DEFAULT 'high',
                    action_message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    tags TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    triggered_at TEXT,
                    last_checked_at TEXT,
                    last_evaluated_price REAL,
                    metadata TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_alerts_symbol_status
                    ON alerts(symbol, status);
                CREATE INDEX IF NOT EXISTS idx_alerts_created_at
                    ON alerts(created_at DESC);

                CREATE TABLE IF NOT EXISTS dividends (
                    id TEXT PRIMARY KEY,
                    portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
                    symbol TEXT NOT NULL,
                    asset_name TEXT NOT NULL DEFAULT '',
                    isin TEXT NOT NULL DEFAULT '',
                    ex_date TEXT NOT NULL,
                    shares TEXT NOT NULL,
                    dividend_per_share TEXT NOT NULL,
                    net_amount TEXT NOT NULL,
                    tax_deducted TEXT NOT NULL DEFAULT '0',
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_dividends_portfolio_symbol_date
                    ON dividends(portfolio_id, symbol, ex_date);

                CREATE TABLE IF NOT EXISTS portfolio_charges (
                    id TEXT PRIMARY KEY,
                    portfolio_id TEXT NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
                    category TEXT NOT NULL,
                    amount TEXT NOT NULL,
                    period_start TEXT,
                    period_end TEXT,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_charges_portfolio
                    ON portfolio_charges(portfolio_id);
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


def _feedback_from_row(row: sqlite3.Row) -> Feedback:
    values = dict(row)
    metadata_val = values.get("metadata", "{}")
    if isinstance(metadata_val, str):
        try:
            values["metadata"] = json.loads(metadata_val)
        except Exception:
            values["metadata"] = {}
    return Feedback(**values)


def _alert_from_row(row: sqlite3.Row) -> Alert:
    values = dict(row)
    metadata_val = values.get("metadata", "{}")
    if isinstance(metadata_val, str):
        try:
            values["metadata"] = json.loads(metadata_val)
        except Exception:
            values["metadata"] = {}
    return Alert(**values)


def _dividend_from_row(row: sqlite3.Row) -> Dividend:
    values = dict(row)
    values["shares"] = Decimal(str(values["shares"]))
    values["dividend_per_share"] = Decimal(str(values["dividend_per_share"]))
    values["net_amount"] = Decimal(str(values["net_amount"]))
    values["tax_deducted"] = Decimal(str(values.get("tax_deducted", "0") or "0"))
    if isinstance(values["ex_date"], str):
        values["ex_date"] = date.fromisoformat(values["ex_date"])
    return Dividend(**values)


def _charge_from_row(row: sqlite3.Row) -> PortfolioCharge:
    values = dict(row)
    values["amount"] = Decimal(str(values["amount"]))
    if values.get("period_start") and isinstance(values["period_start"], str):
        values["period_start"] = date.fromisoformat(values["period_start"])
    if values.get("period_end") and isinstance(values["period_end"], str):
        values["period_end"] = date.fromisoformat(values["period_end"])
    return PortfolioCharge(**values)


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


class FeedbackRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(self, payload: FeedbackCreate) -> Feedback:
        feedback_id = str(uuid4())
        now = _utc_now()
        metadata_str = json.dumps(payload.metadata or {})
        with self.database.connect() as connection:
            connection.execute(
                """INSERT INTO feedback
                (id, category, title, description, source, endpoint, priority,
                 status, tags, resolution_note, metadata, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    feedback_id,
                    payload.category,
                    payload.title,
                    payload.description,
                    payload.source,
                    payload.endpoint,
                    payload.priority,
                    "open",
                    payload.tags,
                    "",
                    metadata_str,
                    now,
                    now,
                ),
            )
        result = self.get(feedback_id)
        assert result is not None
        return result

    def get(self, feedback_id: str) -> Feedback | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM feedback WHERE id = ?",
                (feedback_id,),
            ).fetchone()
        return _feedback_from_row(row) if row else None

    def list(
        self,
        category: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        source: str | None = None,
        tag: str | None = None,
        limit: int = 100,
    ) -> list[Feedback]:
        query = "SELECT * FROM feedback WHERE 1=1"
        params: list[Any] = []
        if category:
            query += " AND category = ?"
            params.append(category)
        if status:
            query += " AND status = ?"
            params.append(status)
        if priority:
            query += " AND priority = ?"
            params.append(priority)
        if source:
            query += " AND source = ?"
            params.append(source)
        if tag:
            query += " AND tags LIKE ?"
            params.append(f"%{tag.strip()}%")
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self.database.connect() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return [_feedback_from_row(row) for row in rows]

    def update(self, feedback_id: str, payload: FeedbackUpdate) -> Feedback | None:
        current = self.get(feedback_id)
        if current is None:
            return None

        status = payload.status if payload.status is not None else current.status
        priority = payload.priority if payload.priority is not None else current.priority
        title = payload.title if payload.title is not None else current.title
        description = payload.description if payload.description is not None else current.description
        tags = payload.tags if payload.tags is not None else current.tags
        resolution_note = (
            payload.resolution_note
            if payload.resolution_note is not None
            else current.resolution_note
        )
        metadata = payload.metadata if payload.metadata is not None else current.metadata
        metadata_str = json.dumps(metadata)
        now = _utc_now()

        with self.database.connect() as connection:
            cursor = connection.execute(
                """UPDATE feedback SET
                    status = ?, priority = ?, title = ?, description = ?,
                    tags = ?, resolution_note = ?, metadata = ?, updated_at = ?
                WHERE id = ?""",
                (
                    status,
                    priority,
                    title,
                    description,
                    tags,
                    resolution_note,
                    metadata_str,
                    now,
                    feedback_id,
                ),
            )
        return self.get(feedback_id) if cursor.rowcount else None

    def delete(self, feedback_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM feedback WHERE id = ?", (feedback_id,))
        return bool(cursor.rowcount)

    def consolidate(self) -> dict[str, Any]:
        with self.database.connect() as connection:
            rows = connection.execute("SELECT * FROM feedback ORDER BY created_at DESC").fetchall()

        items = [_feedback_from_row(row) for row in rows]

        status_counts = {"open": 0, "triaged": 0, "in_progress": 0, "resolved": 0, "deferred": 0}
        category_counts = {
            "bug": 0,
            "feature": 0,
            "strategy": 0,
            "idea": 0,
            "plan": 0,
            "other": 0,
        }
        priority_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}

        active_bugs = []
        feature_backlog = []
        strategies_and_ideas = []
        future_plans = []

        for item in items:
            item_dict = item.model_dump(mode="json")
            status_counts[item.status] = status_counts.get(item.status, 0) + 1
            category_counts[item.category] = category_counts.get(item.category, 0) + 1
            priority_counts[item.priority] = priority_counts.get(item.priority, 0) + 1

            if item.category == "bug" and item.status in {"open", "triaged", "in_progress"}:
                active_bugs.append(item_dict)
            elif item.category == "feature" and item.status in {"open", "triaged", "in_progress"}:
                feature_backlog.append(item_dict)
            elif item.category in {"strategy", "idea"}:
                strategies_and_ideas.append(item_dict)
            elif item.category == "plan":
                future_plans.append(item_dict)

        summary_parts = [
            f"Consolidated feedback database contains {len(items)} record(s).",
            f"Active bugs: {len(active_bugs)} ({priority_counts.get('critical', 0)} critical, {priority_counts.get('high', 0)} high).",
            f"Feature candidates: {len(feature_backlog)}.",
            f"Active strategies/ideas: {len(strategies_and_ideas)}.",
            f"Future version roadmap plans: {len(future_plans)}.",
        ]

        return {
            "total_count": len(items),
            "status_counts": status_counts,
            "category_counts": category_counts,
            "priority_counts": priority_counts,
            "active_bugs": active_bugs,
            "feature_backlog": feature_backlog,
            "strategies_and_ideas": strategies_and_ideas,
            "future_plans": future_plans,
            "recent_entries": [item.model_dump(mode="json") for item in items[:10]],
            "executive_summary": " ".join(summary_parts),
        }


class AlertRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(self, payload: AlertCreate) -> Alert:
        alert_id = str(uuid4())
        now = _utc_now()
        metadata_str = json.dumps(payload.metadata or {})
        with self.database.connect() as connection:
            connection.execute(
                """INSERT INTO alerts
                (id, symbol, portfolio_id, trigger_type, target_value, secondary_value,
                 severity, action_message, status, tags, created_at, updated_at,
                 triggered_at, last_checked_at, last_evaluated_price, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?)""",
                (
                    alert_id,
                    payload.symbol,
                    payload.portfolio_id,
                    payload.trigger_type,
                    payload.target_value,
                    payload.secondary_value,
                    payload.severity,
                    payload.action_message,
                    "active",
                    payload.tags,
                    now,
                    now,
                    metadata_str,
                ),
            )
        result = self.get(alert_id)
        assert result is not None
        return result

    def get(self, alert_id: str) -> Alert | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM alerts WHERE id = ?",
                (alert_id,),
            ).fetchone()
        return _alert_from_row(row) if row else None

    def list(
        self,
        symbol: str | None = None,
        status: str | None = None,
        severity: str | None = None,
        portfolio_id: str | None = None,
        limit: int = 100,
    ) -> list[Alert]:
        query = "SELECT * FROM alerts WHERE 1=1"
        params: list[Any] = []
        if symbol:
            query += " AND symbol = ?"
            params.append(symbol.strip().upper())
        if status:
            query += " AND status = ?"
            params.append(status)
        if severity:
            query += " AND severity = ?"
            params.append(severity)
        if portfolio_id:
            query += " AND portfolio_id = ?"
            params.append(portfolio_id)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self.database.connect() as connection:
            rows = connection.execute(query, tuple(params)).fetchall()
        return [_alert_from_row(row) for row in rows]

    def update(self, alert_id: str, payload: AlertUpdate) -> Alert | None:
        current = self.get(alert_id)
        if current is None:
            return None

        status = payload.status if payload.status is not None else current.status
        target_value = (
            payload.target_value if payload.target_value is not None else current.target_value
        )
        secondary_value = (
            payload.secondary_value
            if payload.secondary_value is not None
            else current.secondary_value
        )
        action_message = (
            payload.action_message
            if payload.action_message is not None
            else current.action_message
        )
        severity = payload.severity if payload.severity is not None else current.severity
        metadata = payload.metadata if payload.metadata is not None else current.metadata
        metadata_str = json.dumps(metadata)
        now = _utc_now()

        with self.database.connect() as connection:
            cursor = connection.execute(
                """UPDATE alerts SET
                    status = ?, target_value = ?, secondary_value = ?,
                    action_message = ?, severity = ?, metadata = ?, updated_at = ?
                WHERE id = ?""",
                (
                    status,
                    target_value,
                    secondary_value,
                    action_message,
                    severity,
                    metadata_str,
                    now,
                    alert_id,
                ),
            )
        return self.get(alert_id) if cursor.rowcount else None

    def trigger(
        self,
        alert_id: str,
        current_price: float,
        *,
        target_value: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Alert | None:
        now = _utc_now()
        updates = [
            "status = 'triggered'",
            "triggered_at = ?",
            "last_checked_at = ?",
            "last_evaluated_price = ?",
            "updated_at = ?",
        ]
        params: list[Any] = [now, now, current_price, now]
        if target_value is not None:
            updates.append("target_value = ?")
            params.append(target_value)
        if metadata is not None:
            updates.append("metadata = ?")
            params.append(json.dumps(metadata))
        params.append(alert_id)
        with self.database.connect() as connection:
            cursor = connection.execute(
                f"UPDATE alerts SET {', '.join(updates)} WHERE id = ?",
                tuple(params),
            )
        return self.get(alert_id) if cursor.rowcount else None

    def update_check(
        self,
        alert_id: str,
        current_price: float,
        *,
        target_value: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = _utc_now()
        updates = ["last_checked_at = ?", "last_evaluated_price = ?", "updated_at = ?"]
        params: list[Any] = [now, current_price, now]
        if target_value is not None:
            updates.append("target_value = ?")
            params.append(target_value)
        if metadata is not None:
            updates.append("metadata = ?")
            params.append(json.dumps(metadata))
        params.append(alert_id)
        with self.database.connect() as connection:
            connection.execute(
                f"UPDATE alerts SET {', '.join(updates)} WHERE id = ?",
                tuple(params),
            )

    def delete(self, alert_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
        return bool(cursor.rowcount)


class DividendRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list_for_portfolio(self, portfolio_id: str) -> list[Dividend]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM dividends WHERE portfolio_id = ? ORDER BY ex_date DESC, symbol",
                (portfolio_id,),
            ).fetchall()
        return [_dividend_from_row(row) for row in rows]

    def get(self, dividend_id: str) -> Dividend | None:
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM dividends WHERE id = ?", (dividend_id,)).fetchone()
        return _dividend_from_row(row) if row else None

    def create(self, portfolio_id: str, payload: DividendCreate) -> Dividend:
        dividend_id = str(uuid4())
        now = _utc_now()
        asset_name = resolve_asset_name(payload.symbol, payload.asset_name)
        with self.database.connect() as connection:
            connection.execute(
                """INSERT INTO dividends
                (id, portfolio_id, symbol, asset_name, isin, ex_date, shares,
                 dividend_per_share, net_amount, tax_deducted, note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    dividend_id,
                    portfolio_id,
                    payload.symbol,
                    asset_name,
                    payload.isin,
                    payload.ex_date.isoformat(),
                    str(payload.shares),
                    str(payload.dividend_per_share),
                    str(payload.net_amount),
                    str(payload.tax_deducted),
                    payload.note,
                    now,
                    now,
                ),
            )
        result = self.get(dividend_id)
        assert result is not None
        return result

    def update(self, dividend_id: str, payload: DividendUpdate) -> Dividend | None:
        asset_name = resolve_asset_name(payload.symbol, payload.asset_name)
        with self.database.connect() as connection:
            cursor = connection.execute(
                """UPDATE dividends SET
                    symbol = ?, asset_name = ?, isin = ?, ex_date = ?, shares = ?,
                    dividend_per_share = ?, net_amount = ?, tax_deducted = ?,
                    note = ?, updated_at = ?
                WHERE id = ?""",
                (
                    payload.symbol,
                    asset_name,
                    payload.isin,
                    payload.ex_date.isoformat(),
                    str(payload.shares),
                    str(payload.dividend_per_share),
                    str(payload.net_amount),
                    str(payload.tax_deducted),
                    payload.note,
                    _utc_now(),
                    dividend_id,
                ),
            )
        return self.get(dividend_id) if cursor.rowcount else None

    def delete(self, dividend_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM dividends WHERE id = ?", (dividend_id,))
        return bool(cursor.rowcount)


class ChargesRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list_for_portfolio(self, portfolio_id: str) -> list[PortfolioCharge]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM portfolio_charges WHERE portfolio_id = ? ORDER BY category",
                (portfolio_id,),
            ).fetchall()
        return [_charge_from_row(row) for row in rows]

    def get(self, charge_id: str) -> PortfolioCharge | None:
        with self.database.connect() as connection:
            row = connection.execute("SELECT * FROM portfolio_charges WHERE id = ?", (charge_id,)).fetchone()
        return _charge_from_row(row) if row else None

    def create(self, portfolio_id: str, payload: PortfolioChargeCreate) -> PortfolioCharge:
        charge_id = str(uuid4())
        now = _utc_now()
        with self.database.connect() as connection:
            connection.execute(
                """INSERT INTO portfolio_charges
                (id, portfolio_id, category, amount, period_start, period_end, description, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    charge_id,
                    portfolio_id,
                    payload.category,
                    str(payload.amount),
                    payload.period_start.isoformat() if payload.period_start else None,
                    payload.period_end.isoformat() if payload.period_end else None,
                    payload.description,
                    now,
                    now,
                ),
            )
        result = self.get(charge_id)
        assert result is not None
        return result

    def delete(self, charge_id: str) -> bool:
        with self.database.connect() as connection:
            cursor = connection.execute("DELETE FROM portfolio_charges WHERE id = ?", (charge_id,))
        return bool(cursor.rowcount)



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
