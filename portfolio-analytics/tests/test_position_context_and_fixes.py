from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from quant_portfolio_analytics.analytics.engine import build_portfolio_series
from quant_portfolio_analytics.analytics.glossary import METRIC_GLOSSARY
from quant_portfolio_analytics.analytics.heuristics import investigation_flags
from quant_portfolio_analytics.api import create_app
from quant_portfolio_analytics.config import Settings
from quant_portfolio_analytics.domain import Lot, Sale
from quant_portfolio_analytics.market_data import MarketDataError


class ConfigurableProvider:
    source_id = "test-adjusted-v1"

    def __init__(self, series_map: dict[str, pd.DataFrame] | None = None) -> None:
        self.series_map = series_map or {}
        self.calls: list[str] = []

    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        self.calls.append(symbol)
        if symbol in self.series_map:
            frame = self.series_map[symbol]
            if frame.empty:
                raise MarketDataError(f"No data for {symbol}")
            return frame[(frame.index.date >= start) & (frame.index.date <= end)]
        if symbol == "FAIL.NS":
            raise MarketDataError("simulated unavailable")
        index = pd.bdate_range(start, end)
        if index.empty:
            index = pd.DatetimeIndex([pd.Timestamp(end)])
        close = pd.Series([100.0 + i * 0.5 for i in range(len(index))], index=index, dtype=float)
        return pd.DataFrame(
            {
                "open": close - 0.5,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "volume": 50000.0,
            },
            index=index,
        )


def _bars(dates: list[str], closes: list[float], volumes: list[float] | None = None, *, nav: bool = False) -> pd.DataFrame:
    index = pd.to_datetime(dates)
    close_s = pd.Series(closes, index=index, dtype=float)
    vol_s = pd.Series(volumes if volumes is not None else ([0.0] * len(dates) if nav else [10000.0] * len(dates)), index=index, dtype=float)
    if nav:
        return pd.DataFrame(
            {"open": close_s, "high": close_s, "low": close_s, "close": close_s, "volume": vol_s},
            index=index,
        )
    return pd.DataFrame(
        {"open": close_s - 0.5, "high": close_s + 1.0, "low": close_s - 1.0, "close": close_s, "volume": vol_s},
        index=index,
    )


def test_position_context_fifo_provenance_nav_guard_and_compact(tmp_path: Path) -> None:
    today = date.today()
    recent_dates = [(today - timedelta(days=i)).isoformat() for i in range(25, 0, -1)]
    # Ensure weekdays/unique ascending dates
    idx = pd.bdate_range(today - timedelta(days=35), today)
    date_strs = [d.date().isoformat() for d in idx]
    bel_closes = [400.0 + i * 1.0 for i in range(len(date_strs))]
    bel_latest = bel_closes[-1]
    mf_closes = [50.0 + i * 0.1 for i in range(len(date_strs))]

    provider = ConfigurableProvider({
        "BEL.NS": _bars(date_strs, bel_closes),
        "0P0000XV5C.BO": _bars(date_strs, mf_closes, nav=True),
    })
    app = create_app(Settings(database_path=tmp_path / "ctx.sqlite3"), provider, seed_demo=False)

    with TestClient(app) as client:
        p = client.post(
            "/api/portfolios",
            json={"name": "Main", "benchmark_symbol": "^NSEI", "currency": "INR"},
        ).json()
        pid = p["id"]

        # Lot 1 (old, > 365d) sold out completely via FIFO; Lot 2 (< 365d) remains open
        old_date = (today - timedelta(days=450)).isoformat()
        recent_entry = (today - timedelta(days=30)).isoformat()
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={
                "symbol": "BEL.NS",
                "entry_date": old_date,
                "quantity": "10",
                "entry_price": "200.0",
                "fees": "0",
                "note": "Closed cheap lot",
            },
        )
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={
                "symbol": "BEL.NS",
                "entry_date": recent_entry,
                "quantity": "10",
                "entry_price": "450.0",
                "fees": "20.0",
                "note": "Higher conviction lot",
            },
        )
        client.post(
            f"/api/portfolios/{pid}/sales",
            json={
                "symbol": "BEL.NS",
                "sold_at": f"{(today - timedelta(days=10)).isoformat()}T10:00:00+05:30",
                "quantity": "10",
                "sale_price": "410.0",
                "fees": "0",
                "note": "Trim first lot",
            },
        )

        # MF lot (> 365d)
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={
                "symbol": "0P0000XV5C.BO",
                "entry_date": old_date,
                "quantity": "20",
                "entry_price": "45.0",
                "fees": "0",
                "note": "SIP NAV lot",
            },
        )

        ctx = client.get("/api/portfolios/position-context?symbol=BEL.NS").json()
        # FIFO open lot is only Lot 2: unit_cost = 450 + 20/10 = 452.0 (NOT average-bought 326!)
        assert ctx["total_open_quantity"] == pytest.approx(10.0)
        assert ctx["blended_cost_basis"] == pytest.approx(452.0)
        assert ctx["current_market_price"] == pytest.approx(round(bel_latest, 2))
        assert ctx["latest_price_date"] == date_strs[-1]
        assert ctx["price_as_of_timestamp"] == date_strs[-1]
        assert ctx["price_source"] == "test-adjusted-v1"
        assert ctx["fetched_at"] is not None
        assert ctx["adjusted"] is True
        assert ctx["is_stale"] is False
        assert ctx["is_nav_instrument"] is False
        assert ctx["has_volume_data"] is True
        assert ctx["zero_volume_bar_count_20d"] == 0
        expected_breakeven = round(((452.0 / bel_latest) - 1.0) * 100.0, 2)
        assert ctx["breakeven_required_pct"] == pytest.approx(expected_breakeven, abs=0.05)
        assert ctx["holding_days"] == 30
        assert ctx["tax_holding_window"] == "lt_365d"
        assert len(ctx["lots"]) == 1
        assert ctx["lots"][0]["holding_days"] == 30
        assert ctx["lots"][0]["tax_holding_window"] == "lt_365d"
        assert ctx["stated_theses"] == ["Higher conviction lot"]

        # Compact include_lots=false
        compact_ctx = client.get(
            "/api/portfolios/position-context?symbol=BEL.NS&include_lots=false"
        ).json()
        assert compact_ctx["lots"] == []
        assert compact_ctx["sales"] == []
        assert compact_ctx["lot_summaries"]["open_lot_count"] == 1
        assert compact_ctx["blended_cost_basis"] == pytest.approx(452.0)

        # .BO NAV mutual fund guard
        mf_ctx = client.get("/api/portfolios/position-context?symbol=0P0000XV5C.BO").json()
        assert mf_ctx["is_nav_instrument"] is True
        assert mf_ctx["has_volume_data"] is False
        assert mf_ctx["zero_volume_bar_count_20d"] == 20
        assert mf_ctx["tax_holding_window"] == "gte_365d"
        assert mf_ctx["holding_days"] == 450

        # Batch open-positions endpoint
        batch = client.get(f"/api/portfolios/open-positions?portfolio_id={pid}&include_lots=false").json()
        assert batch["open_position_count"] == 2
        by_sym = {item["symbol"]: item for item in batch["positions"]}
        assert set(by_sym.keys()) == {"BEL.NS", "0P0000XV5C.BO"}
        assert by_sym["BEL.NS"]["lots"] == []
        assert by_sym["BEL.NS"]["blended_cost_basis"] == pytest.approx(452.0)
        assert by_sym["0P0000XV5C.BO"]["is_nav_instrument"] is True

        # Unavailable market data does not coerce price to cost basis
        unavail = client.get("/api/portfolios/position-context?symbol=FAIL.NS").json()
        assert unavail["current_market_price"] is None
        assert unavail["is_stale"] is True
        assert unavail["breakeven_required_pct"] is None
        assert unavail["market_data_error"]


def test_put_dividend_and_compact_analytics_mode(tmp_path: Path) -> None:
    idx = pd.bdate_range("2024-01-01", "2024-05-01")
    date_strs = [d.date().isoformat() for d in idx]
    provider = ConfigurableProvider({
        "RELIANCE.NS": _bars(date_strs, [2500.0 + i for i in range(len(date_strs))]),
        "TCS.NS": _bars(date_strs, [3500.0 + i * 0.5 for i in range(len(date_strs))]),
        "^NSEI": _bars(date_strs, [21000.0 + i * 5 for i in range(len(date_strs))]),
        "GOLDBEES.NS": _bars(date_strs, [52.0 + i * 0.05 for i in range(len(date_strs))]),
    })
    app = create_app(Settings(database_path=tmp_path / "compact.sqlite3"), provider, seed_demo=False)

    with TestClient(app) as client:
        pid = client.post(
            "/api/portfolios",
            json={"name": "Core", "benchmark_symbol": "^NSEI", "currency": "INR"},
        ).json()["id"]

        client.post(
            f"/api/portfolios/{pid}/lots",
            json={"symbol": "RELIANCE.NS", "entry_date": "2024-01-10", "quantity": "10", "entry_price": "2500"},
        )
        client.post(
            f"/api/portfolios/{pid}/lots",
            json={"symbol": "TCS.NS", "entry_date": "2024-01-10", "quantity": "5", "entry_price": "3500"},
        )
        # Cache TCS.NS bars while still open, then close the position
        assert client.get(f"/api/portfolios/{pid}/analytics").status_code == 200
        client.post(
            f"/api/portfolios/{pid}/sales",
            json={
                "symbol": "TCS.NS",
                "sold_at": "2024-03-15T11:00:00+05:30",
                "quantity": "5",
                "sale_price": "3600",
                "fees": "10",
            },
        )

        # PUT dividend endpoint
        div = client.post(
            f"/api/portfolios/{pid}/dividends",
            json={
                "symbol": "RELIANCE.NS",
                "ex_date": "2024-02-15",
                "shares": 10,
                "dividend_per_share": 9.0,
                "net_amount": 90.0,
                "tax_deducted": 0.0,
            },
        ).json()
        upd_payload = {
            "symbol": "RELIANCE.NS",
            "ex_date": "2024-02-15",
            "shares": 10,
            "dividend_per_share": 10.0,
            "net_amount": 100.0,
            "tax_deducted": 0.0,
            "note": "Corrected payout",
        }
        upd = client.put(f"/api/dividends/{div['id']}", json=upd_payload)
        assert upd.status_code == 200
        assert float(upd.json()["net_amount"]) == 100.0
        assert upd.json()["note"] == "Corrected payout"
        assert client.put("/api/dividends/missing-id", json=upd_payload).status_code == 404

        full_res = client.get(f"/api/portfolios/{pid}/analytics").json()
        compact_res = client.get(f"/api/portfolios/{pid}/analytics?mode=compact").json()

        assert len(full_res["timeseries"]) > 0
        assert "plain_title" in full_res["portfolio_metrics"][0]
        assert "TCS.NS" in full_res["correlation"]["symbols"]
        assert len(full_res["realized"]["all_time"]["events"]) == 1

        assert compact_res["timeseries"] == []
        assert "plain_title" not in compact_res["portfolio_metrics"][0]
        assert "plain_hint" not in compact_res["portfolio_metrics"][0]
        assert "interpretation" not in compact_res["portfolio_metrics"][0]
        assert compact_res["correlation"]["scope"] == "open"
        assert "TCS.NS" not in compact_res["correlation"]["symbols"]
        assert "RELIANCE.NS" in compact_res["correlation"]["symbols"]
        assert compact_res["realized"]["all_time"]["events"] == []
        assert compact_res["realized"]["selected"]["events"] == []
        assert len(json.dumps(compact_res)) < len(json.dumps(full_res)) * 0.6


def test_no_prelisting_bfill_and_zero_exit_reentry_guard() -> None:
    now = datetime.now(UTC)
    idx = pd.to_datetime(["2024-03-08", "2024-03-11", "2024-03-12", "2024-03-13", "2024-03-14"])
    # EXISTING is traded across all 5 days; IPO lists on 2024-03-12 after allotment on 2024-03-11
    prices = {
        "EXISTING": pd.Series([100.0, 100.0, 100.0, 100.0, 100.0], index=idx),
        "IPO": pd.Series([200.0, 220.0, 220.0], index=pd.to_datetime(["2024-03-12", "2024-03-13", "2024-03-14"])),
    }
    lots = [
        Lot(
            id="l1", portfolio_id="p1", symbol="EXISTING", asset_name="",
            entry_date=date(2024, 3, 8), quantity=Decimal("10"), entry_price=Decimal("100"),
            fees=Decimal("0"), note="", created_at=now, updated_at=now,
        ),
        Lot(
            id="l2", portfolio_id="p1", symbol="IPO", asset_name="",
            entry_date=date(2024, 3, 11), quantity=Decimal("10"), entry_price=Decimal("150"),
            fees=Decimal("0"), note="IPO ALLOTMENT", created_at=now, updated_at=now,
        ),
    ]
    series = build_portfolio_series(lots, prices)
    # On 2024-03-11 (pre-listing), IPO is NOT bfilled; portfolio value stays 1000.0 and return is 0.0
    assert series.value.loc[pd.Timestamp("2024-03-11")] == pytest.approx(1000.0)
    assert series.returns.loc[pd.Timestamp("2024-03-11")] == pytest.approx(0.0)
    # On listing day 2024-03-12, IPO adds (200 - 150) * 10 = +500 gain on prior 1000 = +50%
    assert series.returns.loc[pd.Timestamp("2024-03-12")] == pytest.approx(0.5)

    # Full exit on day 2 followed by re-entry on day 4 must not produce inf/NaN
    idx2 = pd.to_datetime(["2024-04-01", "2024-04-02", "2024-04-03", "2024-04-04", "2024-04-05"])
    prices2 = {"ABC": pd.Series([100.0, 110.0, 120.0, 130.0, 143.0], index=idx2)}
    lots2 = [
        Lot(
            id="e1", portfolio_id="p1", symbol="ABC", asset_name="",
            entry_date=date(2024, 4, 1), quantity=Decimal("10"), entry_price=Decimal("100"),
            fees=Decimal("0"), note="", created_at=now, updated_at=now,
        ),
        Lot(
            id="e2", portfolio_id="p1", symbol="ABC", asset_name="",
            entry_date=date(2024, 4, 4), quantity=Decimal("10"), entry_price=Decimal("130"),
            fees=Decimal("0"), note="", created_at=now, updated_at=now,
        ),
    ]
    sales2 = [
        Sale(
            id="s1", portfolio_id="p1", symbol="ABC",
            sold_at=datetime(2024, 4, 2, 12, 0, tzinfo=UTC),
            quantity=Decimal("10"), sale_price=Decimal("110"), fees=Decimal("0"),
            note="", created_at=now, updated_at=now,
        )
    ]
    series2 = build_portfolio_series(lots2, prices2, sales2)
    assert np.isfinite(series2.returns).all()
    assert series2.returns.loc[pd.Timestamp("2024-04-02")] == pytest.approx(0.10)
    assert series2.returns.loc[pd.Timestamp("2024-04-05")] == pytest.approx(0.10)


def test_skip_closed_delisted_download_and_consolidated_errors(tmp_path: Path) -> None:
    idx = pd.bdate_range("2024-01-01", "2024-03-01")
    date_strs = [d.date().isoformat() for d in idx]
    provider = ConfigurableProvider({
        "OPEN.NS": _bars(date_strs, [100.0 + i for i in range(len(date_strs))]),
        "^NSEI": _bars(date_strs, [20000.0 + i * 5 for i in range(len(date_strs))]),
        "GOLDBEES.NS": _bars(date_strs, [50.0 + i * 0.05 for i in range(len(date_strs))]),
        "DELISTED.NS": pd.DataFrame(),  # raises MarketDataError if download called
        "BROKEN.NS": pd.DataFrame(),
    })
    app = create_app(Settings(database_path=tmp_path / "closed.sqlite3"), provider, seed_demo=False)

    with TestClient(app) as client:
        p1 = client.post("/api/portfolios", json={"name": "Active", "currency": "INR"}).json()["id"]
        client.post(
            f"/api/portfolios/{p1}/lots",
            json={"symbol": "OPEN.NS", "entry_date": "2024-01-02", "quantity": "10", "entry_price": "100"},
        )
        client.post(
            f"/api/portfolios/{p1}/lots",
            json={"symbol": "DELISTED.NS", "entry_date": "2024-01-02", "quantity": "5", "entry_price": "50"},
        )
        client.post(
            f"/api/portfolios/{p1}/sales",
            json={"symbol": "DELISTED.NS", "sold_at": "2024-01-20T10:00:00+05:30", "quantity": "5", "sale_price": "60"},
        )
        client.post(
            f"/api/portfolios/{p1}/charges",
            json={"category": "Brokerage", "amount": 25.0, "description": "Fee"},
        )
        client.post(
            f"/api/portfolios/{p1}/dividends",
            json={"symbol": "OPEN.NS", "ex_date": "2024-02-01", "shares": 10, "dividend_per_share": 2.0, "net_amount": 20.0},
        )

        # Second portfolio with only broken open stock -> fails analysis, surfaced in errors
        p2 = client.post("/api/portfolios", json={"name": "Broken", "currency": "INR"}).json()["id"]
        client.post(
            f"/api/portfolios/{p2}/lots",
            json={"symbol": "BROKEN.NS", "entry_date": "2024-01-02", "quantity": "5", "entry_price": "50"},
        )

        ana = client.get(f"/api/portfolios/{p1}/analytics").json()
        assert "DELISTED.NS" not in provider.calls
        delisted = next(h for h in ana["holdings"] if h["symbol"] == "DELISTED.NS")
        assert delisted["status"] == "closed"

        cons = client.get("/api/consolidated-analytics").json()
        assert p2 in cons["errors"]
        assert cons["summary"]["total_charges"] == pytest.approx(25.0)
        assert cons["summary"]["total_dividends"] == pytest.approx(20.0)
        assert cons["summary"]["net_realized_pnl"] == pytest.approx(25.0)  # 50 realized - 25 charges


def test_alerts_consecutive_breaches_volume_spike_and_trailing_stop(tmp_path: Path) -> None:
    today = date.today()
    idx = pd.bdate_range(today - timedelta(days=45), today)
    date_strs = [d.date().isoformat() for d in idx]
    n = len(date_strs)

    # Stock A: closes below 100 then 2 consecutive closes >= 105
    closes_a = [98.0] * (n - 2) + [105.0, 106.0]
    # Stock B: steady volume 1000, last bar volume 3500 (3.5x spike)
    vols_b = [1000.0] * (n - 1) + [3500.0]
    closes_b = [200.0] * n
    # Stock C (trailing stop): starts at 100, rises to 120, then drops to 113 (below 5% trail of 114)
    closes_c = [100.0] * (n - 2) + [120.0, 113.0]
    # .BO MF with zero volume
    closes_mf = [50.0] * n

    provider = ConfigurableProvider({
        "CONSEC.NS": _bars(date_strs, closes_a),
        "VOLSPIKE.NS": _bars(date_strs, closes_b, volumes=vols_b),
        "TRAIL.NS": _bars(date_strs, closes_c),
        "0P0000XV5C.BO": _bars(date_strs, closes_mf, nav=True),
    })
    app = create_app(Settings(database_path=tmp_path / "alerts_adv.sqlite3"), provider, seed_demo=False)

    with TestClient(app) as client:
        # Invalid trigger_type and invalid secondary_value rejected with 422
        bad_type = client.post(
            "/api/alerts",
            json={"symbol": "CONSEC.NS", "trigger_type": "magic_signal", "target_value": 100.0, "action_message": "x"},
        )
        assert bad_type.status_code == 422
        bad_streak = client.post(
            "/api/alerts",
            json={"symbol": "CONSEC.NS", "trigger_type": "consecutive_breaches", "target_value": 100.0, "secondary_value": 0, "action_message": "x"},
        )
        assert bad_streak.status_code == 422

        a1 = client.post(
            "/api/alerts",
            json={"symbol": "CONSEC.NS", "trigger_type": "consecutive_breaches", "target_value": 104.0, "secondary_value": 2, "action_message": "2 closes above 104"},
        ).json()
        a1_miss = client.post(
            "/api/alerts",
            json={"symbol": "CONSEC.NS", "trigger_type": "consecutive_breaches", "target_value": 104.0, "secondary_value": 3, "action_message": "3 closes above 104"},
        ).json()
        a2 = client.post(
            "/api/alerts",
            json={"symbol": "VOLSPIKE.NS", "trigger_type": "volume_spike", "target_value": 2.5, "secondary_value": 20, "action_message": "Vol >= 2.5x"},
        ).json()
        a2_mf = client.post(
            "/api/alerts",
            json={"symbol": "0P0000XV5C.BO", "trigger_type": "volume_spike", "target_value": 2.0, "secondary_value": 20, "action_message": "MF vol"},
        ).json()
        # Trailing stop created with target=95.0 and 5% trail; today's bar + previous bar peak at 120 -> ratchets to 114, triggers at 113
        a3 = client.post(
            "/api/alerts",
            json={
                "symbol": "TRAIL.NS",
                "trigger_type": "trailing_stop",
                "target_value": 95.0,
                "secondary_value": 5.0,
                "metadata": {"peak_price": 120.0},
                "action_message": "5% trailing stop hit",
            },
        ).json()

        ev = client.post("/api/alerts/evaluate").json()
        by_id = {item["alert_id"]: item for item in ev}
        assert by_id[a1["id"]]["status"] == "triggered"
        assert by_id[a1_miss["id"]]["status"] == "active"
        assert by_id[a2["id"]]["status"] == "triggered"
        assert by_id[a2["id"]]["volume_ratio"] == pytest.approx(3.5)
        assert by_id[a2_mf["id"]]["status"] == "error"
        assert by_id[a3["id"]]["status"] == "triggered"
        assert by_id[a3["id"]]["effective_stop"] == pytest.approx(114.0)
        assert by_id[a3["id"]]["peak_price"] == pytest.approx(120.0)


def test_glossary_heuristics_and_ui_fixes() -> None:
    assert "simple returns" in METRIC_GLOSSARY["annualized-volatility"]["summary"]
    assert "risk-free rate" in METRIC_GLOSSARY["downside-deviation"]["summary"]
    assert "CAPM regression residual" in METRIC_GLOSSARY["stress-alpha-5pct"]["summary"]
    assert "Arithmetic mean" in METRIC_GLOSSARY["up-capture"]["summary"]
    assert "Arithmetic mean" in METRIC_GLOSSARY["down-capture"]["summary"]

    flags = investigation_flags(
        [
            {"id": "current-drawdown", "value": -0.20},
            {"id": "historical-cvar", "value": 0.04},
        ],
        [{"symbol": "X", "metrics": [{"id": "beta", "value": 1.4}, {"id": "jensen-alpha", "value": -0.12}]}],
        {"largest_weight": 0.4, "herfindahl_index": 0.3},
    )
    assert len(flags) == 5
    for flag in flags:
        msg = flag["message"].lower()
        for banned in ("merit", "materially", "warrants", "good", "bad", "buy", "sell", "hold"):
            assert not re.search(rf"\b{banned}\b", msg)

    static_dir = Path(__file__).parents[1] / "src" / "quant_portfolio_analytics" / "static"
    app_js = (static_dir / "app.js").read_text(encoding="utf-8")
    index_html = (static_dir / "index.html").read_text(encoding="utf-8")

    # Verify UI bugfixes are present
    assert "data\n    .map((d, i) => (d[key] != null" in app_js
    assert "const detailBlock = showPlain" in app_js
    assert "item.warning ?" in app_js
    assert 'method: id ? "PUT" : "POST"' in app_js
    assert "Wins / Losses" not in app_js
    assert "win rate" not in app_js
    assert "Actionable intelligence" not in index_html
    assert "Strategic takeaways" not in index_html
