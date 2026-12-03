"""HTTP access to Binance public market data (no API key).

Primary:  https://data-api.binance.vision   (market-data-only mirror, works from US runners)
Fallback: https://data.binance.vision       (daily / monthly kline zips)

Never api.binance.com: it answers HTTP 451 to US IP addresses, and GitHub Actions runs in the US.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import UTC, date, datetime, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ingest.parse import parse_kline_zip

API_BASE = "https://data-api.binance.vision"
ZIP_BASE = "https://data.binance.vision/data/spot"
USER_AGENT = "binance-growth-dashboard/1.0 (+https://github.com/chua-yihin/binance-growth-dashboard)"
KLINE_SLEEP_SECONDS = 0.1

log = logging.getLogger(__name__)


def make_session() -> requests.Session:
    retry = Retry(
        total=5,
        backoff_factor=1.5,  # 0, 1.5, 3, 6, 12 seconds
        status_forcelist=(418, 429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = USER_AGENT
    return session


def _get(session: requests.Session, url: str, params: dict | None = None, timeout: int = 30):
    if "api.binance.com" in url:
        raise ValueError("api.binance.com is blocked from US runners; use data-api.binance.vision")
    resp = session.get(url, params=params, timeout=timeout)
    resp.raise_for_status()
    return resp


def get_exchange_info(session: requests.Session) -> dict:
    return _get(session, f"{API_BASE}/api/v3/exchangeInfo", timeout=60).json()


def get_ticker_24hr(session: requests.Session) -> list:
    return _get(session, f"{API_BASE}/api/v3/ticker/24hr", timeout=60).json()


def _epoch_ms(d: date) -> int:
    return (d - date(1970, 1, 1)).days * 86_400_000


def get_klines_api(session: requests.Session, symbol: str, start: date, end: date) -> list:
    """Daily candles with open date in [start, end] (inclusive) from the REST mirror."""
    rows: list = []
    cursor = start
    while cursor <= end:
        params = {
            "symbol": symbol,
            "interval": "1d",
            "startTime": _epoch_ms(cursor),
            "endTime": _epoch_ms(end + timedelta(days=1)) - 1,
            "limit": 1000,
        }
        batch = _get(session, f"{API_BASE}/api/v3/klines", params=params).json()
        time.sleep(KLINE_SLEEP_SECONDS)
        if not batch:
            break
        rows.extend(batch)
        last_open = date(1970, 1, 1) + timedelta(milliseconds=int(batch[-1][0]))
        cursor = last_open + timedelta(days=1)
        if len(batch) < 1000:
            break
    return rows


def _download_zip(session: requests.Session, url: str) -> bytes | None:
    """Download a zip and verify its published SHA-256 checksum. None if not published (404)."""
    resp = session.get(url, timeout=60)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    content = resp.content
    check = session.get(url + ".CHECKSUM", timeout=30)
    if check.status_code == 200:
        expected = check.text.split()[0].strip().lower()
        actual = hashlib.sha256(content).hexdigest()
        if expected != actual:
            raise ValueError(f"checksum mismatch for {url}")
    return content


def get_klines_zip(session: requests.Session, symbol: str, start: date, end: date) -> list:
    """Daily candles from data.binance.vision zips.

    Whole past months use one monthly zip; the rest uses daily zips
    (data/spot/daily/klines/<SYMBOL>/1d/). Days not yet published are skipped.
    """
    rows: list = []
    today = datetime.now(UTC).date()
    day = start
    while day <= end:
        month_start = day.replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        month_end = next_month - timedelta(days=1)
        whole_month = day == month_start and month_end <= end and next_month <= today
        if whole_month:
            name = f"{symbol}-1d-{day:%Y-%m}.zip"
            content = _download_zip(session, f"{ZIP_BASE}/monthly/klines/{symbol}/1d/{name}")
            time.sleep(KLINE_SLEEP_SECONDS)
            if content is not None:
                rows.extend(parse_kline_zip(content))
                day = next_month
                continue
        name = f"{symbol}-1d-{day:%Y-%m-%d}.zip"
        content = _download_zip(session, f"{ZIP_BASE}/daily/klines/{symbol}/1d/{name}")
        time.sleep(KLINE_SLEEP_SECONDS)
        if content is not None:
            rows.extend(parse_kline_zip(content))
        else:
            log.debug("no zip published for %s %s", symbol, day)
        day += timedelta(days=1)
    return rows
