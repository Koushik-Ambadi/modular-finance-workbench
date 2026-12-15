from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from quant_portfolio_analytics.analytics.names import resolve_asset_name
from quant_portfolio_analytics.api import create_app
from quant_portfolio_analytics.config import Settings
from quant_portfolio_analytics.domain import LotCreate, PortfolioCreate


class SyntheticMultiProvider:
    source_id = "synthetic-multi-provider-v1"

    def __init__(self) -> None:
        self.dates = pd.bdate_range("2024-01-01", "2024-06-01")

    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        idx = self.dates
        if symbol == "^NSEI":
            base = 20000.0
            step = 10.0
        elif symbol == "GOLDBEES.NS":
            base = 50.0
            step = 0.05
        elif symbol == "RELIANCE.NS":
            base = 2500.0
            step = 5.0
        elif symbol == "ICICIBANK.NS":
            base = 1000.0
            step = 2.0
        elif symbol == "SUNPHARMA.NS":
            base = 1400.0
            step = 3.0
        else:
            base = 100.0
            step = 0.2

        close = pd.Series([base + i * step for i in range(len(idx))], index=idx)
        return pd.DataFrame(
            {
                "open": close * 0.99,
                "high": close * 1.01,
                "low": close * 0.98,
                "close": close,
                "volume": 100000.0,
            },
            index=idx,
        )


def test_asset_name_resolution() -> None:
    assert resolve_asset_name("RELIANCE.NS") == "Reliance Industries"
    assert resolve_asset_name("0P0001J6FU.BO") == "Bandhan Small Cap Fund"
    assert resolve_asset_name("GOLDBEES.NS") == "Nippon India Gold ETF"
    assert resolve_asset_name("CUSTOM_TICKER.NS", "Custom Name") == "Custom Name"
    assert resolve_asset_name("UNKNOWN_STOCK.NS") == "UNKNOWN_STOCK"


def test_metric_catalog_hints_and_interpretation(tmp_path: Path) -> None:
    app = create_app(Settings(database_path=tmp_path / "hints.sqlite3"), SyntheticMultiProvider())
    with TestClient(app) as client:
        catalog = client.get("/api/metrics/catalog").json()
        assert len(catalog) > 10
        sortino = next(m for m in catalog if m["id"] == "sortino-ratio")
        assert sortino["plain_hint"] is not None
        assert "Sortino" in sortino["plain_title"] or "Risk" in sortino["plain_title"]
        assert sortino["interpretation"] is not None


def test_multi_benchmark_and_inter_portfolio_analysis(tmp_path: Path) -> None:
    app = create_app(
        Settings(database_path=tmp_path / "multi.sqlite3"),
        SyntheticMultiProvider(),
        seed_demo=False,
    )
    with TestClient(app) as client:
        # Create Portfolio 1: Growth
        p1 = client.post(
            "/api/portfolios",
            json={
                "name": "Core Growth",
                "group_name": "Personal",
                "benchmark_symbol": "^NSEI",
                "currency": "INR",
                "description": "Core long-term growth portfolio",
            },
        ).json()

        # Add RELIANCE and ICICIBANK to Portfolio 1
        client.post(
            f"/api/portfolios/{p1['id']}/lots",
            json={
                "symbol": "RELIANCE.NS",
                "asset_name": "Reliance Industries",
                "entry_date": "2024-01-15",
                "quantity": "10",
                "entry_price": "2500",
                "fees": "10",
            },
        )
        client.post(
            f"/api/portfolios/{p1['id']}/lots",
            json={
                "symbol": "ICICIBANK.NS",
                "asset_name": "ICICI Bank",
                "entry_date": "2024-01-15",
                "quantity": "20",
                "entry_price": "1000",
                "fees": "5",
            },
        )

        # Create Portfolio 2: Tactical
        p2 = client.post(
            "/api/portfolios",
            json={
                "name": "Tactical Swing",
                "group_name": "Personal",
                "benchmark_symbol": "^NSEI",
                "currency": "INR",
                "description": "Tactical satellite",
            },
        ).json()

        # Add RELIANCE (overlap!) and SUNPHARMA to Portfolio 2
        client.post(
            f"/api/portfolios/{p2['id']}/lots",
            json={
                "symbol": "RELIANCE.NS",
                "asset_name": "Reliance Industries",
                "entry_date": "2024-02-01",
                "quantity": "5",
                "entry_price": "2600",
                "fees": "5",
            },
        )
        client.post(
            f"/api/portfolios/{p2['id']}/lots",
            json={
                "symbol": "SUNPHARMA.NS",
                "asset_name": "Sun Pharma",
                "entry_date": "2024-02-01",
                "quantity": "15",
                "entry_price": "1400",
                "fees": "5",
            },
        )

        # 1. Test Portfolio 1 analytics includes multi-benchmarks
        ana1 = client.get(f"/api/portfolios/{p1['id']}/analytics").json()
        assert "benchmark_comparison" in ana1
        comp = ana1["benchmark_comparison"]
        bench_ids = {b["id"] for b in comp["benchmarks"]}
        assert {"equity", "gold", "fd"} <= bench_ids
        assert len(comp["benchmark_spreads"]) > 0

        # Check timeseries contains multi-benchmark lines
        ts0 = ana1["timeseries"][0]
        assert "portfolio_growth" in ts0
        assert "benchmark_growth" in ts0
        assert "gold_growth" in ts0
        assert "fd_growth" in ts0

        # Check position asset names are populated
        for h in ana1["holdings"]:
            assert h["asset_name"] != ""

        # 2. Test Consolidated & Inter-Portfolio Analytics
        cons = client.get("/api/consolidated-analytics").json()
        assert cons["summary"]["portfolio_count"] == 2
        assert cons["summary"]["active_portfolio_count"] == 2
        assert cons["summary"]["total_market_value"] > 0
        assert cons["summary"]["total_cost_basis"] > 0

        # Verify overlaps: RELIANCE.NS is held in both portfolios!
        overlaps = cons["overlaps"]
        assert len(overlaps) == 1
        assert overlaps[0]["symbol"] == "RELIANCE.NS"
        assert overlaps[0]["total_quantity"] == 15.0
        assert len(overlaps[0]["occurrences"]) == 2

        # Verify scorecards
        assert len(cons["portfolios"]) == 2
        p_names = {p["name"] for p in cons["portfolios"]}
        assert p_names == {"Core Growth", "Tactical Swing"}

        # Verify groups
        assert len(cons["groups"]) == 1
        assert cons["groups"][0]["group_name"] == "Personal"

        # Verify insights
        assert len(cons["insights"]) >= 3
        tags = {i["tag"] for i in cons["insights"]}
        assert "Max Annualized Return" in tags
        assert "Overlapping Holdings" in tags


def test_closed_positions_history_and_metrics(tmp_path: Path) -> None:
    app = create_app(
        Settings(database_path=tmp_path / "closed_positions.sqlite3"),
        SyntheticMultiProvider(),
        seed_demo=False,
    )
    with TestClient(app) as client:
        # Create portfolio
        p = client.post(
            "/api/portfolios",
            json={
                "name": "Trade Portfolio",
                "group_name": "Active",
                "benchmark_symbol": "^NSEI",
                "currency": "INR",
                "description": "Test portfolio for open and closed positions",
            },
        ).json()
        pid = p["id"]

        # Buy 10 RELIANCE @ 2500
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={
                "symbol": "RELIANCE.NS",
                "asset_name": "Reliance Industries",
                "entry_date": "2024-01-15",
                "quantity": "10",
                "entry_price": "2500",
                "fees": "10",
            },
        )

        # Buy 20 ICICIBANK @ 1000
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={
                "symbol": "ICICIBANK.NS",
                "asset_name": "ICICI Bank",
                "entry_date": "2024-01-15",
                "quantity": "20",
                "entry_price": "1000",
                "fees": "5",
            },
        )

        # Sell all 20 ICICIBANK @ 1100 on 2024-02-15 (closed position)
        client.post(
            f"/api/portfolios/{pid}/sales",
            json={
                "symbol": "ICICIBANK.NS",
                "quantity": "20",
                "sale_price": "1100",
                "sold_at": "2024-02-15T10:00:00+05:30",
                "fees": "10",
                "note": "Complete exit",
            },
        )

        # Fetch analytics
        ana = client.get(f"/api/portfolios/{pid}/analytics").json()

        # Summary checks: only 1 open symbol, 1 valued symbol
        summary = ana["summary"]
        assert summary["symbols"] == 1
        assert summary["valued_symbols"] == 1
        # Net realized PnL: proceeds (22000) - cost basis (20000) - lot fees (5) - sale fees (10) = 1985.0
        assert summary["realized_pnl"] == 1985.0

        # Holdings checks: both RELIANCE and ICICIBANK are in holdings payload
        holdings = {h["symbol"]: h for h in ana["holdings"]}
        assert "RELIANCE.NS" in holdings
        assert "ICICIBANK.NS" in holdings

        # RELIANCE is open: quantity == 10, metrics calculated
        rel = holdings["RELIANCE.NS"]
        assert rel["quantity"] == 10.0
        assert len(rel["metrics"]) > 0

        # ICICIBANK is closed: quantity == 0, metrics MUST BE EMPTY
        icici = holdings["ICICIBANK.NS"]
        assert icici["quantity"] == 0.0
        assert icici["realized_pnl"] == 1985.0
        assert len(icici["metrics"]) == 0

        # Inter-portfolio analysis holdings count should only count open holdings
        cons = client.get("/api/consolidated-analytics").json()
        assert cons["portfolios"][0]["holdings_count"] == 1


def test_ipo_analytics_segregation(tmp_path: Path) -> None:
    app = create_app(
        Settings(database_path=tmp_path / "ipo_test.sqlite3"),
        SyntheticMultiProvider(),
        seed_demo=False,
    )
    with TestClient(app) as client:
        p = client.post(
            "/api/portfolios",
            json={
                "name": "Mixed Portfolio",
                "group_name": "Personal",
                "benchmark_symbol": "^NSEI",
                "currency": "INR",
                "description": "Portfolio with secondary trades and IPO offerings",
            },
        ).json()
        pid = p["id"]

        # Regular secondary trade: buy and sell 10 RELIANCE @ 2500 -> 2600 (pnl = 1000 - 15 = 985)
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={
                "symbol": "RELIANCE.NS",
                "asset_name": "Reliance Industries",
                "entry_date": "2024-01-15",
                "quantity": "10",
                "entry_price": "2500",
                "fees": "10",
                "note": "Regular secondary trade",
            },
        )
        client.post(
            f"/api/portfolios/{pid}/sales",
            json={
                "symbol": "RELIANCE.NS",
                "quantity": "10",
                "sale_price": "2600",
                "sold_at": "2024-02-15T10:00:00+05:30",
                "fees": "5",
                "note": "Regular exit",
            },
        )

        # IPO allotment & listing: buy 19 UNIMECH @ 785 on 2024-12-30, sell 19 @ 1434.8 on 2024-12-31
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={
                "symbol": "UNIMECH.NS",
                "asset_name": "Unimech Aerospace",
                "entry_date": "2024-12-30",
                "quantity": "19",
                "entry_price": "785",
                "fees": "0",
                "note": "IPO Allotment: Unimech Aerospace",
            },
        )
        client.post(
            f"/api/portfolios/{pid}/sales",
            json={
                "symbol": "UNIMECH.NS",
                "quantity": "19",
                "sale_price": "1434.8",
                "sold_at": "2024-12-31T10:00:00+05:30",
                "fees": "0",
                "note": "IPO Listing Day Exit: Unimech Aerospace",
            },
        )

        ana = client.get(f"/api/portfolios/{pid}/analytics").json()

        # Both trades reflect in overall realized P&L
        unimech_pnl = 19 * 1434.8 - 19 * 785  # 12346.2
        reliance_pnl = 10 * 2600 - 10 * 2500 - 15  # 985.0
        total_pnl = unimech_pnl + reliance_pnl

        s = ana["summary"]
        assert s["realized_pnl"] == total_pnl
        assert s["secondary_realized_pnl"] == reliance_pnl
        assert s["ipo_realized_pnl"] == unimech_pnl

        # Check holdings is_ipo flag
        holdings = {h["symbol"]: h for h in ana["holdings"]}
        assert holdings["UNIMECH.NS"]["is_ipo"] is True
        assert holdings["RELIANCE.NS"]["is_ipo"] is False

        # Check ipos structured payload
        ipos = ana["ipos"]
        assert ipos["summary"]["count"] == 1
        assert ipos["summary"]["realized_pnl"] == unimech_pnl
        assert len(ipos["items"]) == 1
        item = ipos["items"][0]
        assert item["symbol"] == "UNIMECH.NS"
        assert item["holding_days"] == 1
        assert item["realized_pnl"] == unimech_pnl


