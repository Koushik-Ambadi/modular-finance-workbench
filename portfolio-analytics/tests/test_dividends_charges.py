import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from quant_portfolio_analytics.api import create_app
from quant_portfolio_analytics.config import Settings
from quant_portfolio_analytics.domain import (
    DividendCreate,
    PortfolioChargeCreate,
    PortfolioCreate,
)
from quant_portfolio_analytics.storage import ChargesRepository, Database, DividendRepository, PortfolioRepository


@pytest.fixture
def test_db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "test.sqlite3")
    db.initialize()
    return db


def test_dividend_repository_lifecycle(test_db: Database) -> None:
    portfolios = PortfolioRepository(test_db)
    portfolio = portfolios.create(PortfolioCreate(name="Dividend Test", currency="INR"))

    dividends = DividendRepository(test_db)
    created = dividends.create(
        portfolio.id,
        DividendCreate(
            symbol="BEL.NS",
            asset_name="Bharat Electronics Ltd",
            isin="INE263A01024",
            ex_date=date(2024, 3, 22),
            shares=Decimal("38"),
            dividend_per_share=Decimal("0.70"),
            net_amount=Decimal("26.60"),
            tax_deducted=Decimal("0"),
            note="Interim Dividend",
        ),
    )

    assert created.id is not None
    assert created.symbol == "BEL.NS"
    assert created.net_amount == Decimal("26.60")
    assert created.shares == Decimal("38")

    listed = dividends.list_for_portfolio(portfolio.id)
    assert len(listed) == 1
    assert listed[0].id == created.id

    fetched = dividends.get(created.id)
    assert fetched is not None
    assert fetched.symbol == "BEL.NS"

    assert dividends.delete(created.id) is True
    assert dividends.get(created.id) is None
    assert len(dividends.list_for_portfolio(portfolio.id)) == 0


def test_charges_repository_lifecycle(test_db: Database) -> None:
    portfolios = PortfolioRepository(test_db)
    portfolio = portfolios.create(PortfolioCreate(name="Charges Test", currency="INR"))

    charges = ChargesRepository(test_db)
    created = charges.create(
        portfolio.id,
        PortfolioChargeCreate(
            category="Brokerage",
            amount=Decimal("1129.33"),
            period_start=date(2023, 1, 1),
            period_end=date(2026, 11, 17),
            description="Groww delivery & order brokerage charges",
        ),
    )

    assert created.id is not None
    assert created.category == "Brokerage"
    assert created.amount == Decimal("1129.33")

    listed = charges.list_for_portfolio(portfolio.id)
    assert len(listed) == 1
    assert listed[0].id == created.id

    fetched = charges.get(created.id)
    assert fetched is not None
    assert fetched.category == "Brokerage"

    assert charges.delete(created.id) is True
    assert charges.get(created.id) is None
    assert len(charges.list_for_portfolio(portfolio.id)) == 0


def test_dividends_and_charges_api(tmp_path: Path) -> None:
    settings = Settings(database_path=tmp_path / "api_test.sqlite3")
    app = create_app(settings, seed_demo=False)

    with TestClient(app) as client:
        # Create portfolio
        p_res = client.post("/api/portfolios", json={"name": "API Div Test", "currency": "INR"})
        assert p_res.status_code == 201
        portfolio_id = p_res.json()["id"]

        # Post dividend
        d_res = client.post(
            f"/api/portfolios/{portfolio_id}/dividends",
            json={
                "symbol": "NMDC.NS",
                "asset_name": "NMDC Ltd",
                "isin": "INE584A01023",
                "ex_date": "2024-02-27",
                "shares": 6,
                "dividend_per_share": 5.75,
                "net_amount": 34.50,
                "tax_deducted": 0,
                "note": "Interim Dividend",
            },
        )
        assert d_res.status_code == 201
        div_data = d_res.json()
        assert div_data["symbol"] == "NMDC.NS"
        assert float(div_data["net_amount"]) == 34.50

        # List dividends
        list_d_res = client.get(f"/api/portfolios/{portfolio_id}/dividends")
        assert list_d_res.status_code == 200
        assert len(list_d_res.json()) == 1

        # Post charge
        c_res = client.post(
            f"/api/portfolios/{portfolio_id}/charges",
            json={
                "category": "DP Charges",
                "amount": 1241.0,
                "period_start": "2023-01-01",
                "period_end": "2026-11-17",
                "description": "Depository Participant charges on debited shares",
            },
        )
        assert c_res.status_code == 201
        charge_data = c_res.json()
        assert charge_data["category"] == "DP Charges"
        assert float(charge_data["amount"]) == 1241.0

        # List charges
        list_c_res = client.get(f"/api/portfolios/{portfolio_id}/charges")
        assert list_c_res.status_code == 200
        assert len(list_c_res.json()) == 1

        # Delete dividend
        del_d_res = client.delete(f"/api/dividends/{div_data['id']}")
        assert del_d_res.status_code == 204

        # Delete charge
        del_c_res = client.delete(f"/api/charges/{charge_data['id']}")
        assert del_c_res.status_code == 204
