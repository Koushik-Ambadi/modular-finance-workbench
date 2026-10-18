# path: engine/data_ingestion\data_loader.py

from engine.data_ingestion.yfinance_source import YFinanceSource
from engine.models.market_data import MarketData


class DataLoader:
    def load(
        self,
        symbol: str,
        timeframe: str,
        period: str,
    ) -> MarketData:
        source = YFinanceSource(
            symbol=symbol,
            timeframe=timeframe,
            period=period,
        )

        return source.load()
