"""Console entry point for the local dashboard server."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

import uvicorn


@dataclass(frozen=True, slots=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8766


def get_server_config(environ: Mapping[str, str] | None = None) -> ServerConfig:
    """Read and validate bind settings used by local and container launches."""
    values = os.environ if environ is None else environ
    host = values.get("QPA_HOST", "127.0.0.1").strip()
    if not host:
        raise ValueError("QPA_HOST must not be empty")
    try:
        port = int(values.get("QPA_PORT", "8766"))
    except ValueError as exc:
        raise ValueError("QPA_PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise ValueError("QPA_PORT must be between 1 and 65535")
    return ServerConfig(host=host, port=port)


def main() -> None:
    config = get_server_config()
    uvicorn.run(
        "quant_portfolio_analytics.api:app",
        host=config.host,
        port=config.port,
        reload=False,
        workers=1,
    )


if __name__ == "__main__":
    main()
