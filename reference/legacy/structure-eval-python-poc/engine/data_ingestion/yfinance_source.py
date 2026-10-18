# path: engine/data_ingestion/yfinance_source.py

import yfinance as yf

from engine.models.candle import Candle
from engine.models.market_data import MarketData


class YFinanceSource:
    def __init__(
        self,
        symbol: str,
        timeframe: str,
        period: str,
    ) -> None:
        self.symbol = symbol
        self.timeframe = timeframe
        self.period = period

    def load(self) -> MarketData:
        data = yf.download(
            self.symbol,
            period=self.period,
            interval=self.timeframe,
            auto_adjust=False,
            progress=False,
        )

        if hasattr(data.columns, "levels"):
            data.columns = data.columns.get_level_values(0)

        if data.empty:
            return MarketData(
                symbol=self.symbol,
                timeframe=self.timeframe,
                candles=[],
            )

        candles: list[Candle] = []

        for timestamp, row in data.iterrows():
            candles.append(
                Candle(
                    timestamp=int(timestamp.timestamp()),
                    open=float(row["Open"]),
                    high=float(row["High"]),
                    low=float(row["Low"]),
                    close=float(row["Close"]),
                    volume=float(row["Volume"]),
                )
            )

        return MarketData(
            symbol=self.symbol,
            timeframe=self.timeframe,
            candles=candles,
        )
