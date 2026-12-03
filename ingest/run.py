"""Daily ingest: pull exchangeInfo, ticker/24hr and daily klines; save raw Parquet.

Usage:
    python -m ingest.run                 # normal daily run (backfills automatically on first run)
    python -m ingest.run --force-fallback  # take klines from data.binance.vision zips only (testing)

Layout written:
    data/raw/exchange_info/date=YYYY-MM-DD/exchange_info.parquet
    data/raw/ticker_24hr/date=YYYY-MM-DD/ticker_24hr.parquet      (USDT pairs only)
    data/raw/klines/date=YYYY-MM-DD/klines.parquet            (daily increment)
    data/raw/klines/date=YYYY-MM-DD/klines_backfill.parquet   (first run only)
    data/raw/ingest_runs/date=YYYY-MM-DD/ingest_runs.parquet  (which source served what)
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ingest import client
from ingest.listings import new_listings_since_start
from ingest.parse import (
    KLINE_OUTPUT_COLUMNS,
    klines_frame,
    parse_exchange_info,
    parse_ticker_24hr,
    usdt_trading_symbols,
    utc_now,
)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CORE_SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
BACKFILL_DAYS = 365
BACKFILL_TOP_N = 50
MAX_CATCHUP_DAYS = 30
MAX_FAILED_SHARE = 0.10

log = logging.getLogger("ingest")


def write_partition(df: pd.DataFrame, endpoint: str, day: date, name: str) -> Path:
    folder = RAW / endpoint / f"date={day.isoformat()}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.parquet"
    df.to_parquet(path, index=False, compression="zstd")
    log.info("wrote %s rows -> %s (%.1f KB)", len(df), path.relative_to(ROOT), path.stat().st_size / 1024)
    return path


def read_endpoint(endpoint: str, pattern: str = "*.parquet", exclude: Path | None = None) -> pd.DataFrame:
    files = sorted(p for p in (RAW / endpoint).glob(f"date=*/{pattern}") if p != exclude)
    if not files:
        return pd.DataFrame()
    return pd.concat([pd.read_parquet(p) for p in files], ignore_index=True)


def fetch_symbol_klines(session, symbol: str, start: date, end: date, today: date, force_fallback: bool):
    """Try the REST mirror first, then the zip archive. Returns (DataFrame, source)."""
    if not force_fallback:
        try:
            rows = client.get_klines_api(session, symbol, start, end)
            return klines_frame(rows, symbol, "data-api.binance.vision", utc_now(), today), "api"
        except Exception as exc:
            log.warning("API klines failed for %s (%s); trying zip fallback", symbol, exc)
    rows = client.get_klines_zip(session, symbol, start, end)
    return klines_frame(rows, symbol, "data.binance.vision", utc_now(), today), "zip"


def source_name(src: str) -> str:
    return "data-api.binance.vision" if src == "api" else "data.binance.vision"


def run(force_fallback: bool = False, skip_backfill: bool = False) -> dict:
    session = client.make_session()
    started = utc_now()
    today = started.date()
    yesterday = today - timedelta(days=1)
    log.info("run date (UTC): %s", today)
    log_rows = []

    # 1. exchangeInfo: every symbol and its status
    ei = parse_exchange_info(client.get_exchange_info(session), today, utc_now())
    write_partition(ei, "exchange_info", today, "exchange_info")
    log_rows.append(("exchange_info", "data-api.binance.vision", len(ei), 0))

    # 2. ticker/24hr: rolling 24h stats for every symbol. Only USDT-quoted pairs are stored
    #    (every metric is in USDT), which keeps the committed history small.
    tk_all = parse_ticker_24hr(client.get_ticker_24hr(session), today, utc_now())
    usdt_pairs = set(ei.loc[ei["quote_asset"] == "USDT", "symbol"])
    tk = tk_all[tk_all["symbol"].isin(usdt_pairs)].reset_index(drop=True)
    log.info("ticker/24hr: %s symbols pulled, %s USDT pairs kept", len(tk_all), len(tk))
    write_partition(tk, "ticker_24hr", today, "ticker_24hr")
    log_rows.append(("ticker_24hr", "data-api.binance.vision", len(tk), 0))

    usdt_trading = usdt_trading_symbols(ei)
    today_klines_file = RAW / "klines" / f"date={today.isoformat()}" / "klines.parquet"
    history = read_endpoint("klines", exclude=today_klines_file)
    counts = {"api": 0, "zip": 0}
    failed: list[str] = []

    # 3. Backfill on the very first run: 365 days for the top 50 USDT pairs by 24h volume
    has_backfill = any((RAW / "klines").glob("date=*/klines_backfill.parquet"))
    if not has_backfill and not skip_backfill:
        vol = tk.merge(ei[["symbol", "quote_asset", "status"]], on="symbol")
        vol = vol[(vol["quote_asset"] == "USDT") & (vol["status"] == "TRADING")]
        top = vol.nlargest(BACKFILL_TOP_N, "quote_volume")["symbol"].tolist()
        top += [s for s in CORE_SYMBOLS if s not in top]
        start = today - timedelta(days=BACKFILL_DAYS)
        log.info("first run: backfilling %s days for %s symbols", BACKFILL_DAYS, len(top))
        frames = []
        for i, sym in enumerate(top, 1):
            try:
                df, src = fetch_symbol_klines(session, sym, start, yesterday, today, force_fallback)
                frames.append(df)
                counts[src] += 1
            except Exception as exc:
                log.error("backfill failed for %s: %s", sym, exc)
                failed.append(sym)
            if i % 10 == 0:
                log.info("  backfill %s/%s", i, len(top))
        backfill = pd.concat(frames, ignore_index=True)
        write_partition(backfill, "klines", today, "klines_backfill")
        for src, n in counts.items():
            if n:
                log_rows.append(
                    ("klines_backfill", source_name(src), int((backfill["source"] == source_name(src)).sum()), 0)
                )
        log_rows.append(("klines_backfill_failed", "none", 0, len(failed)))
        history = pd.concat([history, backfill], ignore_index=True)

    # 4. Daily increment: every USDT pair that is TRADING, plus core coins and tracked new listings
    last_seen = history.groupby("symbol")["open_date"].max().to_dict() if not history.empty else {}
    listings = new_listings_since_start(read_endpoint("exchange_info"))
    listing_start = {
        r.symbol: r.listing_date - timedelta(days=1) for r in listings.itertuples() if r.quote_asset == "USDT"
    }
    symbols = sorted(set(usdt_trading) | set(CORE_SYMBOLS) | set(listing_start))
    plan = {}
    for sym in symbols:
        if sym in last_seen:
            start = max(last_seen[sym] + timedelta(days=1), today - timedelta(days=MAX_CATCHUP_DAYS))
        elif sym in listing_start:
            start = listing_start[sym]
        else:
            start = yesterday
        if start <= yesterday:
            plan[sym] = start
    log.info("daily klines: %s symbols to update (%s already current)", len(plan), len(symbols) - len(plan))

    daily_counts = {"api": 0, "zip": 0}
    daily_failed: list[str] = []
    frames = []
    for i, (sym, start) in enumerate(plan.items(), 1):
        try:
            df, src = fetch_symbol_klines(session, sym, start, yesterday, today, force_fallback)
            frames.append(df)
            daily_counts[src] += 1
        except Exception as exc:
            log.error("klines failed for %s from both sources: %s", sym, exc)
            daily_failed.append(sym)
        if i % 100 == 0:
            log.info("  klines %s/%s", i, len(plan))
    daily = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=KLINE_OUTPUT_COLUMNS)
    write_partition(daily, "klines", today, "klines")
    for src, n in daily_counts.items():
        if n:
            log_rows.append(("klines", source_name(src), int((daily["source"] == source_name(src)).sum()), 0))
    log_rows.append(("klines_failed", "none", 0, len(daily_failed)))
    log.info(
        "kline source used: api=%s symbols, zip fallback=%s symbols, failed=%s",
        daily_counts["api"],
        daily_counts["zip"],
        len(daily_failed),
    )

    runs = pd.DataFrame(log_rows, columns=["endpoint", "source", "rows", "failed_symbols"])
    runs.insert(0, "run_date", today)
    runs["started_at"] = started
    runs["finished_at"] = utc_now()
    write_partition(runs, "ingest_runs", today, "ingest_runs")

    total_failed = len(daily_failed) + len(failed)
    total_tried = max(len(plan) + (len(failed) + sum(counts.values())), 1)
    if total_failed / total_tried > MAX_FAILED_SHARE:
        raise RuntimeError(f"{total_failed}/{total_tried} kline symbols failed on both sources")
    return {
        "exchange_info": len(ei),
        "ticker_24hr": len(tk),
        "klines_backfill": int(sum(counts.values())),
        "klines_daily_rows": len(daily),
        "kline_sources": daily_counts,
        "failed": daily_failed + failed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force-fallback", action="store_true", help="use data.binance.vision zips for klines")
    parser.add_argument("--skip-backfill", action="store_true", help="do not run the first-run 365-day backfill")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    summary = run(force_fallback=args.force_fallback, skip_backfill=args.skip_backfill)
    log.info("summary: %s", summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
