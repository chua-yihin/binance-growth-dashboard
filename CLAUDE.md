# Project rules

Automated daily growth dashboard on public Binance market data.
GitHub Actions -> Python ingest -> Parquet (data/raw) -> DuckDB + dbt (transform/) -> marts (data/marts) -> Streamlit (app/).

## Data source
- Only use the public market-data host `https://data-api.binance.vision` (no API key).
- Never use `api.binance.com`: it returns HTTP 451 from US servers, and GitHub Actions runners are in the US.
- Endpoints: `/api/v3/exchangeInfo`, `/api/v3/ticker/24hr`, `/api/v3/klines` (1d).
- Fallback for klines: daily zips at `https://data.binance.vision/data/spot/daily/klines/<SYMBOL>/1d/`. Log which source was used.
- Be polite: retries with backoff, short sleep between kline calls, klines for USDT pairs only.

## Data layout
- Raw pulls: `data/raw/<endpoint>/date=YYYY-MM-DD/*.parquet`. Committed (small; history must never be lost).
- DuckDB is rebuilt from `data/raw/` on every run. Never commit `*.duckdb`.
- Marts exported to `data/marts/*.parquet` and committed. The dashboard reads only these.

## Metrics
- Market size: total 24h USDT quote volume, 7d and 30d moving averages.
- Top movers: top 10 USDT pairs by volume, % up, % down.
- Concentration: top-5 share of total volume.
- New listings: TRADING today, not in yesterday's exchangeInfo snapshot. Cohort: first 7d / 30d volume.
- Delistings: symbol disappears or moves to BREAK.
- Backfill: first run loads 365 days of klines for the top 50 USDT pairs. Listing detection starts from the first run.

## Conventions
- dbt tests: not_null + unique on keys, accepted_values on status, freshness on today's data.
- Daily workflow commits `data/` as "data: daily refresh YYYY-MM-DD" via github-actions bot.
- CI: ruff + pytest on every push.
- No secrets in the repo, ever.
- No AI co-author trailers in commits.
