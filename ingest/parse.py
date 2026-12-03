"""Pure parsing functions: raw Binance JSON / CSV -> tidy pandas DataFrames.

No network access here, so everything in this module is unit-tested with fixtures.
"""

from __future__ import annotations

import io
import zipfile
from datetime import UTC, date, datetime

import pandas as pd

KLINE_COLUMNS = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "close_time",
    "quote_volume",
    "trades",
    "taker_buy_base_volume",
    "taker_buy_quote_volume",
    "ignore",
]

KLINE_OUTPUT_COLUMNS = [
    "symbol",
    "open_date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trades",
    "taker_buy_quote_volume",
    "source",
    "fetched_at",
]


def parse_exchange_info(payload: dict, snapshot_date: date, fetched_at: datetime) -> pd.DataFrame:
    """One row per symbol: symbol, status, base/quote asset."""
    rows = [
        {
            "snapshot_date": snapshot_date,
            "symbol": s["symbol"],
            "status": s["status"],
            "base_asset": s["baseAsset"],
            "quote_asset": s["quoteAsset"],
            "fetched_at": fetched_at,
        }
        for s in payload["symbols"]
    ]
    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("exchangeInfo returned no symbols")
    if df["symbol"].duplicated().any():
        raise ValueError("exchangeInfo returned duplicate symbols")
    return df


def parse_ticker_24hr(payload: list, snapshot_date: date, fetched_at: datetime) -> pd.DataFrame:
    """One row per symbol with the rolling 24h stats at fetch time."""
    df = pd.DataFrame(payload)
    if df.empty:
        raise ValueError("ticker/24hr returned no rows")
    out = pd.DataFrame(
        {
            "snapshot_date": snapshot_date,
            "symbol": df["symbol"],
            "last_price": pd.to_numeric(df["lastPrice"], errors="coerce"),
            "price_change_percent": pd.to_numeric(df["priceChangePercent"], errors="coerce"),
            "volume": pd.to_numeric(df["volume"], errors="coerce"),
            "quote_volume": pd.to_numeric(df["quoteVolume"], errors="coerce"),
            "trade_count": pd.to_numeric(df["count"], errors="coerce").astype("int64"),
            "window_open_time": pd.to_datetime(df["openTime"], unit="ms", utc=True),
            "window_close_time": pd.to_datetime(df["closeTime"], unit="ms", utc=True),
            "fetched_at": fetched_at,
        }
    )
    return out.drop_duplicates("symbol", keep="last").reset_index(drop=True)


def _to_utc_timestamp(values: pd.Series) -> pd.Series:
    """Binance timestamps are milliseconds (API) or microseconds (spot zips since 2025)."""
    values = pd.to_numeric(values).astype("int64")
    is_micro = values > 10**14
    ms = values.where(~is_micro, values // 1000)
    return pd.to_datetime(ms, unit="ms", utc=True)


def klines_frame(
    raw_rows: list, symbol: str, source: str, fetched_at: datetime, today: date | None = None
) -> pd.DataFrame:
    """Turn raw kline arrays into tidy daily candles. Drops the still-open candle of `today`."""
    if not raw_rows:
        return pd.DataFrame(columns=KLINE_OUTPUT_COLUMNS)
    df = pd.DataFrame(raw_rows, columns=KLINE_COLUMNS)
    opened = _to_utc_timestamp(df["open_time"])
    out = pd.DataFrame(
        {
            "symbol": symbol,
            "open_date": opened.dt.date,
            "open": pd.to_numeric(df["open"]),
            "high": pd.to_numeric(df["high"]),
            "low": pd.to_numeric(df["low"]),
            "close": pd.to_numeric(df["close"]),
            "volume": pd.to_numeric(df["volume"]),
            "quote_volume": pd.to_numeric(df["quote_volume"]),
            "trades": pd.to_numeric(df["trades"]).astype("int64"),
            "taker_buy_quote_volume": pd.to_numeric(df["taker_buy_quote_volume"]),
            "source": source,
            "fetched_at": fetched_at,
        }
    )
    if today is not None:
        out = out[out["open_date"] < today]
    return out.drop_duplicates(["symbol", "open_date"], keep="last").reset_index(drop=True)


def parse_kline_zip(content: bytes) -> list[list]:
    """Read the single CSV inside a data.binance.vision kline zip into raw rows.

    Older files can carry a header line; it is skipped if present.
    """
    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        names = [n for n in zf.namelist() if n.endswith(".csv")]
        if len(names) != 1:
            raise ValueError(f"expected one CSV in zip, found {names}")
        text = zf.read(names[0]).decode("utf-8")
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(",")
        if not parts[0].isdigit():  # header row
            continue
        rows.append(parts[: len(KLINE_COLUMNS)])
    return rows


def usdt_trading_symbols(exchange_info: pd.DataFrame) -> list[str]:
    mask = (exchange_info["quote_asset"] == "USDT") & (exchange_info["status"] == "TRADING")
    return sorted(exchange_info.loc[mask, "symbol"].tolist())


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)
