"""PRJ-006 portfolio backend abstraction for the MCP adapter.

Separates portfolio ledger, alert, and feedback persistence from the pure
market-structure calculation core:
- ``HttpPortfolioBackend`` delegates to the independent ``portfolio-analytics``
  FastAPI service over HTTP when ``PORTFOLIO_API_URL`` is configured.
- ``SqliteCompatBackend`` provides a standalone SQLite fallback when
  ``PORTFOLIO_API_URL`` is unset (e.g., isolated ``FEEDBACK_DB_PATH`` test
  databases or offline local execution), implementing per-portfolio FIFO lot
  accounting with fees matching ``accounting.py``.
"""

from __future__ import annotations

import json
import os
import sqlite3
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from uuid import uuid4

import httpx

_EPSILON = Decimal("1e-9")

VALID_FEEDBACK_CATEGORIES = {"bug", "feature", "strategy", "idea", "plan", "other"}
VALID_FEEDBACK_PRIORITIES = {"low", "medium", "high", "critical"}
VALID_ALERT_TRIGGERS = {
    "price_above",
    "price_below",
    "trailing_stop",
    "atr_band",
    "consecutive_breaches",
    "volume_spike",
}
VALID_ALERT_SEVERITIES = {"info", "medium", "high", "critical"}


@runtime_checkable
class PortfolioBackend(Protocol):
    """Protocol for portfolio, alert, and feedback operations needed by MCP tools."""

    def get_position_context(
        self,
        symbol: str,
        portfolio_id: str | None = None,
        include_lots: bool = True,
    ) -> dict[str, Any]: ...

    def get_open_positions(
        self,
        portfolio_id: str | None = None,
        include_lots: bool = False,
    ) -> dict[str, Any]: ...

    def get_lot_by_id(self, lot_id: str) -> dict[str, Any] | None: ...

    def record_exit(
        self,
        symbol: str,
        quantity: float,
        sale_price: float,
        sold_at: str | None = None,
        fees: float = 0.0,
        portfolio_id: str | None = None,
        note: str = "",
    ) -> dict[str, Any]: ...

    def create_alert(
        self,
        symbol: str,
        trigger_type: str,
        target_value: float,
        action_message: str,
        secondary_value: float | None = None,
        severity: str = "high",
        portfolio_id: str | None = None,
        tags: str = "",
    ) -> dict[str, Any]: ...

    def evaluate_alerts(self, symbol: str | None = None) -> dict[str, Any]: ...

    def record_feedback(
        self,
        category: str,
        title: str,
        description: str,
        source: str = "model_finding",
        endpoint: str = "",
        priority: str = "medium",
        tags: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def get_feedback_summary(
        self,
        category: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]: ...


def default_portfolio_db_path() -> Path:
    """Resolve the default local SQLite path from environment or repository layout."""
    env_val = os.environ.get("FEEDBACK_DB_PATH") or os.environ.get("PORTFOLIO_ANALYTICS_DB_PATH")
    if env_val:
        return Path(env_val)
    return (
        Path(__file__).resolve().parents[2]
        / "portfolio-analytics"
        / "data"
        / "portfolio-analytics.sqlite3"
    )


def resolve_portfolio_backend() -> PortfolioBackend:
    """Return ``HttpPortfolioBackend`` if ``PORTFOLIO_API_URL`` is set, else ``SqliteCompatBackend``."""
    api_url = (
        os.environ.get("PORTFOLIO_API_URL") or os.environ.get("MSEE_PORTFOLIO_API_URL") or ""
    ).strip()
    if api_url:
        return HttpPortfolioBackend(api_url)
    return SqliteCompatBackend(default_portfolio_db_path())


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_tz_iso(raw_ts: str | None) -> str:
    if not raw_ts or not raw_ts.strip():
        return _utc_now_iso()
    dt = datetime.fromisoformat(raw_ts.strip())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _parse_date(raw_value: str) -> date:
    text = raw_value.strip()
    if "T" in text or " " in text:
        return datetime.fromisoformat(text).date()
    return date.fromisoformat(text[:10])


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _build_feedback_summary(
    items: list[dict[str, Any]],
    *,
    category: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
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

    active_bugs: list[dict[str, Any]] = []
    feature_backlog: list[dict[str, Any]] = []
    strategies: list[dict[str, Any]] = []
    plans: list[dict[str, Any]] = []

    for it in items:
        st = str(it.get("status", "open"))
        cat = str(it.get("category", "other"))
        prio = str(it.get("priority", "medium"))
        status_counts[st] = status_counts.get(st, 0) + 1
        category_counts[cat] = category_counts.get(cat, 0) + 1
        priority_counts[prio] = priority_counts.get(prio, 0) + 1

        if cat == "bug" and st in {"open", "triaged", "in_progress"}:
            active_bugs.append(it)
        elif cat == "feature" and st in {"open", "triaged", "in_progress"}:
            feature_backlog.append(it)
        elif cat in {"strategy", "idea"}:
            strategies.append(it)
        elif cat == "plan":
            plans.append(it)

    filtered = items
    if category:
        norm_cat = category.lower().strip()
        filtered = [x for x in filtered if str(x.get("category", "")).lower() == norm_cat]
    if status:
        norm_status = status.lower().strip()
        filtered = [x for x in filtered if str(x.get("status", "")).lower() == norm_status]

    return {
        "total_count": len(items),
        "status_counts": status_counts,
        "category_counts": category_counts,
        "priority_counts": priority_counts,
        "active_bugs_count": len(active_bugs),
        "feature_backlog_count": len(feature_backlog),
        "strategies_count": len(strategies),
        "future_plans_count": len(plans),
        "recent_entries": filtered[:limit],
        "executive_summary": (
            f"{len(items)} total feedback item(s) logged. "
            f"{len(active_bugs)} active bug(s), {len(feature_backlog)} feature request(s), "
            f"{len(strategies)} strategy idea(s), and {len(plans)} future plan(s) recorded."
        ),
    }


def _validate_alert_inputs(trigger_type: str, severity: str) -> tuple[str, str]:
    norm_trigger = trigger_type.strip().lower()
    if norm_trigger not in VALID_ALERT_TRIGGERS:
        raise ValueError(
            f"Unsupported trigger_type '{trigger_type}'. Expected one of {sorted(VALID_ALERT_TRIGGERS)}."
        )
    norm_severity = severity.strip().lower()
    if norm_severity not in VALID_ALERT_SEVERITIES:
        raise ValueError(
            f"Unsupported severity '{severity}'. Expected one of {sorted(VALID_ALERT_SEVERITIES)}."
        )
    return norm_trigger, norm_severity


def _compute_nav_and_volume_flags(
    symbol: str, recent_bars: list[dict[str, Any]]
) -> dict[str, Any]:
    """Derive PRJ-005 NAV/zero-volume diagnostics from recent bars (newest-first or chronological)."""
    is_bo_suffix = symbol.strip().upper().endswith(".BO")
    if not recent_bars:
        return {
            "is_nav_instrument": is_bo_suffix,
            "has_volume_data": None,
            "zero_volume_bar_count_20d": None,
        }

    window = recent_bars[:20]
    has_vol_col = all("volume" in b and b["volume"] is not None for b in window)
    has_hl_col = all(
        "high" in b and b["high"] is not None and "low" in b and b["low"] is not None
        for b in window
    )

    zero_vol_count: int | None = None
    has_volume_data: bool | None = None
    if has_vol_col:
        zero_vol_count = sum(1 for b in window if _safe_float(b["volume"]) <= 0.0)
        has_volume_data = zero_vol_count < len(window)

    flat_hl = False
    if has_hl_col:
        flat_hl = all(
            abs(_safe_float(b["high"]) - _safe_float(b["low"])) <= 1e-12 for b in window
        )

    is_nav = bool(is_bo_suffix or (flat_hl and has_volume_data is False))
    return {
        "is_nav_instrument": is_nav,
        "has_volume_data": has_volume_data,
        "zero_volume_bar_count_20d": zero_vol_count,
    }


@dataclass(slots=True)
class _FifoLotState:
    raw: dict[str, Any]
    entry_date: date
    created_at: str
    lot_id: str
    remaining: Decimal
    unit_cost: Decimal


class HttpPortfolioBackend:
    """HTTP client adapter delegating portfolio state to ``portfolio-analytics`` API."""

    def __init__(self, base_url: str, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=self.timeout)

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        with self._client() as client:
            resp = client.request(method, path, **kwargs)
        if resp.status_code >= 400:
            detail = resp.text
            try:
                body = resp.json()
                if isinstance(body, dict) and "detail" in body:
                    detail = str(body["detail"])
            except Exception:
                pass
            raise ValueError(f"Portfolio API {method} {path} failed ({resp.status_code}): {detail}")
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def get_position_context(
        self,
        symbol: str,
        portfolio_id: str | None = None,
        include_lots: bool = True,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "symbol": symbol.strip().upper(),
            "include_lots": str(bool(include_lots)).lower(),
        }
        if portfolio_id:
            params["portfolio_id"] = portfolio_id
        data = self._request("GET", "/api/portfolios/position-context", params=params)
        return dict(data) if isinstance(data, dict) else {}

    def get_open_positions(
        self,
        portfolio_id: str | None = None,
        include_lots: bool = False,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"include_lots": str(bool(include_lots)).lower()}
        if portfolio_id:
            params["portfolio_id"] = portfolio_id
        data = self._request("GET", "/api/portfolios/open-positions", params=params)
        if isinstance(data, list):
            return {"positions": data, "count": len(data)}
        if isinstance(data, dict):
            if "positions" not in data and "holdings" in data:
                data["positions"] = data["holdings"]
            return data
        return {"positions": [], "count": 0}

    def get_lot_by_id(self, lot_id: str) -> dict[str, Any] | None:
        try:
            data = self._request("GET", f"/api/lots/{lot_id}")
            if isinstance(data, dict):
                return data
        except ValueError:
            pass

        portfolios = self._request("GET", "/api/portfolios")
        if not isinstance(portfolios, list):
            return None
        for p in portfolios:
            pid = p.get("id")
            if not pid:
                continue
            detail = self._request("GET", f"/api/portfolios/{pid}")
            if isinstance(detail, dict):
                for lot in detail.get("lots", []):
                    if lot.get("id") == lot_id:
                        return dict(lot)
        return None

    def record_exit(
        self,
        symbol: str,
        quantity: float,
        sale_price: float,
        sold_at: str | None = None,
        fees: float = 0.0,
        portfolio_id: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        norm_sym = symbol.strip().upper()
        target_pid = portfolio_id
        if not target_pid:
            open_pos = self.get_open_positions(include_lots=False)
            candidates = [
                p
                for p in open_pos.get("positions", [])
                if str(p.get("symbol", "")).upper() == norm_sym
                and _safe_float(p.get("total_open_quantity") or p.get("quantity")) >= quantity - 1e-4
            ]
            portfolio_ids: set[str] = set()
            for cand in candidates:
                if cand.get("portfolio_id"):
                    portfolio_ids.add(str(cand["portfolio_id"]))
                else:
                    for pf in cand.get("portfolios", []):
                        if isinstance(pf, dict) and pf.get("id"):
                            portfolio_ids.add(str(pf["id"]))
            if len(portfolio_ids) == 1:
                target_pid = next(iter(portfolio_ids))
            elif len(portfolio_ids) > 1:
                raise ValueError(
                    f"Multiple portfolios hold open quantity >= {quantity} for {norm_sym}; specify portfolio_id."
                )
            else:
                portfolios = self._request("GET", "/api/portfolios") or []
                if len(portfolios) == 1:
                    target_pid = portfolios[0]["id"]
                else:
                    raise ValueError(
                        f"No single portfolio found with available open quantity {quantity} for {norm_sym}; specify portfolio_id."
                    )

        ctx_before = self.get_position_context(norm_sym, portfolio_id=target_pid, include_lots=True)
        blended_before = _safe_float(ctx_before.get("blended_cost_basis"))
        open_before = _safe_float(ctx_before.get("total_open_quantity"))

        # Compute exact FIFO realized cost across open lots when available
        lots_before = ctx_before.get("lots") or []
        rem_to_sell = quantity
        fifo_realized_cost = 0.0
        matched_from_lots = 0.0
        for lot_item in lots_before:
            if rem_to_sell <= 1e-9:
                break
            lot_rem = _safe_float(
                lot_item.get("remaining_quantity", lot_item.get("quantity"))
            )
            lot_unit_cost = _safe_float(
                lot_item.get("unit_cost"),
                _safe_float(lot_item.get("entry_price"))
                + (_safe_float(lot_item.get("fees")) / max(_safe_float(lot_item.get("original_quantity", lot_item.get("quantity")), 1.0), 1e-9)),
            )
            take = min(lot_rem, rem_to_sell)
            if take > 0:
                fifo_realized_cost += take * lot_unit_cost
                matched_from_lots += take
                rem_to_sell -= take

        exec_time = _ensure_tz_iso(sold_at)
        payload = {
            "symbol": norm_sym,
            "sold_at": exec_time,
            "quantity": quantity,
            "sale_price": sale_price,
            "fees": fees,
            "note": note.strip(),
        }
        sale_resp = self._request("POST", f"/api/portfolios/{target_pid}/sales", json=payload)
        ctx_after = self.get_position_context(norm_sym, portfolio_id=target_pid, include_lots=False)

        gross_proceeds = quantity * sale_price
        realized_cost = (
            fifo_realized_cost
            if matched_from_lots >= quantity - 1e-4
            else blended_before * quantity
        )
        avg_entry_cost = (realized_cost / quantity) if quantity > 0 else blended_before
        realized_pnl = gross_proceeds - realized_cost - fees
        realized_pnl_pct = (realized_pnl / realized_cost * 100.0) if realized_cost > 0 else 0.0
        remaining_qty = _safe_float(
            ctx_after.get("total_open_quantity"), max(0.0, open_before - quantity)
        )

        return {
            "sale_id": sale_resp.get("id") if isinstance(sale_resp, dict) else None,
            "portfolio_id": target_pid,
            "symbol": norm_sym,
            "sold_at": sale_resp.get("sold_at", exec_time) if isinstance(sale_resp, dict) else exec_time,
            "quantity_sold": round(quantity, 4),
            "sale_price": round(sale_price, 2),
            "fees": round(fees, 2),
            "gross_proceeds": round(gross_proceeds, 2),
            "net_proceeds": round(gross_proceeds - fees, 2),
            "blended_entry_cost": round(avg_entry_cost, 4),
            "realized_pnl": round(realized_pnl, 2),
            "realized_pnl_percent": round(realized_pnl_pct, 2),
            "remaining_open_quantity": round(remaining_qty, 4),
            "status": "recorded",
            "note": note,
        }

    def create_alert(
        self,
        symbol: str,
        trigger_type: str,
        target_value: float,
        action_message: str,
        secondary_value: float | None = None,
        severity: str = "high",
        portfolio_id: str | None = None,
        tags: str = "",
    ) -> dict[str, Any]:
        norm_trigger, norm_severity = _validate_alert_inputs(trigger_type, severity)
        payload = {
            "symbol": symbol.strip().upper(),
            "portfolio_id": portfolio_id,
            "trigger_type": norm_trigger,
            "target_value": target_value,
            "secondary_value": secondary_value,
            "severity": norm_severity,
            "action_message": action_message,
            "tags": tags,
        }
        data = self._request("POST", "/api/alerts", json=payload)
        return dict(data) if isinstance(data, dict) else payload

    def evaluate_alerts(self, symbol: str | None = None) -> dict[str, Any]:
        params = {"symbol": symbol.strip().upper()} if symbol else None
        raw = self._request("POST", "/api/alerts/evaluate", params=params)
        items = raw if isinstance(raw, list) else []
        triggered = [x for x in items if x.get("status") == "triggered"]
        active = [x for x in items if x.get("status") == "active"]
        errors = [x for x in items if x.get("status") == "error"]
        result: dict[str, Any] = {
            "total_evaluated": len(items),
            "triggered_count": len(triggered),
            "triggered_alerts": triggered,
            "active_alerts": active,
        }
        if errors:
            result["error_alerts"] = errors
        return result

    def record_feedback(
        self,
        category: str,
        title: str,
        description: str,
        source: str = "model_finding",
        endpoint: str = "",
        priority: str = "medium",
        tags: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        norm_cat = category.lower().strip()
        if norm_cat not in VALID_FEEDBACK_CATEGORIES:
            norm_cat = "other"
        norm_prio = priority.lower().strip()
        if norm_prio not in VALID_FEEDBACK_PRIORITIES:
            norm_prio = "medium"
        if not title.strip():
            raise ValueError("title must not be empty")
        if not description.strip():
            raise ValueError("description must not be empty")

        payload = {
            "category": norm_cat,
            "title": title.strip()[:200],
            "description": description.strip()[:5000],
            "source": source.strip()[:100] or "model_finding",
            "endpoint": endpoint.strip()[:200],
            "priority": norm_prio,
            "tags": tags.strip()[:300],
            "metadata": metadata or {},
        }
        data = self._request("POST", "/api/feedback", json=payload)
        return dict(data) if isinstance(data, dict) else payload

    def get_feedback_summary(
        self,
        category: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        raw = self._request("GET", "/api/feedback", params={"limit": max(500, limit)})
        items = raw if isinstance(raw, list) else []
        return _build_feedback_summary(items, category=category, status=status, limit=limit)


class SqliteCompatBackend:
    """Standalone SQLite fallback backend when ``PORTFOLIO_API_URL`` is unset."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _existing_tables(conn: sqlite3.Connection) -> set[str]:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        return {str(r["name"]) for r in rows}

    @staticmethod
    def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return {str(r["name"]) for r in rows}

    def _ensure_tables(self, conn: sqlite3.Connection, required: set[str]) -> set[str]:
        """Initialize only missing tables cleanly without mutating existing schemas."""
        existing = self._existing_tables(conn)
        if "feedback" in required and "feedback" not in existing:
            conn.executescript(
                """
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
                CREATE INDEX IF NOT EXISTS idx_feedback_category_status ON feedback(category, status);
                CREATE INDEX IF NOT EXISTS idx_feedback_created_at ON feedback(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_feedback_priority ON feedback(priority);
                """
            )
        if "alerts" in required and "alerts" not in existing:
            conn.executescript(
                """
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
                CREATE INDEX IF NOT EXISTS idx_alerts_symbol_status ON alerts(symbol, status);
                CREATE INDEX IF NOT EXISTS idx_alerts_created_at ON alerts(created_at DESC);
                """
            )
        if required.intersection({"portfolios", "lots", "sales"}) and not existing.intersection(
            {"portfolios", "lots", "sales"}
        ):
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS portfolios (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    benchmark_symbol TEXT NOT NULL DEFAULT '^NSEI',
                    currency TEXT NOT NULL DEFAULT 'INR' CHECK(length(currency) = 3),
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
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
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
                """
            )
        return self._existing_tables(conn)

    def _latest_market_snapshot(
        self, conn: sqlite3.Connection, existing: set[str], symbol: str
    ) -> dict[str, Any]:
        norm_sym = symbol.strip().upper()
        if "market_bars" not in existing:
            flags = _compute_nav_and_volume_flags(norm_sym, [])
            return {
                "price": None,
                "date": None,
                "source": None,
                "interval": "1d",
                "adjusted": True,
                "fetched_at": None,
                "is_stale": True,
                **flags,
            }

        cols = self._table_columns(conn, "market_bars")
        select_cols = [c for c in ("date", "open", "high", "low", "close", "volume", "source", "fetched_at") if c in cols]
        if "close" not in select_cols or "date" not in select_cols:
            flags = _compute_nav_and_volume_flags(norm_sym, [])
            return {
                "price": None,
                "date": None,
                "source": None,
                "interval": "1d",
                "adjusted": True,
                "fetched_at": None,
                "is_stale": True,
                **flags,
            }

        where = ["symbol = ?"]
        params: list[Any] = [norm_sym]
        if "interval" in cols:
            where.append("interval = ?")
            params.append("1d")
        if "adjusted" in cols:
            where.append("adjusted = ?")
            params.append(1)

        sql = (
            f"SELECT {', '.join(select_cols)} FROM market_bars "
            f"WHERE {' AND '.join(where)} ORDER BY date DESC LIMIT 20"
        )
        rows = [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]
        flags = _compute_nav_and_volume_flags(norm_sym, rows)
        if not rows:
            return {
                "price": None,
                "date": None,
                "source": None,
                "interval": "1d",
                "adjusted": True,
                "fetched_at": None,
                "is_stale": True,
                **flags,
            }

        latest = rows[0]
        latest_date_str = str(latest["date"])
        try:
            latest_dt = _parse_date(latest_date_str)
            is_stale = (date.today() - latest_dt).days > 4
        except Exception:
            is_stale = True

        return {
            "price": float(latest["close"]),
            "date": latest_date_str,
            "source": latest.get("source"),
            "interval": "1d",
            "adjusted": True,
            "fetched_at": latest.get("fetched_at"),
            "is_stale": is_stale,
            **flags,
        }

    def _run_per_portfolio_fifo(
        self,
        conn: sqlite3.Connection,
        *,
        portfolio_id: str | None = None,
        symbol: str | None = None,
    ) -> tuple[
        dict[tuple[str, str], list[_FifoLotState]],
        dict[tuple[str, str], list[dict[str, Any]]],
        dict[tuple[str, str], list[dict[str, Any]]],
        dict[str, dict[str, Any]],
    ]:
        p_query = "SELECT id, name, currency FROM portfolios"
        p_params: list[Any] = []
        if portfolio_id:
            p_query += " WHERE id = ?"
            p_params.append(portfolio_id)
        p_rows = conn.execute(p_query, tuple(p_params)).fetchall()
        portfolio_meta = {
            str(r["id"]): {"id": str(r["id"]), "name": str(r["name"]), "currency": str(r["currency"])}
            for r in p_rows
        }
        if not portfolio_meta:
            return {}, {}, {}, {}

        lot_cols = self._table_columns(conn, "lots")
        sale_cols = self._table_columns(conn, "sales")
        norm_sym = symbol.strip().upper() if symbol else None

        lots_by_key: dict[tuple[str, str], list[_FifoLotState]] = defaultdict(list)
        raw_lots_by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        raw_sales_by_key: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

        for p_id, p_info in portfolio_meta.items():
            l_sql = "SELECT * FROM lots WHERE portfolio_id = ?"
            l_params: list[Any] = [p_id]
            if norm_sym:
                l_sql += " AND UPPER(symbol) = ?"
                l_params.append(norm_sym)
            l_rows = conn.execute(l_sql, tuple(l_params)).fetchall()

            parsed_lots: list[_FifoLotState] = []
            for r in l_rows:
                r_dict = dict(r)
                sym = str(r_dict["symbol"]).strip().upper()
                qty = Decimal(str(r_dict["quantity"]))
                price = Decimal(str(r_dict["entry_price"]))
                fees = Decimal(str(r_dict.get("fees", "0") or "0"))
                unit_cost = price + (fees / qty if qty > _EPSILON else Decimal("0"))
                entry_dt = _parse_date(str(r_dict["entry_date"]))
                created_at = str(r_dict.get("created_at") or "") if "created_at" in lot_cols else ""
                asset_name = str(r_dict.get("asset_name") or "") if "asset_name" in lot_cols else ""
                lot_obj = {
                    "id": str(r_dict["id"]),
                    "portfolio_id": p_id,
                    "portfolio_name": p_info["name"],
                    "symbol": sym,
                    "entry_date": entry_dt.isoformat(),
                    "quantity": float(qty),
                    "entry_price": float(price),
                    "fees": float(fees),
                    "unit_cost": float(unit_cost),
                    "note": str(r_dict.get("note") or ""),
                    "asset_name": asset_name,
                }
                state = _FifoLotState(
                    raw=lot_obj,
                    entry_date=entry_dt,
                    created_at=created_at,
                    lot_id=str(r_dict["id"]),
                    remaining=qty,
                    unit_cost=unit_cost,
                )
                parsed_lots.append(state)

            parsed_lots.sort(key=lambda item: (item.entry_date, item.created_at, item.lot_id))
            for st in parsed_lots:
                key = (p_id, st.raw["symbol"])
                lots_by_key[key].append(st)
                raw_lots_by_key[key].append(st.raw)

            s_sql = "SELECT * FROM sales WHERE portfolio_id = ?"
            s_params: list[Any] = [p_id]
            if norm_sym:
                s_sql += " AND UPPER(symbol) = ?"
                s_params.append(norm_sym)
            s_rows = conn.execute(s_sql, tuple(s_params)).fetchall()

            parsed_sales: list[tuple[str, str, str, dict[str, Any]]] = []
            for r in s_rows:
                r_dict = dict(r)
                sym = str(r_dict["symbol"]).strip().upper()
                sold_at_str = str(r_dict["sold_at"])
                created_at = str(r_dict.get("created_at") or sold_at_str) if "created_at" in sale_cols else sold_at_str
                s_obj = {
                    "id": str(r_dict["id"]),
                    "portfolio_id": p_id,
                    "portfolio_name": p_info["name"],
                    "symbol": sym,
                    "sold_at": sold_at_str,
                    "quantity": float(Decimal(str(r_dict["quantity"]))),
                    "sale_price": float(Decimal(str(r_dict["sale_price"]))),
                    "fees": float(Decimal(str(r_dict.get("fees", "0") or "0"))),
                    "note": str(r_dict.get("note") or ""),
                }
                parsed_sales.append((sold_at_str, created_at, str(r_dict["id"]), s_obj))

            parsed_sales.sort(key=lambda item: (item[0], item[1], item[2]))
            for sold_at_str, _, _, s_obj in parsed_sales:
                key = (p_id, s_obj["symbol"])
                raw_sales_by_key[key].append(s_obj)
                sale_date = _parse_date(sold_at_str)
                rem_to_match = Decimal(str(s_obj["quantity"]))
                for st in lots_by_key.get(key, []):
                    if st.entry_date > sale_date or rem_to_match <= _EPSILON:
                        continue
                    matched = min(st.remaining, rem_to_match)
                    st.remaining -= matched
                    rem_to_match -= matched

        return lots_by_key, raw_lots_by_key, raw_sales_by_key, portfolio_meta

    def get_position_context(
        self,
        symbol: str,
        portfolio_id: str | None = None,
        include_lots: bool = True,
    ) -> dict[str, Any]:
        norm_sym = symbol.strip().upper()
        today = date.today()
        with self._connect() as conn:
            existing = self._ensure_tables(conn, {"portfolios", "lots", "sales"})
            lots_by_key, raw_lots_by_key, raw_sales_by_key, p_meta = self._run_per_portfolio_fifo(
                conn, portfolio_id=portfolio_id, symbol=norm_sym
            )
            market_snap = self._latest_market_snapshot(conn, existing, norm_sym)

        open_lot_entries: list[dict[str, Any]] = []
        matching_lots: list[dict[str, Any]] = []
        matching_sales: list[dict[str, Any]] = []
        portfolios_found: list[dict[str, Any]] = []
        rem_qty_dec = Decimal("0")
        total_cost_dec = Decimal("0")
        asset_name = ""

        for (p_id, sym), lot_states in lots_by_key.items():
            if sym != norm_sym:
                continue
            matching_lots.extend(raw_lots_by_key.get((p_id, sym), []))
            matching_sales.extend(raw_sales_by_key.get((p_id, sym), []))
            if p_id in p_meta:
                portfolios_found.append(p_meta[p_id])
            for st in lot_states:
                if not asset_name and st.raw.get("asset_name"):
                    asset_name = str(st.raw["asset_name"])
                if st.remaining > _EPSILON:
                    rem_qty_dec += st.remaining
                    total_cost_dec += st.remaining * st.unit_cost
                    holding_days = max(0, (today - st.entry_date).days)
                    open_lot_entries.append({
                        **st.raw,
                        "remaining_quantity": round(float(st.remaining), 4),
                        "holding_days": holding_days,
                        "tax_holding_window": "gte_365d" if holding_days >= 365 else "lt_365d",
                    })

        rem_qty = float(rem_qty_dec)
        total_cost = float(total_cost_dec)
        blended_cost = (total_cost / rem_qty) if rem_qty > 0 else 0.0

        cur_price = market_snap["price"]
        if cur_price is not None:
            cur_val: float | None = rem_qty * cur_price
            unrealized_pnl: float | None = cur_val - total_cost
            unrealized_pct: float | None = (
                ((cur_val - total_cost) / total_cost) * 100.0 if total_cost > 0 else 0.0
            )
            breakeven_required_pct: float | None = (
                ((blended_cost / cur_price) - 1.0) * 100.0
                if rem_qty > 0 and cur_price > 0
                else None
            )
        else:
            cur_val = None
            unrealized_pnl = None
            unrealized_pct = None
            breakeven_required_pct = None

        max_holding_days = max((e["holding_days"] for e in open_lot_entries), default=None)
        min_holding_days = min((e["holding_days"] for e in open_lot_entries), default=None)
        weighted_holding_days = (
            sum(e["holding_days"] * e["remaining_quantity"] for e in open_lot_entries) / rem_qty
            if rem_qty > 0 and open_lot_entries
            else None
        )
        lt_365_qty = sum(
            e["remaining_quantity"] for e in open_lot_entries if e["holding_days"] < 365
        )
        gte_365_qty = sum(
            e["remaining_quantity"] for e in open_lot_entries if e["holding_days"] >= 365
        )
        if lt_365_qty > 1e-9 and gte_365_qty > 1e-9:
            pos_tax_window: str | None = "mixed"
        elif gte_365_qty > 1e-9:
            pos_tax_window = "gte_365d"
        elif lt_365_qty > 1e-9:
            pos_tax_window = "lt_365d"
        else:
            pos_tax_window = None

        earliest_entry = min((e["entry_date"] for e in open_lot_entries), default=None)
        theses = [
            str(e["note"]) for e in open_lot_entries if str(e.get("note", "")).strip()
        ]

        result: dict[str, Any] = {
            "symbol": norm_sym,
            "asset_name": asset_name or norm_sym,
            "portfolio_id": portfolios_found[0]["id"] if len(portfolios_found) == 1 else None,
            "total_open_quantity": round(rem_qty, 4),
            "blended_cost_basis": round(blended_cost, 4),
            "total_invested_cost": round(total_cost, 2),
            "current_market_price": round(cur_price, 4) if cur_price is not None else None,
            "latest_price_date": market_snap["date"],
            "price_as_of_timestamp": market_snap["date"],
            "price_source": market_snap["source"],
            "fetched_at": market_snap["fetched_at"],
            "interval": market_snap["interval"],
            "adjusted": market_snap["adjusted"],
            "is_stale": market_snap["is_stale"],
            "market_data_error": (
                None if cur_price is not None else f"No market bars available for {norm_sym}"
            ),
            "is_nav_instrument": market_snap["is_nav_instrument"],
            "has_volume_data": market_snap["has_volume_data"],
            "zero_volume_bar_count_20d": market_snap["zero_volume_bar_count_20d"],
            "current_market_value": round(cur_val, 2) if cur_val is not None else None,
            "unrealized_pnl": round(unrealized_pnl, 2) if unrealized_pnl is not None else None,
            "unrealized_pnl_percent": round(unrealized_pct, 2) if unrealized_pct is not None else None,
            "breakeven_required_pct": round(breakeven_required_pct, 2)
            if breakeven_required_pct is not None
            else None,
            "holding_days": max_holding_days,
            "holding_days_min": min_holding_days,
            "holding_days_max": max_holding_days,
            "weighted_holding_days": round(weighted_holding_days, 1)
            if weighted_holding_days is not None
            else None,
            "earliest_entry_date": earliest_entry,
            "tax_holding_window": pos_tax_window,
            "tax_holding_summary": {
                "lt_365d_quantity": round(lt_365_qty, 4),
                "gte_365d_quantity": round(gte_365_qty, 4),
            },
            "lot_summaries": {
                "open_lot_count": len(open_lot_entries),
                "total_lot_count": len(matching_lots),
                "sale_count": len(matching_sales),
                "earliest_entry_date": earliest_entry,
                "holding_days_min": min_holding_days,
                "holding_days_max": max_holding_days,
                "lt_365d_quantity": round(lt_365_qty, 4),
                "gte_365d_quantity": round(gte_365_qty, 4),
            },
            "portfolios": portfolios_found,
            "lots": open_lot_entries if include_lots else [],
            "sales": matching_sales if include_lots else [],
            "stated_theses": theses,
        }
        return result

    def get_open_positions(
        self,
        portfolio_id: str | None = None,
        include_lots: bool = False,
    ) -> dict[str, Any]:
        today = date.today()
        with self._connect() as conn:
            existing = self._ensure_tables(conn, {"portfolios", "lots", "sales"})
            lots_by_key, _, _, p_meta = self._run_per_portfolio_fifo(
                conn, portfolio_id=portfolio_id, symbol=None
            )
            positions: list[dict[str, Any]] = []
            active_portfolios: dict[str, dict[str, Any]] = {}
            for (p_id, sym), lot_states in sorted(lots_by_key.items()):
                open_states = [st for st in lot_states if st.remaining > _EPSILON]
                if not open_states:
                    continue
                if p_id in p_meta:
                    active_portfolios[p_id] = p_meta[p_id]
                rem_qty_dec = sum((st.remaining for st in open_states), Decimal("0"))
                total_cost_dec = sum((st.remaining * st.unit_cost for st in open_states), Decimal("0"))
                rem_qty = float(rem_qty_dec)
                total_cost = float(total_cost_dec)
                blended_cost = total_cost / rem_qty if rem_qty > 0 else 0.0
                market_snap = self._latest_market_snapshot(conn, existing, sym)
                cur_price = market_snap["price"]
                if cur_price is not None:
                    cur_val: float | None = rem_qty * cur_price
                    unrealized_pnl: float | None = cur_val - total_cost
                    unrealized_pct: float | None = (
                        ((cur_val - total_cost) / total_cost) * 100.0 if total_cost > 0 else 0.0
                    )
                    breakeven_pct: float | None = (
                        ((blended_cost / cur_price) - 1.0) * 100.0 if cur_price > 0 else None
                    )
                else:
                    cur_val = None
                    unrealized_pnl = None
                    unrealized_pct = None
                    breakeven_pct = None
                holding_days_list = [max(0, (today - st.entry_date).days) for st in open_states]
                max_hold = max(holding_days_list)
                min_hold = min(holding_days_list)
                weighted_hold = sum(
                    hd * float(st.remaining) for hd, st in zip(holding_days_list, open_states)
                ) / rem_qty
                lt_365_qty = sum(
                    float(st.remaining) for st, hd in zip(open_states, holding_days_list) if hd < 365
                )
                gte_365_qty = sum(
                    float(st.remaining) for st, hd in zip(open_states, holding_days_list) if hd >= 365
                )
                if lt_365_qty > 1e-9 and gte_365_qty > 1e-9:
                    pos_tax_window = "mixed"
                elif gte_365_qty > 1e-9:
                    pos_tax_window = "gte_365d"
                else:
                    pos_tax_window = "lt_365d"
                asset_name = next(
                    (str(st.raw["asset_name"]) for st in open_states if st.raw.get("asset_name")),
                    sym,
                )
                earliest_entry = min(st.entry_date.isoformat() for st in open_states)
                entry: dict[str, Any] = {
                    "portfolio_id": p_id,
                    "portfolio_name": p_meta.get(p_id, {}).get("name", p_id),
                    "currency": p_meta.get(p_id, {}).get("currency", "INR"),
                    "symbol": sym,
                    "asset_name": asset_name,
                    "total_open_quantity": round(rem_qty, 4),
                    "blended_cost_basis": round(blended_cost, 4),
                    "total_invested_cost": round(total_cost, 2),
                    "current_market_price": round(cur_price, 4) if cur_price is not None else None,
                    "latest_price_date": market_snap["date"],
                    "price_as_of_timestamp": market_snap["date"],
                    "price_source": market_snap["source"],
                    "fetched_at": market_snap["fetched_at"],
                    "adjusted": market_snap["adjusted"],
                    "is_stale": market_snap["is_stale"],
                    "is_nav_instrument": market_snap["is_nav_instrument"],
                    "has_volume_data": market_snap["has_volume_data"],
                    "zero_volume_bar_count_20d": market_snap["zero_volume_bar_count_20d"],
                    "current_market_value": round(cur_val, 2) if cur_val is not None else None,
                    "unrealized_pnl": round(unrealized_pnl, 2) if unrealized_pnl is not None else None,
                    "unrealized_pnl_percent": round(unrealized_pct, 2) if unrealized_pct is not None else None,
                    "breakeven_required_pct": round(breakeven_pct, 2) if breakeven_pct is not None else None,
                    "holding_days": max_hold,
                    "holding_days_min": min_hold,
                    "holding_days_max": max_hold,
                    "weighted_holding_days": round(weighted_hold, 1),
                    "earliest_entry_date": earliest_entry,
                    "tax_holding_window": pos_tax_window,
                    "open_lot_count": len(open_states),
                    "stated_theses": [
                        str(st.raw["note"]) for st in open_states if str(st.raw.get("note", "")).strip()
                    ],
                }
                if include_lots:
                    entry["lots"] = [
                        {
                            **st.raw,
                            "remaining_quantity": round(float(st.remaining), 4),
                            "holding_days": hd,
                            "tax_holding_window": "gte_365d" if hd >= 365 else "lt_365d",
                        }
                        for st, hd in zip(open_states, holding_days_list)
                    ]
                positions.append(entry)

        total_invested = sum(float(p["total_invested_cost"]) for p in positions)
        valued = [p for p in positions if p["current_market_value"] is not None]
        total_mkt_val = sum(float(p["current_market_value"]) for p in valued)
        valued_cost = sum(float(p["total_invested_cost"]) for p in valued)
        total_pnl = total_mkt_val - valued_cost
        total_pnl_pct = (total_pnl / valued_cost) * 100.0 if valued_cost > 1e-9 else None

        return {
            "portfolio_id": portfolio_id,
            "portfolios": list(active_portfolios.values()),
            "open_position_count": len(positions),
            "count": len(positions),
            "total_invested_cost": round(total_invested, 2),
            "total_market_value": round(total_mkt_val, 2),
            "total_unrealized_pnl": round(total_pnl, 2),
            "total_unrealized_pnl_percent": round(total_pnl_pct, 2) if total_pnl_pct is not None else None,
            "positions": positions,
        }

    def get_lot_by_id(self, lot_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            existing = self._ensure_tables(conn, {"portfolios", "lots"})
            if "lots" not in existing:
                return None
            row = conn.execute("SELECT * FROM lots WHERE id = ?", (lot_id,)).fetchone()
        if not row:
            return None
        return dict(row)

    def record_exit(
        self,
        symbol: str,
        quantity: float,
        sale_price: float,
        sold_at: str | None = None,
        fees: float = 0.0,
        portfolio_id: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        if quantity <= 0:
            raise ValueError("quantity must be greater than zero")
        if sale_price <= 0:
            raise ValueError("sale_price must be greater than zero")
        if fees < 0:
            raise ValueError("fees must not be negative")

        norm_sym = symbol.strip().upper()
        exec_time = _ensure_tz_iso(sold_at)
        now_iso = _utc_now_iso()
        sale_id = str(uuid4())
        qty_dec = Decimal(str(quantity))

        with self._connect() as conn:
            self._ensure_tables(conn, {"portfolios", "lots", "sales"})
            lots_by_key, _, _, p_meta = self._run_per_portfolio_fifo(
                conn, portfolio_id=portfolio_id, symbol=norm_sym
            )

            target_pid = portfolio_id
            if not target_pid:
                eligible: list[tuple[str, Decimal]] = []
                for (p_id, sym), states in lots_by_key.items():
                    if sym != norm_sym:
                        continue
                    avail = sum((st.remaining for st in states), Decimal("0"))
                    if avail + Decimal("1e-4") >= qty_dec:
                        eligible.append((p_id, avail))
                if len(eligible) == 1:
                    target_pid = eligible[0][0]
                elif len(eligible) > 1:
                    raise ValueError(
                        f"Multiple portfolios hold open quantity >= {quantity} for {norm_sym}; specify portfolio_id."
                    )
                else:
                    total_avail = sum(
                        sum((st.remaining for st in states), Decimal("0"))
                        for (p_id, sym), states in lots_by_key.items()
                        if sym == norm_sym
                    )
                    raise ValueError(
                        f"Requested sale quantity {quantity} exceeds available open quantity {float(total_avail)} for {norm_sym}."
                    )

            if target_pid not in p_meta:
                raise ValueError(f"Portfolio {target_pid} was not found.")

            states = lots_by_key.get((target_pid, norm_sym), [])
            sale_date = _parse_date(exec_time)
            eligible_states = [st for st in states if st.entry_date <= sale_date and st.remaining > _EPSILON]
            available_qty = sum((st.remaining for st in eligible_states), Decimal("0"))
            if qty_dec > available_qty + Decimal("1e-4"):
                raise ValueError(
                    f"Requested sale quantity {quantity} exceeds available open quantity {float(available_qty)} for {norm_sym}."
                )

            to_sell = qty_dec
            realized_cost = Decimal("0")
            for st in eligible_states:
                if to_sell <= _EPSILON:
                    break
                take = min(st.remaining, to_sell)
                realized_cost += take * st.unit_cost
                to_sell -= take

            conn.execute(
                """INSERT INTO sales
                (id, portfolio_id, symbol, sold_at, quantity, sale_price, fees, note, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    sale_id,
                    target_pid,
                    norm_sym,
                    exec_time,
                    str(quantity),
                    str(sale_price),
                    str(fees),
                    note.strip(),
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()

        gross_proceeds = Decimal(str(quantity)) * Decimal(str(sale_price))
        fees_dec = Decimal(str(fees))
        net_proceeds = gross_proceeds - fees_dec
        avg_entry_cost = float(realized_cost / qty_dec) if qty_dec > _EPSILON else 0.0
        realized_pnl = float(net_proceeds - realized_cost)
        realized_pnl_pct = (
            (realized_pnl / float(realized_cost) * 100.0) if realized_cost > _EPSILON else 0.0
        )
        remaining_open_qty = max(0.0, float(available_qty - qty_dec))

        return {
            "sale_id": sale_id,
            "portfolio_id": target_pid,
            "symbol": norm_sym,
            "sold_at": exec_time,
            "quantity_sold": round(quantity, 4),
            "sale_price": round(sale_price, 2),
            "fees": round(fees, 2),
            "gross_proceeds": round(float(gross_proceeds), 2),
            "net_proceeds": round(float(net_proceeds), 2),
            "blended_entry_cost": round(avg_entry_cost, 4),
            "realized_pnl": round(realized_pnl, 2),
            "realized_pnl_percent": round(realized_pnl_pct, 2),
            "remaining_open_quantity": round(remaining_open_qty, 4),
            "status": "recorded",
            "note": note,
        }

    def create_alert(
        self,
        symbol: str,
        trigger_type: str,
        target_value: float,
        action_message: str,
        secondary_value: float | None = None,
        severity: str = "high",
        portfolio_id: str | None = None,
        tags: str = "",
    ) -> dict[str, Any]:
        norm_trigger, norm_severity = _validate_alert_inputs(trigger_type, severity)
        norm_sym = symbol.strip().upper()
        alert_id = str(uuid4())
        now = _utc_now_iso()
        with self._connect() as conn:
            self._ensure_tables(conn, {"alerts"})
            conn.execute(
                """INSERT INTO alerts
                (id, symbol, portfolio_id, trigger_type, target_value, secondary_value,
                 severity, action_message, status, tags, created_at, updated_at,
                 triggered_at, last_checked_at, last_evaluated_price, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, NULL, NULL, NULL, '{}')""",
                (
                    alert_id,
                    norm_sym,
                    portfolio_id,
                    norm_trigger,
                    target_value,
                    secondary_value,
                    norm_severity,
                    action_message,
                    tags,
                    now,
                    now,
                ),
            )
            conn.commit()

        return {
            "id": alert_id,
            "symbol": norm_sym,
            "portfolio_id": portfolio_id,
            "trigger_type": norm_trigger,
            "target_value": target_value,
            "secondary_value": secondary_value,
            "severity": norm_severity,
            "action_message": action_message,
            "status": "active",
            "created_at": now,
        }

    def evaluate_alerts(self, symbol: str | None = None) -> dict[str, Any]:
        with self._connect() as conn:
            existing = self._ensure_tables(conn, {"alerts"})
            query = "SELECT * FROM alerts WHERE status = 'active'"
            params: list[Any] = []
            if symbol:
                query += " AND symbol = ?"
                params.append(symbol.strip().upper())
            rows = conn.execute(query, tuple(params)).fetchall()

            triggered_alerts: list[dict[str, Any]] = []
            active_alerts: list[dict[str, Any]] = []
            now = _utc_now_iso()

            has_bars_table = "market_bars" in existing
            bar_cols = self._table_columns(conn, "market_bars") if has_bars_table else set()

            for r in rows:
                sym = str(r["symbol"]).strip().upper()
                target_val = float(r["target_value"])
                trig_type = str(r["trigger_type"]).strip().lower()
                sec_val = float(r["secondary_value"]) if r["secondary_value"] is not None else 0.0
                try:
                    meta = json.loads(r["metadata"]) if r["metadata"] else {}
                except Exception:
                    meta = {}

                recent_rows: list[sqlite3.Row] = []
                if has_bars_table and "close" in bar_cols:
                    where = ["symbol = ?"]
                    b_params: list[Any] = [sym]
                    if "interval" in bar_cols:
                        where.append("interval = ?")
                        b_params.append("1d")
                    if "adjusted" in bar_cols:
                        where.append("adjusted = ?")
                        b_params.append(1)
                    sel_vol = ", volume" if "volume" in bar_cols else ""
                    recent_rows = conn.execute(
                        f"SELECT date, close{sel_vol} FROM market_bars WHERE {' AND '.join(where)} ORDER BY date DESC LIMIT 25",
                        tuple(b_params),
                    ).fetchall()

                if not recent_rows:
                    active_alerts.append({
                        "id": r["id"],
                        "symbol": sym,
                        "status": "active",
                        "current_price": None,
                        "target_value": target_val,
                    })
                    continue

                cur_price = float(recent_rows[0]["close"])
                is_trig = False

                if trig_type == "price_above" and cur_price >= target_val:
                    is_trig = True
                elif trig_type == "price_below" and cur_price <= target_val:
                    is_trig = True
                elif trig_type == "trailing_stop":
                    prev_peak = _safe_float(meta.get("peak_price"), cur_price)
                    peak = max(prev_peak, cur_price)
                    meta["peak_price"] = peak
                    if sec_val > 0:
                        stop_level = peak * (1.0 - sec_val / 100.0)
                        is_trig = cur_price <= stop_level
                    else:
                        is_trig = cur_price <= target_val
                elif trig_type == "atr_band" and abs(cur_price - target_val) <= sec_val:
                    is_trig = True
                elif trig_type == "consecutive_breaches":
                    req_bars = max(1, int(sec_val or 2))
                    if len(recent_rows) >= req_bars:
                        closes = [float(x["close"]) for x in recent_rows[:req_bars]]
                        direction = str(meta.get("direction", "above")).lower()
                        if direction == "below":
                            is_trig = all(c <= target_val for c in closes)
                        else:
                            is_trig = all(c >= target_val for c in closes)
                elif trig_type == "volume_spike" and "volume" in bar_cols and len(recent_rows) >= 2:
                    vols = [float(x["volume"]) for x in recent_rows[:21]]
                    latest_vol = vols[0]
                    baseline_vols = vols[1:]
                    baseline_mean = sum(baseline_vols) / len(baseline_vols) if baseline_vols else 0.0
                    if baseline_mean > 0 and latest_vol / baseline_mean >= target_val:
                        is_trig = True

                meta_str = json.dumps(meta)
                if is_trig:
                    conn.execute(
                        """UPDATE alerts SET
                            status = 'triggered',
                            triggered_at = ?,
                            last_checked_at = ?,
                            last_evaluated_price = ?,
                            metadata = ?,
                            updated_at = ?
                        WHERE id = ?""",
                        (now, now, cur_price, meta_str, now, r["id"]),
                    )
                    triggered_alerts.append({
                        "id": r["id"],
                        "symbol": sym,
                        "status": "triggered",
                        "trigger_type": trig_type,
                        "target_value": target_val,
                        "current_price": cur_price,
                        "severity": r["severity"],
                        "action_message": r["action_message"],
                    })
                else:
                    conn.execute(
                        """UPDATE alerts SET
                            last_checked_at = ?,
                            last_evaluated_price = ?,
                            metadata = ?,
                            updated_at = ?
                        WHERE id = ?""",
                        (now, cur_price, meta_str, now, r["id"]),
                    )
                    active_alerts.append({
                        "id": r["id"],
                        "symbol": sym,
                        "status": "active",
                        "trigger_type": trig_type,
                        "target_value": target_val,
                        "current_price": cur_price,
                        "distance_points": round(cur_price - target_val, 2),
                    })

            conn.commit()

        return {
            "total_evaluated": len(rows),
            "triggered_count": len(triggered_alerts),
            "triggered_alerts": triggered_alerts,
            "active_alerts": active_alerts,
        }

    def record_feedback(
        self,
        category: str,
        title: str,
        description: str,
        source: str = "model_finding",
        endpoint: str = "",
        priority: str = "medium",
        tags: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        norm_category = category.lower().strip()
        if norm_category not in VALID_FEEDBACK_CATEGORIES:
            norm_category = "other"
        norm_priority = priority.lower().strip()
        if norm_priority not in VALID_FEEDBACK_PRIORITIES:
            norm_priority = "medium"
        if not title.strip():
            raise ValueError("title must not be empty")
        if not description.strip():
            raise ValueError("description must not be empty")

        feedback_id = str(uuid4())
        now = _utc_now_iso()
        metadata_dict = metadata or {}
        metadata_str = json.dumps(metadata_dict)

        with self._connect() as conn:
            self._ensure_tables(conn, {"feedback"})
            conn.execute(
                """INSERT INTO feedback
                (id, category, title, description, source, endpoint, priority,
                 status, tags, resolution_note, metadata, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    feedback_id,
                    norm_category,
                    title.strip()[:200],
                    description.strip()[:5000],
                    source.strip()[:100] or "model_finding",
                    endpoint.strip()[:200],
                    norm_priority,
                    "open",
                    tags.strip()[:300],
                    "",
                    metadata_str,
                    now,
                    now,
                ),
            )
            conn.commit()

        return {
            "id": feedback_id,
            "category": norm_category,
            "title": title.strip()[:200],
            "description": description.strip()[:5000],
            "source": source.strip()[:100] or "model_finding",
            "endpoint": endpoint.strip()[:200],
            "priority": norm_priority,
            "status": "open",
            "tags": tags.strip()[:300],
            "resolution_note": "",
            "metadata": metadata_dict,
            "created_at": now,
            "updated_at": now,
        }

    def get_feedback_summary(
        self,
        category: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            self._ensure_tables(conn, {"feedback"})
            rows = conn.execute("SELECT * FROM feedback ORDER BY created_at DESC").fetchall()

        all_items: list[dict[str, Any]] = []
        for r in rows:
            try:
                meta = json.loads(r["metadata"]) if r["metadata"] else {}
            except Exception:
                meta = {}
            all_items.append({
                "id": r["id"],
                "category": r["category"],
                "title": r["title"],
                "description": r["description"],
                "source": r["source"],
                "endpoint": r["endpoint"],
                "priority": r["priority"],
                "status": r["status"],
                "tags": r["tags"],
                "resolution_note": r["resolution_note"],
                "metadata": meta,
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            })

        return _build_feedback_summary(all_items, category=category, status=status, limit=limit)
