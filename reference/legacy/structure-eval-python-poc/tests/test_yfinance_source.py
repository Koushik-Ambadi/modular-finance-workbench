# path: tests/test_yfinance_source.py

import pytest

from engine.data_ingestion.yfinance_source import YFinanceSource


@pytest.mark.integration
def test_yfinance_loads_market_data():
    source = YFinanceSource(
        symbol="AAPL",
        timeframe="1d",
        period="1mo",
    )

    market_data = source.load()

    assert market_data.symbol == "AAPL"
    assert len(market_data.candles) > 0


@pytest.mark.integration
def test_yfinance_candles_have_ohlc():
    source = YFinanceSource(
        symbol="AAPL",
        timeframe="1d",
        period="1mo",
    )

    market_data = source.load()

    candle = market_data.candles[0]

    assert candle.open > 0
    assert candle.high > 0
    assert candle.low > 0
    assert candle.close > 0
