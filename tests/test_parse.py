import json
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest

from ingest.parse import (
    klines_frame,
    parse_exchange_info,
    parse_kline_zip,
    parse_ticker_24hr,
    usdt_trading_symbols,
)

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 3)
NOW = datetime(2026, 12, 3, 1, 15, tzinfo=UTC)


def load(name):
    return json.loads((FIX / name).read_text())


def test_exchange_info_columns_and_rows():
    df = parse_exchange_info(load("exchange_info.json"), TODAY, NOW)
    assert list(df.columns) == ["snapshot_date", "symbol", "status", "base_asset", "quote_asset", "fetched_at"]
    assert len(df) == 4
    assert df.set_index("symbol").loc["OLDUSDT", "status"] == "BREAK"


def test_exchange_info_rejects_empty():
    with pytest.raises(ValueError):
        parse_exchange_info({"symbols": []}, TODAY, NOW)


def test_usdt_trading_symbols_excludes_break_and_other_quotes():
    df = parse_exchange_info(load("exchange_info.json"), TODAY, NOW)
    assert usdt_trading_symbols(df) == ["BTCUSDT", "ETHUSDT"]


def test_ticker_types():
    df = parse_ticker_24hr(load("ticker_24hr.json"), TODAY, NOW)
    btc = df.set_index("symbol").loc["BTCUSDT"]
    assert btc["quote_volume"] == pytest.approx(1635282555.78)
    assert btc["price_change_percent"] == pytest.approx(-4.864)
    assert btc["trade_count"] == 5535800
    assert str(df["window_close_time"].dt.tz) == "UTC"


def test_klines_from_api_drops_open_candle_of_today():
    df = klines_frame(load("klines_api.json"), "BTCUSDT", "data-api.binance.vision", NOW, TODAY)
    assert df["open_date"].tolist() == [date(2026, 12, 1), date(2026, 12, 2)]
    assert df.iloc[0]["close"] == pytest.approx(59696.32)
    assert (df["source"] == "data-api.binance.vision").all()


def test_klines_empty_input_has_columns():
    df = klines_frame([], "BTCUSDT", "x", NOW, TODAY)
    assert df.empty and "open_date" in df.columns


def test_zip_parse_handles_microsecond_timestamps():
    rows = parse_kline_zip((FIX / "BTCUSDT-1d-2026-12-01.zip").read_bytes())
    df = klines_frame(rows, "BTCUSDT", "data.binance.vision", NOW, TODAY)
    assert df["open_date"].tolist() == [date(2026, 12, 1)]


def test_zip_and_api_give_same_candle():
    api = klines_frame(load("klines_api.json"), "BTCUSDT", "a", NOW, TODAY).iloc[0]
    zipped = klines_frame(
        parse_kline_zip((FIX / "BTCUSDT-1d-2026-12-01.zip").read_bytes()), "BTCUSDT", "z", NOW, TODAY
    ).iloc[0]
    for col in ["open_date", "open", "high", "low", "close", "trades"]:
        assert api[col] == pytest.approx(zipped[col]) if isinstance(api[col], float) else api[col] == zipped[col]


def test_zip_header_row_is_skipped():
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "x.csv",
            "open_time,open,high,low,close,volume,close_time,quote_volume,count,tbb,tbq,ignore\n"
            "1796083200000,1,2,0.5,1.5,10,1796169599999,15,3,5,7,0\n",
        )
    rows = parse_kline_zip(buf.getvalue())
    assert len(rows) == 1
    assert pd.Timestamp(int(rows[0][0]), unit="ms").date() == date(2026, 12, 1)
