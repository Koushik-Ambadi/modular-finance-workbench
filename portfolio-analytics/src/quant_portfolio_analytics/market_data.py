"""Cache-first historical market-data service and yfinance adapter."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import pandas as pd
import yfinance as yf

if TYPE_CHECKING:
    from .storage import MarketBarRepository


class MarketDataError(RuntimeError):
    """Raised when requested market data cannot be satisfied."""


class MarketDataProvider(Protocol):
    source_id: str

    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame: ...


class YahooFinanceProvider:
    source_id = "yahoo-yfinance-adjusted-v1"

    def __init__(self, cache_location: Path | None = None) -> None:
        if cache_location is not None:
            cache_location.mkdir(parents=True, exist_ok=True)
            yf.set_tz_cache_location(str(cache_location))

    def download(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        raw: pd.DataFrame | None = None
        last_error: Exception | None = None
        for _attempt in range(2):
            try:
                candidate = yf.download(
                    symbol,
                    start=start.isoformat(),
                    end=(end + timedelta(days=1)).isoformat(),
                    auto_adjust=True,
                    actions=False,
                    repair=False,
                    progress=False,
                    threads=False,
                    timeout=8,
                    multi_level_index=False,
                )
                raw = candidate if candidate is not None else None
                if raw is not None and not raw.empty:
                    break
            except Exception as exc:  # provider exceptions vary by yfinance release
                last_error = exc
        if raw is None or raw.empty:
            if last_error is not None:
                raise MarketDataError(
                    f"Yahoo download failed for {symbol} after 2 attempts: {last_error}"
                ) from last_error
            raise MarketDataError(f"Yahoo returned no daily data for {symbol} after 2 attempts")
        frame = raw.copy()
        if isinstance(frame.columns, pd.MultiIndex):
            frame.columns = frame.columns.get_level_values(0)
        frame.columns = [str(column).strip().lower().replace(" ", "_") for column in frame.columns]
        required = {"open", "high", "low", "close"}
        missing = required.difference(frame.columns)
        if missing:
            raise MarketDataError(f"Yahoo data for {symbol} is missing columns: {sorted(missing)}")
        if "volume" not in frame:
            frame["volume"] = 0.0
        frame.index = pd.to_datetime(frame.index).tz_localize(None).normalize()
        frame = frame[["open", "high", "low", "close", "volume"]].apply(
            pd.to_numeric, errors="coerce"
        )
        frame = frame.dropna(subset=["open", "high", "low", "close"])
        normalized: pd.DataFrame = frame[~frame.index.duplicated(keep="last")].sort_index()
        if normalized.empty:
            raise MarketDataError(f"Yahoo returned no usable daily bars for {symbol}")
        return normalized


@dataclass(frozen=True, slots=True)
class MarketDataResult:
    symbol: str
    frame: pd.DataFrame
    source: str
    cache_status: str
    requested_start: date
    requested_end: date
    available_start: date
    available_end: date
    downloaded_rows: int
    warning: str | None = None


class CachedMarketDataService:
    def __init__(
        self,
        repository: MarketBarRepository,
        provider: MarketDataProvider,
        stale_tolerance_days: int = 4,
    ) -> None:
        self.repository = repository
        self.provider = provider
        self.stale_tolerance_days = stale_tolerance_days
        self._unfetchable_symbols: set[str] = set()

    def ensure(
        self, symbol: str, start: date, end: date, *, force: bool = False
    ) -> MarketDataResult:
        if end < start:
            raise ValueError("end must be on or after start")
        symbol = symbol.strip().upper()
        if force:
            self._unfetchable_symbols.discard(symbol)
        elif symbol in self._unfetchable_symbols:
            coverage = self.repository.coverage(symbol)
            if coverage is None:
                raise MarketDataError(f"Market data unavailable for {symbol} (previously unreachable or delisted)")

        coverage = self.repository.coverage(symbol)
        ranges: list[tuple[date, date]] = []
        if force or coverage is None:
            ranges.append((start, end))
        else:
            _, available_end, _ = coverage
            acceptable_end = end - timedelta(days=self.stale_tolerance_days)
            if available_end < acceptable_end:
                ranges.append((available_end + timedelta(days=1), end))

        downloaded_rows = 0
        fetch_warnings: list[str] = []
        for range_start, range_end in ranges:
            if range_start > range_end:
                continue
            try:
                downloaded = self.provider.download(symbol, range_start, range_end)
            except MarketDataError as exc:
                if coverage is None:
                    self._unfetchable_symbols.add(symbol)
                    raise
                fetch_warnings.append(
                    f"Could not fill {range_start.isoformat()} to {range_end.isoformat()}: {exc}"
                )
                continue
            downloaded_rows += self.repository.upsert(symbol, downloaded, self.provider.source_id)

        frame = self.repository.load(symbol, start, end)
        if frame.empty:
            raise MarketDataError(f"No cached market data is available for {symbol}")
        available_start = pd.Timestamp(frame.index.min()).date()
        available_end = pd.Timestamp(frame.index.max()).date()
        coverage_warnings = list(fetch_warnings)
        if available_start > start + timedelta(days=self.stale_tolerance_days):
            coverage_warnings.append(
                f"History begins {available_start.isoformat()} rather than requested "
                f"{start.isoformat()}; this may reflect instrument inception"
            )
        acceptable_end = end - timedelta(days=self.stale_tolerance_days)
        if available_end < acceptable_end:
            coverage_warnings.append(
                f"Latest stored session {available_end.isoformat()} is older than requested "
                f"{end.isoformat()}"
            )
        if coverage_warnings:
            cache_status = "partial"
        else:
            cache_status = (
                "refresh"
                if force
                else ("miss" if coverage is None else ("extended" if ranges else "hit"))
            )
        return MarketDataResult(
            symbol=symbol,
            frame=frame,
            source=self.provider.source_id,
            cache_status=cache_status,
            requested_start=start,
            requested_end=end,
            available_start=available_start,
            available_end=available_end,
            downloaded_rows=downloaded_rows,
            warning="; ".join(dict.fromkeys(coverage_warnings)) or None,
        )
