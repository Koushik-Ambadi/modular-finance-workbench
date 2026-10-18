#python/features/atr.py

# ============================================================
#  STRUCTURAL EVALUATION ENGINE — ATR
# ============================================================

import pandas as pd


def compute_true_range(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    prev_close = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_close).abs(),
        (df["low"]  - prev_close).abs(),
    ], axis=1)
    df["true_range"] = tr.max(axis=1)
    return df


def _rma(series: pd.Series, window: int) -> pd.Series:
    """Wilder's RMA — same as TradingView's ta.rma()."""
    return series.ewm(alpha=1 / window, adjust=False).mean()


def compute_atr(df: pd.DataFrame, window: int = 14) -> pd.Series:
    return _rma(df["true_range"], window)


def add_atr_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add atr_14 and atr_50 columns. Returns copy."""
    df = df.copy()
    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = compute_true_range(df)
    df["atr_14"] = compute_atr(df, 14)
    df["atr_50"] = compute_atr(df, 50)
    return df
