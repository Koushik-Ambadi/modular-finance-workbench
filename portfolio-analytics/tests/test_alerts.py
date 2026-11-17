from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from quant_portfolio_analytics.api import create_app
from quant_portfolio_analytics.config import Settings
from quant_portfolio_analytics.domain import (
    AlertCreate,
    AlertUpdate,
    LotCreate,
    PortfolioCreate,
)
from quant_portfolio_analytics.storage import (
    AlertRepository,
    Database,
    LotRepository,
    PortfolioRepository,
)


def test_alert_repository_lifecycle(tmp_path: Path) -> None:
    db = Database(tmp_path / "alerts_test.sqlite3")
    db.initialize()
    repo = AlertRepository(db)

    # 1. Create alert
    alert = repo.create(
        AlertCreate(
            symbol="BANKBEES.NS",
            trigger_type="price_above",
            target_value=640.0,
            secondary_value=5.0,
            severity="high",
            action_message="Book 50% partial profit on 640 resistance test",
            tags="exit, profit, bankbees",
        )
    )
    assert alert.id
    assert alert.symbol == "BANKBEES.NS"
    assert alert.status == "active"
    assert alert.target_value == 640.0

    # 2. Get by ID
    fetched = repo.get(alert.id)
    assert fetched is not None
    assert fetched.action_message == alert.action_message

    # 3. List alerts
    items = repo.list(symbol="BANKBEES.NS", status="active")
    assert len(items) == 1

    # 4. Update alert
    updated = repo.update(
        alert.id,
        AlertUpdate(
            action_message="Updated: book 60% partial profit",
            severity="critical",
        ),
    )
    assert updated is not None
    assert updated.action_message == "Updated: book 60% partial profit"
    assert updated.severity == "critical"

    # 5. Trigger alert
    triggered = repo.trigger(alert.id, current_price=641.5)
    assert triggered is not None
    assert triggered.status == "triggered"
    assert triggered.last_evaluated_price == 641.5
    assert triggered.triggered_at is not None

    # 6. Delete alert
    deleted = repo.delete(alert.id)
    assert deleted is True
    assert repo.get(alert.id) is None


def test_alerts_and_position_context_api(tmp_path: Path) -> None:
    settings = Settings(database_path=tmp_path / "api_alerts.sqlite3")
    app = create_app(settings, seed_demo=False)

    with TestClient(app) as client:
        # Seed a portfolio with lots
        p_res = client.post(
            "/api/portfolios",
            json={
                "name": "Tactical Swing Portfolio",
                "benchmark_symbol": "^NSEI",
                "currency": "INR",
                "group_name": "Tactical",
            },
        )
        port_id = p_res.json()["id"]

        # Add 2 lots for BANKBEES
        client.post(
            f"/api/portfolios/{port_id}/lots",
            json={
                "symbol": "BANKBEES.NS",
                "asset_name": "Nippon India ETF Bank BeES",
                "entry_date": "2024-01-10",
                "quantity": "50",
                "entry_price": "580.0",
                "fees": "10.0",
                "note": "First buy on support bounce at 580",
            },
        )
        client.post(
            f"/api/portfolios/{port_id}/lots",
            json={
                "symbol": "BANKBEES.NS",
                "asset_name": "Nippon India ETF Bank BeES",
                "entry_date": "2024-02-15",
                "quantity": "50",
                "entry_price": "600.0",
                "fees": "10.0",
                "note": "Pyramiding second entry at 600",
            },
        )

        # 1. Test position context endpoint
        ctx_res = client.get("/api/portfolios/position-context?symbol=BANKBEES.NS")
        assert ctx_res.status_code == 200
        ctx = ctx_res.json()
        assert ctx["symbol"] == "BANKBEES.NS"
        assert ctx["total_open_quantity"] == 100.0
        assert ctx["blended_cost_basis"] == 590.2
        assert len(ctx["lots"]) == 2
        assert len(ctx["stated_theses"]) == 2

        # 2. Test create alert via API
        al_res = client.post(
            "/api/alerts",
            json={
                "symbol": "BANKBEES.NS",
                "portfolio_id": port_id,
                "trigger_type": "price_above",
                "target_value": 640.0,
                "severity": "high",
                "action_message": "Sell 50 units on 640 resistance touch",
                "tags": "bankbees, resistance",
            },
        )
        assert al_res.status_code == 201
        alert_id = al_res.json()["id"]

        # 3. Test list alerts
        list_res = client.get("/api/alerts?symbol=BANKBEES.NS")
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1

        # 4. Test evaluate alerts
        eval_res = client.post("/api/alerts/evaluate")
        assert eval_res.status_code == 200

        # 5. Test patch alert
        patch_res = client.patch(
            f"/api/alerts/{alert_id}",
            json={"status": "acknowledged"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["status"] == "acknowledged"

        # 6. Test delete alert
        del_res = client.delete(f"/api/alerts/{alert_id}")
        assert del_res.status_code == 204
