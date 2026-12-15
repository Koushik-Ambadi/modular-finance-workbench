"""Console entry point for the local dashboard server."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

import uvicorn


from .config import _normalize_root_path


def _parse_bool(raw: str | None, default: bool = True) -> bool:
    if raw is None or not raw.strip():
        return default
    lowered = raw.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ValueError("QPA_PROXY_HEADERS must be a boolean")


@dataclass(frozen=True, slots=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8785
    root_path: str = ""
    proxy_headers: bool = True
    forwarded_allow_ips: str = "127.0.0.1"


def get_server_config(environ: Mapping[str, str] | None = None) -> ServerConfig:
    """Read and validate bind settings used by local and reverse-proxied launches."""
    values = os.environ if environ is None else environ
    host = values.get("QPA_HOST", "127.0.0.1").strip()
    if not host:
        raise ValueError("QPA_HOST must not be empty")
    try:
        port = int(values.get("QPA_PORT", "8785"))
    except ValueError as exc:
        raise ValueError("QPA_PORT must be an integer") from exc
    if not 1 <= port <= 65535:
        raise ValueError("QPA_PORT must be between 1 and 65535")
    root_path = _normalize_root_path(values.get("QPA_ROOT_PATH"))
    proxy_headers = _parse_bool(values.get("QPA_PROXY_HEADERS"), default=True)
    forwarded_allow_ips = values.get("QPA_FORWARDED_ALLOW_IPS", "127.0.0.1").strip() or "127.0.0.1"
    return ServerConfig(
        host=host,
        port=port,
        root_path=root_path,
        proxy_headers=proxy_headers,
        forwarded_allow_ips=forwarded_allow_ips,
    )


def _ensure_stdio_streams() -> None:
    """Guard against ``pythonw.exe`` / windowless hosts where stdout/stderr are None."""
    import sys

    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main() -> None:
    import sys

    _ensure_stdio_streams()
    config = get_server_config()
    use_colors = bool(getattr(sys.stdout, "isatty", lambda: False)())
    uvicorn.run(
        "quant_portfolio_analytics.api:app",
        host=config.host,
        port=config.port,
        root_path=config.root_path,
        proxy_headers=config.proxy_headers,
        forwarded_allow_ips=config.forwarded_allow_ips,
        use_colors=use_colors,
        reload=False,
        workers=1,
    )


if __name__ == "__main__":
    main()
