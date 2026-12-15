from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from market_structure_evidence_engine.mcp_server import (
    SERVER_INSTRUCTIONS,
    _load_bars_from_db,
    create_server,
)


def _make_bar_dicts(
    n: int = 120,
    *,
    base_price: float = 100.0,
    step: float = 0.25,
    spread: float = 1.5,
    volume: float = 2000.0,
    start: datetime | None = None,
) -> list[dict[str, Any]]:
    t0 = start or datetime(2025, 1, 1, 9, 15, tzinfo=timezone.utc)
    rows: list[dict[str, Any]] = []
    for i in range(n):
        c = base_price + i * step + ((i % 7) - 3) * 0.4
        rows.append(
            {
                "timestamp": (t0 + timedelta(days=i)).isoformat(),
                "open": c - spread * 0.2 if spread > 0 else c,
                "high": c + spread,
                "low": c - spread,
                "close": c,
                "volume": volume + (i % 5) * 100.0 if volume > 0 else 0.0,
            }
        )
    return rows


def _seed_temp_portfolio_db(db_path: Path) -> None:
    """Create an isolated SQLite DB with equity, .BO NAV MF, IPO lot, and commodity bars."""
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE portfolios (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                benchmark_symbol TEXT NOT NULL DEFAULT '^NSEI',
                currency TEXT NOT NULL DEFAULT 'INR',
                description TEXT NOT NULL DEFAULT '',
                group_name TEXT NOT NULL DEFAULT 'General',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE lots (
                id TEXT PRIMARY KEY,
                portfolio_id TEXT NOT NULL,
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
            CREATE TABLE sales (
                id TEXT PRIMARY KEY,
                portfolio_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                sold_at TEXT NOT NULL,
                quantity TEXT NOT NULL,
                sale_price TEXT NOT NULL,
                fees TEXT NOT NULL DEFAULT '0',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE alerts (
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
            CREATE TABLE feedback (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'model_finding',
                endpoint TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'open',
                tags TEXT NOT NULL DEFAULT '',
                resolution_note TEXT NOT NULL DEFAULT '',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE market_bars (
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
                PRIMARY KEY (symbol, interval, adjusted, date)
            );
            """
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO portfolios VALUES ('p1', 'Main INR', '^NSEI', 'INR', '', 'Core', ?, ?)",
            (now_iso, now_iso),
        )
        # Equity position with 2 lots and 1 FIFO partial sale
        conn.execute(
            "INSERT INTO lots VALUES ('lot-eq-1', 'p1', 'BEL.NS', 'Bharat Electronics', '2025-02-01', '10', '300.0', '10.0', 'Support buy', ?, ?)",
            (now_iso, now_iso),
        )
        conn.execute(
            "INSERT INTO lots VALUES ('lot-eq-2', 'p1', 'BEL.NS', 'Bharat Electronics', '2025-04-01', '10', '400.0', '0.0', 'Add on pullback', ?, ?)",
            (now_iso, now_iso),
        )
        conn.execute(
            "INSERT INTO sales VALUES ('sale-eq-1', 'p1', 'BEL.NS', '2025-05-01T10:00:00+00:00', '10', '350.0', '0.0', 'Partial trim', ?, ?)",
            (now_iso, now_iso),
        )

        # .BO Mutual Fund NAV lot (zero volume, flat high==low)
        conn.execute(
            "INSERT INTO lots VALUES ('lot-mf-1', 'p1', '0P0000XV5C.BO', 'Direct Growth MF', '2025-02-01', '50', '80.0', '0.0', 'SIP tranche', ?, ?)",
            (now_iso, now_iso),
        )

        # IPO lot before first market bar (look-ahead bias test)
        conn.execute(
            "INSERT INTO lots VALUES ('lot-ipo-1', 'p1', 'RKSWAMY.NS', 'R K Swamy', '2024-03-11', '20', '288.0', '0.0', 'IPO allotment', ?, ?)",
            (now_iso, now_iso),
        )

        # Seed 600 adjusted=1 bars + 600 adjusted=0 bars for BEL.NS to test adjusted=1 & newest-N ordering
        t0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
        for i in range(600):
            dt_str = (t0 + timedelta(days=i)).date().isoformat()
            c_adj = 250.0 + i * 0.4 + ((i % 9) - 4) * 0.8
            c_unadj = 9999.0  # unmistakable sentinel if unadjusted bars leak!
            conn.execute(
                "INSERT INTO market_bars VALUES (?, '1d', 1, ?, ?, ?, ?, ?, ?, 'yahoo-adjusted-v1', ?)",
                ("BEL.NS", dt_str, c_adj - 0.5, c_adj + 2.0, c_adj - 2.0, c_adj, 50000.0 + i * 50, now_iso),
            )
            conn.execute(
                "INSERT INTO market_bars VALUES (?, '1d', 0, ?, ?, ?, ?, ?, ?, 'yahoo-raw-v1', ?)",
                ("BEL.NS", dt_str, c_unadj, c_unadj, c_unadj, c_unadj, 100.0, now_iso),
            )

        # Seed 80 NAV bars for 0P0000XV5C.BO (high == low == close, volume == 0)
        t_mf = datetime(2025, 1, 1, tzinfo=timezone.utc)
        for i in range(80):
            dt_str = (t_mf + timedelta(days=i)).date().isoformat()
            nav = 80.0 + i * 0.15
            conn.execute(
                "INSERT INTO market_bars VALUES (?, '1d', 1, ?, ?, ?, ?, ?, 0.0, 'yahoo-adjusted-v1', ?)",
                ("0P0000XV5C.BO", dt_str, nav, nav, nav, nav, now_iso),
            )

        # Seed RKSWAMY.NS bars starting strictly AFTER 2024-03-11 (starting 2024-03-12)
        t_ipo = datetime(2024, 3, 12, tzinfo=timezone.utc)
        for i in range(50):
            dt_str = (t_ipo + timedelta(days=i)).date().isoformat()
            c = 280.0 - i * 0.5
            conn.execute(
                "INSERT INTO market_bars VALUES (?, '1d', 1, ?, ?, ?, ?, ?, 15000.0, 'yahoo-adjusted-v1', ?)",
                ("RKSWAMY.NS", dt_str, c, c + 3.0, c - 3.0, c, now_iso),
            )

        conn.commit()


def test_describe_and_query_market_metrics_composable_and_sizing() -> None:
    server = create_server()
    desc_tool = server._tool_manager.get_tool("describe_market_metrics")
    query_tool = server._tool_manager.get_tool("query_market_metrics")

    # 1. Discovery
    all_meta = desc_tool.fn()
    assert "groups" in all_meta and "metrics" in all_meta and "specialized_tools" in all_meta
    assert "sma" in all_meta["metrics"]
    only_group = desc_tool.fn(group="momentum_volatility")
    assert list(only_group["groups"].keys()) == ["momentum_volatility"]
    assert "rsi" in only_group["metrics"]
    only_metric = desc_tool.fn(metric="sma")
    assert list(only_metric["metrics"].keys()) == ["sma"]

    bars_a = _make_bar_dicts(120, base_price=100.0, step=0.3)
    bars_b = _make_bar_dicts(120, base_price=200.0, step=-0.2)

    # 2. Individual metric with custom params
    q_ind = query_tool.fn(
        symbols="SYMA.NS",
        metrics="sma",
        params={"sma": {"periods": [20, 30]}},
        bars=bars_a,
        detail_level="compact",
    )
    assert set(q_ind["results"]["SYMA.NS"]["metrics"].keys()) == {"sma"}
    assert set(q_ind["results"]["SYMA.NS"]["metrics"]["sma"]["periods"].keys()) == {"20", "30"}

    # 3. Single group
    q_grp = query_tool.fn(
        symbols="SYMA.NS",
        groups="momentum_volatility",
        bars=bars_a,
    )
    assert "rsi" in q_grp["results"]["SYMA.NS"]["metrics"]
    assert "atr" in q_grp["results"]["SYMA.NS"]["metrics"]

    # 4. Multi-group
    q_multi_grp = query_tool.fn(
        symbols="SYMA.NS",
        groups=["price_trend", "candles_compression"],
        bars=bars_a,
    )
    assert "price_summary" in q_multi_grp["results"]["SYMA.NS"]["metrics"]
    assert "candle_anatomy" in q_multi_grp["results"]["SYMA.NS"]["metrics"]

    # 5. Mixed groups + metrics
    q_mixed = query_tool.fn(
        symbols="SYMA.NS",
        groups=["candles_compression"],
        metrics=["rsi", "volume_ratio"],
        bars=bars_a,
    )
    m_keys = set(q_mixed["results"]["SYMA.NS"]["metrics"].keys())
    assert {"candle_anatomy", "narrow_range", "rsi", "volume_ratio"} <= m_keys

    # 6. Multi-symbol batching with hoisted cross_asset_correlation
    q_batch = query_tool.fn(
        symbols=["SYMA.NS", "SYMB.NS"],
        groups=["price_trend", "relative_cross_asset"],
        bars={"SYMA.NS": bars_a, "SYMB.NS": bars_b},
        params={"rolling_correlation": {"window": 40}},
    )
    assert "cross_asset_correlation" in q_batch
    assert q_batch["cross_asset_correlation"]["matrix"]["SYMA.NS"]["SYMB.NS"] is not None
    assert "SYMA.NS" in q_batch["results"] and "SYMB.NS" in q_batch["results"]

    # 7. Compact vs Full payload size check
    q_compact = query_tool.fn(symbols="SYMA.NS", groups=["price_trend", "momentum_volatility"], bars=bars_a, detail_level="compact")
    q_full = query_tool.fn(symbols="SYMA.NS", groups=["price_trend", "momentum_volatility"], bars=bars_a, detail_level="full")
    assert len(json.dumps(q_compact)) < len(json.dumps(q_full))


def test_db_bar_autoload_adjusted_newest_and_hoisted_evaluate_structures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "bars_test.sqlite3"
    _seed_temp_portfolio_db(db_file)
    monkeypatch.setenv("MSEE_BARS_DB_PATH", str(db_file))
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(db_file))

    # Direct _load_bars_from_db check: 600 adjusted=1 + 600 adjusted=0 rows exist -> must return newest 100 adjusted=1 rows only
    bars_loaded, prov = _load_bars_from_db("BEL.NS", interval="1d", adjusted=True, limit=100)
    assert len(bars_loaded) == 100
    assert prov["adjusted"] is True
    assert prov["bar_count"] == 100
    # Ensure no 9999.0 unadjusted rows leaked and dates are strictly increasing newest 100
    assert all(b.close < 1000.0 for b in bars_loaded)
    dates = [b.timestamp.date() for b in bars_loaded]
    assert dates == sorted(set(dates))
    expected_latest = (datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(days=599)).date().isoformat()
    assert prov["latest_bar"] == expected_latest

    # evaluate_structures auto-loads from DB, hoists bar_context once, attaches requested metrics
    server = create_server()
    eval_tool = server._tool_manager.get_tool("evaluate_structures")
    res = eval_tool.fn(
        symbol="BEL.NS",
        lookback_bars=120,
        structures=[
            {"id": "s1", "type": "horizontal", "direction": "support", "anchor_price": 460.0},
            {"id": "s2", "type": "horizontal", "direction": "resistance", "anchor_price": 495.0},
            {"id": "s3", "type": "zone", "direction": "support", "price_low": 455.0, "price_high": 465.0},
        ],
        metrics=["rsi"],
        detail_level="compact",
    )
    assert res["bar_context"] is not None
    assert res["structures_count"] == 3
    for s in res["structures"]:
        assert "structural_diagnostics" not in s
    assert "rsi" in res["requested_metrics"]
    assert res["provenance"]["adjusted"] is True
    assert res["provenance"]["bar_count"] == 120


def test_audit_lot_entry_lookahead_rejection_and_configurable_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "lot_audit.sqlite3"
    _seed_temp_portfolio_db(db_file)
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(db_file))
    monkeypatch.setenv("MSEE_BARS_DB_PATH", str(db_file))

    server = create_server()
    audit_lot_tool = server._tool_manager.get_tool("audit_lot_entry")

    # Pre-listing IPO lot ('lot-ipo-1': 2024-03-11, bars start 2024-03-12) MUST raise ValueError!
    with pytest.raises(ValueError, match="look-ahead bias"):
        audit_lot_tool.fn(lot_id="lot-ipo-1")

    # Regular lot ('lot-eq-2': 2025-04-01) with custom DiagnosticConfig params succeeds
    res = audit_lot_tool.fn(
        lot_id="lot-eq-2",
        range_windows=[20, 60],
        momentum_windows=[5, 20],
        sma_periods=[20, 50],
        upper_range_threshold=75.0,
        detail_level="compact",
    )
    assert res["symbol"] == "BEL.NS"
    assert res["entry_date"] == "2025-04-01"
    assert set(res["diagnostics"]["range_positions"].keys()) == {"20", "60"}
    assert "factual_observations" not in res
    assert res["provenance"]["latest_bar"] <= "2025-04-01"


def test_scan_active_portfolio_and_position_context_bo_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "portfolio_scan.sqlite3"
    _seed_temp_portfolio_db(db_file)
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(db_file))
    monkeypatch.setenv("MSEE_BARS_DB_PATH", str(db_file))

    server = create_server()
    pos_tool = server._tool_manager.get_tool("get_portfolio_position_context")
    scan_tool = server._tool_manager.get_tool("scan_active_portfolio_structure_snapshot")

    # BEL.NS: lot1=10@300+10fees (sold in FIFO), lot2=10@400 -> open FIFO cost = 400.0
    bel_ctx = pos_tool.fn(symbol="BEL.NS")
    assert bel_ctx["total_open_quantity"] == pytest.approx(10.0)
    assert bel_ctx["blended_cost_basis"] == pytest.approx(400.0)
    assert bel_ctx["price_source"] == "yahoo-adjusted-v1"
    assert bel_ctx["adjusted"] is True
    assert bel_ctx["breakeven_required_pct"] is not None
    assert bel_ctx["holding_days"] is not None

    # 0P0000XV5C.BO: zero-volume NAV mutual fund guard
    mf_ctx = pos_tool.fn(symbol="0P0000XV5C.BO")
    assert mf_ctx["is_nav_instrument"] is True
    assert mf_ctx["has_volume_data"] is False
    assert mf_ctx["zero_volume_bar_count_20d"] == 20

    # Batch scan across all 3 open positions (BEL.NS, 0P0000XV5C.BO, RKSWAMY.NS)
    snap = scan_tool.fn(portfolio_id="p1", lookback_bars=300)
    assert snap["open_position_count"] == 3
    by_sym = {p["symbol"]: p for p in snap["positions"]}

    bel_scan = by_sym["BEL.NS"]
    assert bel_scan["technicals"]["rsi"]["rsi"] is not None
    assert bel_scan["technicals"]["volume_ratio"]["volume_ratio"] is not None
    assert bel_scan["swing_structures"] is not None
    assert "swing_20d_high" in bel_scan["swing_structures"]
    assert "hold_rate" in bel_scan["swing_structures"]["swing_20d_high"]

    mf_scan = by_sym["0P0000XV5C.BO"]
    assert mf_scan["technicals"]["volume_guards"]["is_nav_instrument"] is True
    assert mf_scan["technicals"]["volume_guards"]["has_volume_data"] is False
    assert mf_scan["technicals"]["volume_ratio"]["volume_ratio"] is None
    assert mf_scan["swing_structures"] is None
    assert "nav_or_zero_atr_skipped_swing_structure_zones" in mf_scan["limitations"]


def test_all_19_tools_registered_and_specialized_tools_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "all_tools.sqlite3"
    _seed_temp_portfolio_db(db_file)
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(db_file))
    monkeypatch.setenv("MSEE_BARS_DB_PATH", str(db_file))

    server = create_server()
    expected_13_legacy = {
        "evaluate_market_structure",
        "evaluate_structures",
        "audit_trade_entry",
        "audit_lot_entry",
        "get_range_extrema_diagnostics",
        "evaluate_breakout_profile",
        "analyze_macro_cycle",
        "get_portfolio_position_context",
        "record_portfolio_exit",
        "create_investment_alert",
        "evaluate_investment_alerts",
        "record_system_feedback",
        "get_system_feedback_summary",
    }
    expected_6_new = {
        "describe_market_metrics",
        "query_market_metrics",
        "compute_conditional_excursion_distribution",
        "evaluate_cross_market_commodity_parity",
        "compute_position_payoff_ladder",
        "scan_active_portfolio_structure_snapshot",
    }
    registered = set(server._tool_manager._tools.keys())
    assert expected_13_legacy <= registered
    assert expected_6_new <= registered

    # Exercise the 3 pure-domain new MCP tools
    exc_tool = server._tool_manager.get_tool("compute_conditional_excursion_distribution")
    exc_res = exc_tool.fn(
        symbol="BEL.NS",
        condition="rsi_gte",
        threshold=60.0,
        min_gap_bars=10,
        horizons=[5, 10],
        race={"horizon": 10, "target_pct": 2.0, "pullback_sma": 20},
    )
    assert exc_res["symbol"] == "BEL.NS"
    assert "horizons" in exc_res and "first_hit_race" in exc_res

    par_tool = server._tool_manager.get_tool("evaluate_cross_market_commodity_parity")
    gold_b = _make_bar_dicts(40, base_price=2800.0, step=2.0)
    silver_b = _make_bar_dicts(40, base_price=35.0, step=0.05)
    fx_b = _make_bar_dicts(40, base_price=85.0, step=0.02)
    par_res = par_tool.fn(
        gold_bars=gold_b,
        fx_bars=fx_b,
        silver_bars=silver_b,
        lookback_bars=40,
        truncated_window_bars=15,
    )
    assert "landed_parity" in par_res and "gsr" in par_res and "drawdowns" in par_res

    pay_tool = server._tool_manager.get_tool("compute_position_payoff_ladder")
    pay_res = pay_tool.fn(
        symbol="BEL.NS",
        milestone_levels=[{"label": "t1", "price": 520.0}],
        intended_stop_price=450.0,
    )
    assert pay_res["position_snapshot"]["open_quantity"] == pytest.approx(10.0)
    assert pay_res["position_snapshot"]["cost_basis"] == pytest.approx(400.0)
    assert pay_res["execution_order_buffer"] is not None


def test_prj001_compliance_across_schemas_resources_and_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "prj001.sqlite3"
    _seed_temp_portfolio_db(db_file)
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(db_file))
    monkeypatch.setenv("MSEE_BARS_DB_PATH", str(db_file))

    server = create_server()

    # Prohibited qualitative / decision keys & adjectives in software output payloads
    prohibited_keys = {"failure_risk", "is_confirmed_breakout", "favorable_bounce_ratio", "verdicts"}
    prohibited_words_re = re.compile(
        r"\b(healthy|constructive|favorable|mediocre|stellar|bullish_verdict|bearish_verdict|reject_verdict)\b",
        re.IGNORECASE,
    )
    # Check standalone decision/quality words in tool outputs (excluding allowed field names like holding_days, hold_rate, buy_limit_price, sell_limit_price, or explicit PRJ-001 disclaimer strings)
    prohibited_output_words_re = re.compile(
        r"\b(good|bad|healthy|constructive|favorable|mediocre|stellar|strong|weak)\b",
        re.IGNORECASE,
    )

    # 1. Inspect tool descriptions & parameter schemas
    for name, tool in server._tool_manager._tools.items():
        desc = getattr(tool, "description", "") or ""
        assert not prohibited_words_re.search(desc), f"PRJ-001 violation in {name} description: {desc}"
        schema_str = json.dumps(getattr(tool, "parameters", {}) or {})
        assert not prohibited_words_re.search(schema_str), f"PRJ-001 violation in {name} schema"

    # 2. Inspect SERVER_INSTRUCTIONS & resources (excluding negative PRJ-001 boundary statement)
    assert not prohibited_words_re.search(SERVER_INSTRUCTIONS)

    # 3. Inspect live tool outputs
    outputs_to_check = [
        server._tool_manager.get_tool("describe_market_metrics").fn(),
        server._tool_manager.get_tool("query_market_metrics").fn(symbols="BEL.NS", groups="all"),
        server._tool_manager.get_tool("evaluate_structures").fn(
            symbol="BEL.NS",
            structures=[{"id": "s1", "type": "horizontal", "direction": "support", "anchor_price": 460.0}],
        ),
        server._tool_manager.get_tool("evaluate_breakout_profile").fn(
            symbol="BEL.NS", candidate_levels=[450.0, 490.0]
        ),
        server._tool_manager.get_tool("get_range_extrema_diagnostics").fn(symbol="BEL.NS"),
        server._tool_manager.get_tool("analyze_macro_cycle").fn(symbol_or_index="BEL.NS", period_years=2),
        server._tool_manager.get_tool("compute_conditional_excursion_distribution").fn(symbol="BEL.NS"),
        server._tool_manager.get_tool("compute_position_payoff_ladder").fn(symbol="BEL.NS"),
        server._tool_manager.get_tool("scan_active_portfolio_structure_snapshot").fn(portfolio_id="p1"),
    ]

    def _walk_check(obj: Any, path: str = "") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k not in prohibited_keys, f"Prohibited PRJ-001 key {k} at {path}"
                _walk_check(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, item in enumerate(obj):
                _walk_check(item, f"{path}[{idx}]")
        elif isinstance(obj, str):
            # Ignore stated_theses user notes or explicit PRJ-001 disclaimer strings
            if "do not constitute" in obj or "not constitute trading signals" in obj:
                return
            assert not prohibited_output_words_re.search(obj), (
                f"Prohibited PRJ-001 qualitative word in string at {path}: {obj!r}"
            )

    for idx, payload in enumerate(outputs_to_check):
        _walk_check(payload, path=f"tool_output[{idx}]")


def test_http_portfolio_backend_and_legacy_13_tools_compat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify HttpPortfolioBackend <-> FastAPI TestClient delegation and all 13 legacy MCP tools."""
    fastapi_testclient = pytest.importorskip("fastapi.testclient")
    qpa_api = pytest.importorskip("quant_portfolio_analytics.api")
    qpa_cfg = pytest.importorskip("quant_portfolio_analytics.config")

    from market_structure_evidence_engine.portfolio_backend import HttpPortfolioBackend

    db_file = tmp_path / "http_e2e.sqlite3"
    _seed_temp_portfolio_db(db_file)
    monkeypatch.setenv("MSEE_BARS_DB_PATH", str(db_file))
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(db_file))

    app = qpa_api.create_app(qpa_cfg.Settings(database_path=db_file), seed_demo=False)
    with fastapi_testclient.TestClient(app) as client:
        backend = HttpPortfolioBackend("http://testserver")
        monkeypatch.setattr(backend, "_client", lambda: client)

        server = create_server(backend=backend)
        tm = server._tool_manager

        # 1. get_portfolio_position_context via HTTP API
        bel_ctx = tm.get_tool("get_portfolio_position_context").fn(symbol="BEL.NS")
        assert bel_ctx["total_open_quantity"] == pytest.approx(10.0)
        assert bel_ctx["blended_cost_basis"] == pytest.approx(400.0)
        assert bel_ctx["adjusted"] is True
        assert bel_ctx["breakeven_required_pct"] is not None

        # 2. scan_active_portfolio_structure_snapshot via HTTP /api/portfolios/open-positions
        snap = tm.get_tool("scan_active_portfolio_structure_snapshot").fn(portfolio_id="p1")
        assert snap["open_position_count"] == 3

        # 3. record_portfolio_exit with portfolio_id=None (unique-portfolio resolution)
        exit_res = tm.get_tool("record_portfolio_exit").fn(
            symbol="BEL.NS",
            quantity=2.0,
            sale_price=450.0,
            note="E2E partial trim",
        )
        assert exit_res["status"] == "recorded"
        assert exit_res["remaining_open_quantity"] == pytest.approx(8.0)

        # 4. create_investment_alert (trailing_stop & consecutive_breaches) + evaluate_investment_alerts
        al1 = tm.get_tool("create_investment_alert").fn(
            symbol="BEL.NS",
            trigger_type="price_above",
            target_value=400.0,
            action_message="BEL above 400 threshold",
        )
        assert al1["status"] == "active"
        al_eval = tm.get_tool("evaluate_investment_alerts").fn(symbol="BEL.NS")
        assert al_eval["total_evaluated"] >= 1
        assert al_eval["triggered_count"] >= 1

        # 5. record_system_feedback + get_system_feedback_summary via HTTP API
        fb = tm.get_tool("record_system_feedback").fn(
            category="feature",
            title="HTTP backend E2E verification",
            description="Verified HttpPortfolioBackend round-trip",
        )
        assert fb["id"]
        fb_sum = tm.get_tool("get_system_feedback_summary").fn()
        assert fb_sum["total_count"] >= 1

        # 6. Remaining legacy tools: evaluate_market_structure, evaluate_structures,
        # audit_trade_entry, audit_lot_entry, get_range_extrema_diagnostics,
        # evaluate_breakout_profile, analyze_macro_cycle
        ms_legacy = tm.get_tool("evaluate_market_structure").fn(
            symbol="BEL.NS", anchor_price=460.0, legacy_compat=True
        )
        assert "observations" in ms_legacy
        assert "favorable_bounce_ratio" in ms_legacy["rejection_and_bounce"]["forward_reactions"]

        ms_multi = tm.get_tool("evaluate_structures").fn(
            symbol="BEL.NS",
            structures=[{"id": "s1", "type": "horizontal", "direction": "support", "anchor_price": 460.0}],
        )
        assert ms_multi["structures_count"] == 1

        ae = tm.get_tool("audit_trade_entry").fn(
            symbol="BEL.NS", entry_price=400.0, entry_date="2025-04-01"
        )
        assert ae["symbol"] == "BEL.NS"

        al_lot = tm.get_tool("audit_lot_entry").fn(lot_id="lot-eq-2")
        assert al_lot["symbol"] == "BEL.NS"

        ext = tm.get_tool("get_range_extrema_diagnostics").fn(symbol="BEL.NS")
        assert "extrema_52w" in ext

        bo = tm.get_tool("evaluate_breakout_profile").fn(
            symbol="BEL.NS", candidate_levels=[450.0]
        )
        assert "breakout_evaluations" in bo

        mc = tm.get_tool("analyze_macro_cycle").fn(symbol_or_index="BEL.NS", period_years=2)
        assert "yearly_performance" in mc

