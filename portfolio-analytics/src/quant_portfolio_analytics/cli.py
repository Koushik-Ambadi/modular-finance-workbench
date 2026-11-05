"""Console entry point for the local dashboard server."""

from __future__ import annotations

import uvicorn


def main() -> None:
    uvicorn.run(
        "quant_portfolio_analytics.api:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        workers=1,
    )


if __name__ == "__main__":
    main()
