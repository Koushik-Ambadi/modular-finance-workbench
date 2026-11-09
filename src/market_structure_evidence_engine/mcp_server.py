"""Optional MCP adapter for the pure market-structure core."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .evaluation import analyze
from .models import (
    AnalysisRequest,
    HorizontalStructure,
    OHLCVBar,
    StructureDirection,
    ZoneConfiguration,
)
from .summary import summarize


@dataclass(frozen=True, slots=True)
class ServerConfig:
    """Network and transport settings for the thin MCP adapter."""

    transport: str = "stdio"
    host: str = "127.0.0.1"
    port: int = 8765


def get_server_config(environ: Mapping[str, str] | None = None) -> ServerConfig:
    """Read and validate runtime settings without mutating process state."""
    values = os.environ if environ is None else environ
    transport = values.get("MSEE_TRANSPORT", "stdio").strip().lower()
    if transport not in {"stdio", "streamable-http"}:
        raise ValueError("MSEE_TRANSPORT must be 'stdio' or 'streamable-http'")

    host = values.get("MSEE_HOST", "127.0.0.1").strip()
    if not host:
        raise ValueError("MSEE_HOST must not be empty")

    try:
        port = int(values.get("MSEE_PORT", "8765"))
    except ValueError as exc:
        raise ValueError("MSEE_PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise ValueError("MSEE_PORT must be between 1 and 65535")

    return ServerConfig(transport=transport, host=host, port=port)


def create_server(config: ServerConfig | None = None) -> Any:
    """Create the MCP server; requires the optional ``mcp`` dependency."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            "Install the 'mcp' optional dependency to run the MCP server"
        ) from exc

    runtime = config or ServerConfig()
    server = FastMCP(
        "modular-finance-market-structure",
        host=runtime.host,
        port=runtime.port,
        stateless_http=True,
        json_response=True,
    )

    @server.tool()
    def evaluate_market_structure(
        symbol: str,
        timeframe: str,
        direction: str,
        anchor_price: float,
        bars: list[dict[str, Any]],
        structure_id: str = "structure-1",
        atr_period: int = 14,
        zone_multiplier: float = 0.5,
    ) -> dict[str, object]:
        """Evaluate a supplied horizontal support/resistance zone against OHLCV bars."""
        parsed = tuple(
            OHLCVBar(
                timestamp=datetime.fromisoformat(str(row["timestamp"])),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row.get("volume", 0)),
            )
            for row in bars
        )
        config = ZoneConfiguration(atr_period=atr_period, multiplier=zone_multiplier)
        request = AnalysisRequest(
            symbol=symbol,
            timeframe=timeframe,
            structure=HorizontalStructure(
                structure_id=structure_id,
                direction=StructureDirection(direction),
                anchor_price=anchor_price,
            ),
            bars=parsed,
            zone_configurations=(config,),
        )
        return summarize(request, analyze(request))

    return server


def main() -> None:
    config = get_server_config()
    create_server(config).run(transport=config.transport)


if __name__ == "__main__":
    main()
