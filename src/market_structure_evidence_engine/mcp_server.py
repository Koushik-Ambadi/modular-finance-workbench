"""Optional MCP stdio adapter for the pure market-structure core."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .evaluation import analyze
from .models import AnalysisRequest, HorizontalStructure, OHLCVBar, StructureDirection, ZoneConfiguration
from .summary import summarize


def create_server() -> Any:
    """Create the MCP server; requires the optional ``mcp`` dependency."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError("Install the 'mcp' optional dependency to run the MCP server") from exc

    server = FastMCP("modular-finance-market-structure")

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
                open=float(row["open"]), high=float(row["high"]),
                low=float(row["low"]), close=float(row["close"]),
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
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
