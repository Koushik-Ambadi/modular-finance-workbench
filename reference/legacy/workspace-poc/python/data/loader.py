#python/data/loader.py

# ============================================================
#  STRUCTURAL EVALUATION ENGINE — LOADER
#  Handles OHLCV loading + Groww weekly candle alignment.
#
#  GROWW WEEKLY NOTE:
#  Groww groups candles Mon 09:15 → Fri 15:30 IST.
#  This matches standard Mon-anchored weekly resampling.
#  We resample daily → weekly on W-MON so bar boundaries
#  match what you see on Groww's weekly chart.
# ============================================================

from __future__ import annotations
import os
import pandas as pd

STANDARD_COLUMNS = ["datetime", "open", "high", "low", "close", "volume"]
PRICE_COLUMNS    = ["open", "high", "low", "close"]
DATA_DIR         = "data"

# Groww-aligned week anchor (Monday open → Friday close)
GROWW_WEEK_ANCHOR = "W-MON"


# ── RAW DAILY LOADER ────────────────────────────────────────

def load_ohlcv(
    ticker: str,
    period: str = "max",
    interval: str = "1d",
    start: str | None = None,
    end: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """
    Load daily OHLCV from yfinance with local CSV cache.
    Always returns daily data — resampling is a separate step.
    """
    import yfinance as yf

    os.makedirs(DATA_DIR, exist_ok=True)
    cache_key = f"{ticker}_{interval}_{period}"
    file_path  = f"{DATA_DIR}/{cache_key}.csv"

    if not force_refresh and os.path.exists(file_path):
        df = pd.read_csv(file_path, parse_dates=["datetime"])
        return _slice_dates(df, start, end)

    raw = yf.download(
        tickers=ticker,
        start=start,
        end=end,
        period=period,
        interval=interval,
        auto_adjust=False,
        prepost=False,
        threads=False,
        progress=False,
    )

    if raw is None or raw.empty:
        return _empty_frame()

    df = _clean(raw)
    df.to_csv(file_path, index=False)
    return _slice_dates(df, start, end)


# ── RESAMPLER ────────────────────────────────────────────────

def resample_to_timeframe(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """
    Resample a daily DataFrame to the requested timeframe.

    Supported: "1d", "1W", "1M"
    "1W" uses Monday-anchored weeks to match Groww's weekly candles.

    For intraday timeframes (1h, 4h, etc.) you need intraday source data —
    pass interval="1h" to load_ohlcv first, then resample here.
    """
    if timeframe == "1d":
        return df.copy()

    rule = _timeframe_to_rule(timeframe)

    df_indexed = df.set_index("datetime")

    resampled = df_indexed.resample(rule, label="left", closed="left").agg({
        "open":   "first",
        "high":   "max",
        "low":    "min",
        "close":  "last",
        "volume": "sum",
    }).dropna(subset=PRICE_COLUMNS)

    resampled = resampled.reset_index().rename(columns={"index": "datetime"})
    resampled = resampled.sort_values("datetime").reset_index(drop=True)
    resampled["idx"] = resampled.index

    return resampled


def _timeframe_to_rule(tf: str) -> str:
    raw = str(tf).strip()

    if raw in {"1W", "1w"}:
        return GROWW_WEEK_ANCHOR
    if raw == "1M":
        return "MS"
    if raw in {"1D", "1d"}:
        return "D"
    if raw in {"1H", "1h"}:
        return "1h"
    if raw in {"4H", "4h"}:
        return "4h"
    if raw in {"15m"}:
        return "15min"
    if raw in {"5m"}:
        return "5min"
    if raw in {"1m"}:
        return "1min"

    import re

    match = re.fullmatch(r"(\d+)\s*([WwDdHhMm])", raw)
    if not match:
        raise ValueError("Unsupported timeframe '%s'. Supported examples: 1D, 1W, 5W, 1M, 4h, 15m." % raw)

    size = int(match.group(1))
    unit = match.group(2)

    if unit in {"W", "w"}:
        return f"{size}W-MON"
    if unit == "M":
        return f"{size}MS"
    if unit in {"D", "d"}:
        return f"{size}D"
    if unit in {"H", "h"}:
        return f"{size}H"
    if unit == "m":
        return f"{size}min"

    raise ValueError(f"Unsupported timeframe '{raw}'.")


# ── DATE SLICING ─────────────────────────────────────────────

def _slice_dates(df: pd.DataFrame, start: str | None, end: str | None) -> pd.DataFrame:
    if start:
        df = df[df["datetime"] >= pd.Timestamp(start)]
    if end:
        df = df[df["datetime"] <= pd.Timestamp(end)]
    return df.reset_index(drop=True)


# ── CLEANING ─────────────────────────────────────────────────

def _clean(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df.columns = [c.lower().strip() for c in df.columns]

    # Normalize datetime
    if df.index.name or isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index()
        df = df.rename(columns={df.columns[0]: "datetime"})

    df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce", utc=False)
    df = df.dropna(subset=["datetime"])

    # Rename adj close if present
    if "adj close" in df.columns:
        df = df.rename(columns={"adj close": "adj_close"})

    for col in PRICE_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["volume"] = pd.to_numeric(df.get("volume", 0), errors="coerce").fillna(0)
    df = df.dropna(subset=PRICE_COLUMNS)
    df = df.sort_values("datetime").reset_index(drop=True)
    df["idx"] = df.index

    # Keep only standard columns + idx
    keep = [c for c in STANDARD_COLUMNS + ["idx"] if c in df.columns]
    return df[keep]


def _empty_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=STANDARD_COLUMNS)
