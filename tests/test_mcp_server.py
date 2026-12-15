from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from market_structure_evidence_engine.mcp_server import (
    ServerConfig,
    create_server,
    get_server_config,
)


def test_default_server_config_preserves_stdio_entry_point() -> None:
    assert get_server_config({}) == ServerConfig()


def test_http_server_config_is_environment_driven() -> None:
    assert get_server_config(
        {
            "MSEE_TRANSPORT": "streamable-http",
            "MSEE_HOST": "0.0.0.0",
            "MSEE_PORT": "9005",
        }
    ) == ServerConfig(transport="streamable-http", host="0.0.0.0", port=9005)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"MSEE_TRANSPORT": "sse"}, "MSEE_TRANSPORT"),
        ({"MSEE_HOST": "  "}, "MSEE_HOST"),
        ({"MSEE_PORT": "abc"}, "MSEE_PORT"),
        ({"MSEE_PORT": "70000"}, "MSEE_PORT"),
    ],
)
def test_invalid_server_config_is_rejected(
    values: dict[str, str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        get_server_config(values)


def _sample_bars() -> list[dict[str, object]]:
    base = datetime(2026, 1, 1, 9, 30, tzinfo=timezone.utc)
    return [
        {
            "timestamp": (base + timedelta(hours=i)).isoformat(),
            "open": 100.0 + i * 0.2,
            "high": 102.0 + i * 0.2,
            "low": 99.0 + i * 0.2,
            "close": 101.0 + i * 0.2,
            "volume": 1000.0 + i * 10,
        }
        for i in range(25)
    ]


def test_mcp_tool_evaluate_market_structure_horizontal() -> None:
    server = create_server()
    tool = server._tool_manager.get_tool("evaluate_market_structure")
    bars = _sample_bars()

    res = tool.fn(
        symbol="NIFTY",
        timeframe="1h",
        direction="support",
        anchor_price=100.0,
        bars=bars,
        structure_id="nifty-sup-1",
    )
    assert res["symbol"] == "NIFTY"
    assert res["structure"]["id"] == "nifty-sup-1"
    assert "proximity" in res
    assert "rejection_and_bounce" in res
    assert "trajectory" in res


def test_mcp_tool_evaluate_market_structure_trendline() -> None:
    server = create_server()
    tool = server._tool_manager.get_tool("evaluate_market_structure")
    bars = _sample_bars()

    res = tool.fn(
        symbol="NIFTY",
        timeframe="1h",
        structure_type="trendline",
        direction="support",
        structure_id="line-1",
        point_a={"timestamp": bars[0]["timestamp"], "price": 99.0},
        point_b={"timestamp": bars[15]["timestamp"], "price": 102.0},
        bars=bars,
    )
    assert res["structure"]["type"] == "trendline"
    assert "proximity" in res


def test_mcp_tool_evaluate_market_structure_zone() -> None:
    server = create_server()
    tool = server._tool_manager.get_tool("evaluate_market_structure")
    bars = _sample_bars()

    res = tool.fn(
        symbol="NIFTY",
        timeframe="1h",
        structure_type="zone",
        direction="support",
        price_low=98.0,
        price_high=102.0,
        bars=bars,
    )
    assert res["structure"]["type"] == "zone"


def test_mcp_tool_evaluate_structures_batch() -> None:
    server = create_server()
    tool = server._tool_manager.get_tool("evaluate_structures")
    bars = _sample_bars()

    structures = [
        {"id": "sup-1", "type": "horizontal", "direction": "support", "anchor_price": 100.0},
        {"id": "zone-1", "type": "zone", "direction": "support", "price_low": 99.5, "price_high": 100.5},
        {"id": "res-1", "type": "horizontal", "direction": "resistance", "anchor_price": 125.0},
    ]

    res = tool.fn(
        symbol="NIFTY",
        timeframe="1h",
        structures=structures,
        bars=bars,
    )
    assert res["symbol"] == "NIFTY"
    assert res["structures_count"] == 3
    assert len(res["structures"]) == 3
    assert len(res["confluence_clusters"]) >= 1
    assert res["nearest_support"] is not None
    assert res["nearest_resistance"] is not None


def test_mcp_tool_audit_trade_entry() -> None:
    server = create_server()
    tool = server._tool_manager.get_tool("audit_trade_entry")
    bars = _sample_bars()

    res = tool.fn(
        symbol="NIFTY",
        entry_price=105.0,
        entry_date="2026-01-02",
        bars=bars,
        structure_level=100.0,
        stated_reason="testing support at multi-year low",
    )
    assert res["symbol"] == "NIFTY"
    assert "diagnostics" in res
    assert "premise_verification" in res
    assert "factual_observations" in res


def test_mcp_tool_audit_trade_entry_custom_config() -> None:
    server = create_server()
    tool = server._tool_manager.get_tool("audit_trade_entry")
    bars = _sample_bars()

    res = tool.fn(
        symbol="NIFTY",
        entry_price=105.0,
        entry_date="2026-01-02",
        bars=bars,
        structure_level=100.0,
        stated_reason="testing support at low",
        range_windows=[10, 20],
        momentum_windows=[5, 10],
        upper_range_threshold=70.0,
    )
    assert res["symbol"] == "NIFTY"
    assert "diagnostics" in res
    assert "range_positions" in res["diagnostics"]
    assert "threshold_exceedances" in res["diagnostics"]
    assert "range_above_upper_threshold" in res["diagnostics"]["threshold_exceedances"]


def test_mcp_feedback_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_db = tmp_path / "mcp_feedback.sqlite3"
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(test_db))

    server = create_server()
    record_tool = server._tool_manager.get_tool("record_system_feedback")
    summary_tool = server._tool_manager.get_tool("get_system_feedback_summary")

    # 1. Record a bug from model audit
    bug_res = record_tool.fn(
        category="bug",
        title="Volume expansion NaN on flat volume",
        description="When 20-bar volume baseline is zero, ratio division raised ZeroDivisionError.",
        source="model_audit",
        endpoint="audit_trade_entry",
        priority="high",
        tags="audit, math, volume",
        metadata={"symbol": "NIFTY", "bars_count": 25},
    )
    assert bug_res["id"]
    assert bug_res["category"] == "bug"
    assert bug_res["status"] == "open"
    assert bug_res["priority"] == "high"

    # 2. Record a strategy idea
    strat_res = record_tool.fn(
        category="strategy",
        title="Multi-timeframe channel confluence",
        description="Explore parallel channel combined with regression channel on daily chart.",
        source="research_agent",
        tags="strategy, channels",
    )
    assert strat_res["category"] == "strategy"

    # 3. Get feedback summary
    summary = summary_tool.fn()
    assert summary["total_count"] == 2
    assert summary["active_bugs_count"] == 1
    assert summary["strategies_count"] == 1
    assert len(summary["recent_entries"]) == 2

    # 4. Filter by category
    bug_only = summary_tool.fn(category="bug")
    assert len(bug_only["recent_entries"]) == 1
    assert bug_only["recent_entries"][0]["category"] == "bug"


def test_mcp_record_portfolio_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "mcp_portfolio_exit.sqlite3"
    monkeypatch.setenv("FEEDBACK_DB_PATH", str(db_file))

    # Initialize minimal schema
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            """CREATE TABLE portfolios (
                id TEXT PRIMARY KEY,
                name TEXT,
                currency TEXT,
                created_at TEXT
            )"""
        )
        conn.execute(
            """CREATE TABLE lots (
                id TEXT PRIMARY KEY,
                portfolio_id TEXT,
                symbol TEXT,
                entry_date TEXT,
                quantity TEXT,
                entry_price TEXT,
                fees TEXT,
                note TEXT,
                asset_name TEXT
            )"""
        )
        conn.execute(
            """CREATE TABLE sales (
                id TEXT PRIMARY KEY,
                portfolio_id TEXT,
                symbol TEXT,
                sold_at TEXT,
                quantity TEXT,
                sale_price TEXT,
                fees TEXT,
                note TEXT,
                created_at TEXT,
                updated_at TEXT
            )"""
        )
        conn.execute(
            """CREATE TABLE market_bars (
                symbol TEXT,
                date TEXT,
                close REAL
            )"""
        )
        conn.execute(
            "INSERT INTO portfolios VALUES ('p-test-1', 'Test Portfolio', 'INR', '2026-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO lots VALUES ('l-1', 'p-test-1', 'TESTSYM.NS', '2026-01-10', '10.0', '100.0', '0.0', 'Initial lot', 'Test Asset')"
        )
        conn.commit()

    server = create_server()
    exit_tool = server._tool_manager.get_tool("record_portfolio_exit")
    context_tool = server._tool_manager.get_tool("get_portfolio_position_context")

    # Initial context: 10 units open
    ctx_before = context_tool.fn(symbol="TESTSYM.NS", portfolio_id="p-test-1")
    assert ctx_before["total_open_quantity"] == 10.0

    # Record exit of 4 units @ 125.0
    res = exit_tool.fn(
        symbol="TESTSYM.NS",
        quantity=4.0,
        sale_price=125.0,
        portfolio_id="p-test-1",
        note="Partial profit target reached",
    )

    assert res["status"] == "recorded"
    assert res["quantity_sold"] == 4.0
    assert res["sale_price"] == 125.0
    assert res["gross_proceeds"] == 500.0
    assert res["blended_entry_cost"] == 100.0
    assert res["realized_pnl"] == 100.0
    assert res["realized_pnl_percent"] == 25.0
    assert res["remaining_open_quantity"] == 6.0

    # Verify context after exit
    ctx_after = context_tool.fn(symbol="TESTSYM.NS", portfolio_id="p-test-1")
    assert ctx_after["total_open_quantity"] == 6.0
    assert len(ctx_after["sales"]) == 1


def test_http_server_config_proxy_and_path_standardization() -> None:
    cfg = get_server_config(
        {
            "MSEE_TRANSPORT": "streamable-http",
            "MSEE_HOST": "127.0.0.1",
            "MSEE_PORT": "8765",
            "MSEE_MCP_PATH": "mcp/",
            "MSEE_ALLOWED_HOSTS": "tunnel.example.com, mcp.example.com",
            "MSEE_ALLOWED_ORIGINS": "https://tunnel.example.com",
        }
    )
    assert cfg == ServerConfig(
        transport="streamable-http",
        host="127.0.0.1",
        port=8765,
        mcp_path="/mcp",
        allowed_hosts=("tunnel.example.com", "mcp.example.com"),
        allowed_origins=("https://tunnel.example.com",),
    )


def test_mcp_streamable_http_health_and_path_mount() -> None:
    from starlette.testclient import TestClient

    cfg = ServerConfig(
        transport="streamable-http",
        host="127.0.0.1",
        port=8765,
        mcp_path="/mcp",
        allowed_hosts=("tunnel.example.com",),
    )
    server = create_server(config=cfg)
    app = server.streamable_http_app()
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json() == {
            "status": "ok",
            "service": "market-structure-evidence-engine",
            "transport": "streamable-http",
            "mcp_path": "/mcp",
        }





