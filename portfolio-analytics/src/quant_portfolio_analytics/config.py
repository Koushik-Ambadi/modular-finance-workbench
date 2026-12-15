"""Runtime configuration with no import-time filesystem mutation."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent.parent


def _normalize_root_path(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = raw.strip().rstrip("/")
    if not cleaned or cleaned == "/":
        return ""
    return cleaned if cleaned.startswith("/") else f"/{cleaned}"


@dataclass(frozen=True, slots=True)
class Settings:
    database_path: Path
    cache_stale_days: int = 4
    default_lookback_years: int = 5
    default_risk_free_rate: float = 0.06
    default_confidence_level: float = 0.95
    periods_per_year: int = 252
    root_path: str = ""


def get_settings() -> Settings:
    configured = os.getenv("QPA_DB_PATH")
    database_path = (
        Path(configured).expanduser()
        if configured
        else PROJECT_DIR / "data" / "portfolio-analytics.sqlite3"
    )
    root_path = _normalize_root_path(os.getenv("QPA_ROOT_PATH"))
    return Settings(database_path=database_path.resolve(), root_path=root_path)
