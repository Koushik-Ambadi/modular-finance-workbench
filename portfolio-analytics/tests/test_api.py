from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from quant_portfolio_analytics.api import create_app
from quant_portfolio_analytics.config import Settings
from quant_portfolio_analytics.market_data import MarketDataError


class FakeProvider:
    source_id = "fake-adjusted-v1"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        self.calls.append(symbol)
        index = pd.bdate_range(start, end)
        offset = sum(ord(character) for character in symbol) % 20
        trend = pd.Series(range(len(index)), index=index, dtype=float) * 0.08
        cycle = pd.Series([((item % 11) - 5) * 0.12 for item in range(len(index))], index=index)
        close = 100.0 + offset + trend + cycle
        return pd.DataFrame(
            {
                "open": close - 0.2,
                "high": close + 0.5,
                "low": close - 0.6,
                "close": close,
                "volume": 10000.0,
            },
            index=index,
        )


class OneFailedSymbolProvider(FakeProvider):
    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        if symbol == "SUNPHARMA.NS":
            raise MarketDataError("simulated unavailable ETF")
        return super().download(symbol, start, end)


def test_primary_api_flow_and_cache_reuse(tmp_path: Path) -> None:
    provider = FakeProvider()
    settings = Settings(database_path=tmp_path / "api.sqlite3", cache_stale_days=4)
    app = create_app(settings, provider)
    with TestClient(app) as client:
        dashboard = client.get("/")
        assert dashboard.status_code == 200
        assert "Add stock / average" in dashboard.text
        assert 'id="saleDialog"' in dashboard.text
        assert "Individual stock analysis" in dashboard.text
        catalog = client.get("/api/metrics/catalog")
        assert catalog.status_code == 200
        assert {item["category"] for item in catalog.json()} == {"fact", "derived"}
        portfolios = client.get("/api/portfolios").json()
        assert len(portfolios) == 1
        portfolio_id = portfolios[0]["id"]
        detail = client.get(f"/api/portfolios/{portfolio_id}").json()
        assert len(detail["lots"]) == 4
        first = client.get(f"/api/portfolios/{portfolio_id}/analytics")
        assert first.status_code == 200, first.text
        snapshot = first.json()
        assert snapshot["schema_version"] == "portfolio-analytics-snapshot@1.1.0"
        assert {item["category"] for item in snapshot["portfolio_metrics"]} == {"fact", "derived"}
        assert {item["category"] for item in snapshot["heuristics"]} <= {"heuristic"}
        call_count = len(provider.calls)
        second = client.get(f"/api/portfolios/{portfolio_id}/analytics")
        assert second.status_code == 200
        assert len(provider.calls) == call_count


def test_create_edit_and_delete_lot(tmp_path: Path) -> None:
    provider = FakeProvider()
    app = create_app(Settings(database_path=tmp_path / "crud.sqlite3"), provider, seed_demo=False)
    with TestClient(app) as client:
        portfolio = client.post(
            "/api/portfolios",
            json={
                "name": "Test",
                "benchmark_symbol": "^GSPC",
                "currency": "USD",
                "description": "",
            },
        ).json()
        payload = {
            "symbol": "AAPL",
            "asset_name": "Apple",
            "entry_date": "2025-01-02",
            "quantity": "2",
            "entry_price": "180",
            "fees": "1",
            "note": "first",
        }
        created = client.post(f"/api/portfolios/{portfolio['id']}/lots", json=payload)
        assert created.status_code == 201
        lot = created.json()
        payload["quantity"] = "3"
        updated = client.put(f"/api/lots/{lot['id']}", json=payload)
        assert updated.status_code == 200
        assert updated.json()["quantity"] == "3"
        assert client.delete(f"/api/lots/{lot['id']}").status_code == 204


def test_partial_sale_fifo_and_oversell_rejection(tmp_path: Path) -> None:
    app = create_app(
        Settings(database_path=tmp_path / "sales.sqlite3"), FakeProvider(), seed_demo=False
    )
    with TestClient(app) as client:
        portfolio = client.post(
            "/api/portfolios",
            json={
                "name": "Sales",
                "benchmark_symbol": "^GSPC",
                "currency": "USD",
                "description": "",
            },
        ).json()
        for entry_date, quantity, price in (
            ("2025-01-02", "10", "100"),
            ("2025-02-03", "5", "120"),
        ):
            response = client.post(
                f"/api/portfolios/{portfolio['id']}/lots",
                json={
                    "symbol": "AAPL",
                    "asset_name": "Apple",
                    "entry_date": entry_date,
                    "quantity": quantity,
                    "entry_price": price,
                    "fees": "0",
                    "note": "buy thesis",
                },
            )
            assert response.status_code == 201
        sale_payload = {
            "symbol": "AAPL",
            "sold_at": "2026-11-05T10:30:00+05:30",
            "quantity": "12",
            "sale_price": "150",
            "fees": "12",
            "note": "partial exit",
        }
        created = client.post(f"/api/portfolios/{portfolio['id']}/sales", json=sale_payload)
        assert created.status_code == 201, created.text
        oversell = {**sale_payload, "quantity": "4", "sold_at": "2026-11-05T11:00:00+05:30"}
        rejected = client.post(f"/api/portfolios/{portfolio['id']}/sales", json=oversell)
        assert rejected.status_code == 422
        detail = client.get(f"/api/portfolios/{portfolio['id']}").json()
        assert len(detail["sales"]) == 1
        snapshot = client.get(
            f"/api/portfolios/{portfolio['id']}/analytics?realized_period=fiscal_year"
        ).json()
        holding = next(item for item in snapshot["holdings"] if item["symbol"] == "AAPL")
        assert holding["quantity"] == 3
        assert holding["realized_pnl"] == 548
        assert snapshot["realized"]["all_time"]["sale_count"] == 1


def test_one_failed_symbol_keeps_available_portfolio_analytics(tmp_path: Path) -> None:
    app = create_app(
        Settings(database_path=tmp_path / "partial.sqlite3"), OneFailedSymbolProvider()
    )
    with TestClient(app) as client:
        portfolio_id = client.get("/api/portfolios").json()[0]["id"]
        response = client.get(f"/api/portfolios/{portfolio_id}/analytics")
        assert response.status_code == 200, response.text
        snapshot = response.json()
        failed = next(item for item in snapshot["holdings"] if item["symbol"] == "SUNPHARMA.NS")
        assert failed["status"] == "unavailable"
        assert failed["metrics"] == []
        assert snapshot["summary"]["partial_valuation"] is True
        assert any(
            item["symbol"] == "SUNPHARMA.NS" and item["cache_status"] == "error"
            for item in snapshot["market_data"]
        )


def test_web_ui_gateway_decoupling_health_and_cli_config(tmp_path: Path) -> None:
    from quant_portfolio_analytics.cli import ServerConfig as QpaServerConfig
    from quant_portfolio_analytics.cli import get_server_config as get_qpa_server_config

    assert get_qpa_server_config({}) == QpaServerConfig(
        host="127.0.0.1",
        port=8785,
        root_path="",
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )
    custom = get_qpa_server_config(
        {
            "QPA_HOST": "0.0.0.0",
            "QPA_PORT": "8785",
            "QPA_ROOT_PATH": "portfolio/",
            "QPA_PROXY_HEADERS": "false",
            "QPA_FORWARDED_ALLOW_IPS": "*",
        }
    )
    assert custom == QpaServerConfig(
        host="0.0.0.0",
        port=8785,
        root_path="/portfolio",
        proxy_headers=False,
        forwarded_allow_ips="*",
    )

    app = create_app(Settings(database_path=tmp_path / "std.sqlite3"), FakeProvider(), seed_demo=False)
    with TestClient(app) as client:
        root_health = client.get("/health")
        assert root_health.status_code == 200
        assert root_health.json()["status"] == "ok"
        assert root_health.json()["service"] == "quant-portfolio-analytics"

        api_health = client.get("/api/health")
        assert api_health.status_code == 200
        assert api_health.json()["status"] == "ok"

        app_js = client.get("/static/app.js")
        assert app_js.status_code == 200
        assert "/finance" not in app_js.text

        legacy_proxy_mount = client.get("/finance/static/app.js")
        assert legacy_proxy_mount.status_code == 404
