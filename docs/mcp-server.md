# Market-structure MCP tool contract

Status: first MCP tool implemented for horizontal zones over stdio or Streamable HTTP; market-data adapters and broader metric families remain planned.
Created: 2026-11-07
Update trigger: tool inputs, output schema, transport, or analysis behavior changes.
Source of truth for: MCP boundary and compact response shape.
Does not own: metric formulas (see metrics/structure-evidence-catalog.md) or transport internals.

## User interaction

The initial tool accepts an instrument, timeframe, horizontal structure, ATR
settings and OHLCV bars supplied by its caller. API/local-file ingestion and
compatible stored-bar reuse are planned, not yet wired into MCP. The tool invokes
the deterministic Python core and returns one compact nested result. The tool
does not discover structures, fetch unrelated context, draw charts, recommend
trades, or decide what the evidence means.

The initial `evaluate_market_structure` tool accepts:

- symbol;
- timeframe, direction, anchor price and structure ID;
- timestamped OHLCV bars;
- optional ATR period and zone multiplier.

The next adapter increment will replace caller-supplied bars with provider or
local-file references, requested window/timeframes, and a reusable data cache.

The MCP host should construct this object from a short user prompt. Required
fields stay required; unknown conventions are never guessed silently.

## Compact result shape

Return one object (the MCP SDK structured result is the machine contract):

    {
      "symbol": "ABC",
      "data": {"source": "provider-id", "interval": "1d", "from": "…", "to": "…", "cache": "hit"},
      "evaluations": [{
        "structure": {"id": "r1", "type": "horizontal_zone", "timeframe": "1d", "geometry": {"anchor": 100, "lower": 98.7, "upper": 101.3}},
        "observations": {
          "interactions": {"touch_count": 4, "from_above": 2, "from_below": 2, "median_gap_bars": 8},
          "reactions": {"horizon_bars": 5, "favorable_move_atr": {"median": 1.2, "count": 3}, "adverse_move_atr": {"median": 0.4, "count": 3}},
          "boundary_behavior": {"outside_closes": 2, "returns_within_horizon": 1, "retests": 1},
          "candles": {"touch_count": 4, "median_body_ratio": 0.31, "median_relative_volume": 1.4},
          "context": {"atr": 1.8, "realized_volatility": 0.24, "momentum_return": 0.06, "benchmark_relative_return": 0.02}
        }
      }],
      "methods": ["sr-zone-atr-wilder-v1", "touch-event-v1"],
      "limitations": ["One event has an incomplete forward horizon."]
    }

The current compact result includes reference close, latest zone bounds,
interaction episode/count/side/gap measures, outside-close count, ATR, ATR
percent, 20-bar return, latest volume and volume relative to up to 20 prior
bars. Method IDs point to the documentation. Reaction excursions, retests,
benchmark-relative performance and empirical breakout validity are not yet
implemented. Do not add prose descriptions, duplicated text/CSV payloads,
confidence scores, buy/sell labels, or aggregate structure strength.

## MCP and Python boundary

Keep the market calculation callable without an MCP process. The MCP entry
point translates the request to typed domain inputs, calls the core, and maps
its result to the single compact response schema. The provider/local-file
adapter and compatible cache sit outside the pure calculation modules.

The [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
documents typed tools and schema-based arguments; it is the leading candidate
for the adapter, subject to pinned-version and runtime review at implementation
time. The [MCP tool specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
defines the structuredContent result and recommends a serialized text block for
backwards compatibility. These are two protocol representations of the same
compact result object, not separate payload schemas or data formats. Local stdio
is the simplest personal MCP-host connection; Streamable HTTP can be added as
a deployment transport without changing the analysis contract. Any server must
keep its data root explicit, reject paths outside the configured data boundary
if local-file access is exposed, and avoid returning raw source rows unless
requested.

The same server supports local stdio and Streamable HTTP without changing the
tool schema. Stdio remains the default for direct MCP-host subprocess launches.
Set `MSEE_TRANSPORT=streamable-http`, `MSEE_HOST`, and `MSEE_PORT` to expose the
HTTP endpoint at `/mcp`; the Windows launcher defaults to
`http://127.0.0.1:8765/mcp`. Binding to loopback is the trusted local default.
Container deployment can bind `0.0.0.0`, but public hostname, authentication,
TLS, proxy, and MCP host/origin allow-list policy remain a later deployment
gate. Install with `pip install -e .[mcp]`, then run `market-structure-mcp`.
