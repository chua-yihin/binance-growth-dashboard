# Binance Growth Dashboard

A dashboard that tracks growth in Binance spot trading (USDT pairs) and refreshes itself every day. GitHub Actions pulls public Binance data, dbt transforms it in DuckDB, and Streamlit shows the result.

**Live dashboard:** _link coming soon_

![Dashboard: market trend](docs/img/market_trend.png)

More screenshots: [overview](docs/img/overview.png) · [top movers](docs/img/top_movers.png) · [new listings](docs/img/new_listings.png) · [price history](docs/img/price_history.png) · [concentration](docs/img/concentration.png) · [full page](docs/img/dashboard_full.png)

## Pipeline

```mermaid
flowchart LR
    A["Binance public API<br/>data-api.binance.vision"] -->|"exchangeInfo<br/>ticker/24hr<br/>klines 1d"| B["ingest/ (Python)"]
    Z["Fallback: daily zips<br/>data.binance.vision"] -.->|"klines if API fails"| B
    B --> C[("data/raw/*.parquet<br/>committed daily")]
    C --> D["dbt + DuckDB<br/>staging → marts<br/>+ tests"]
    D --> E[("data/marts/*.parquet<br/>committed daily")]
    E --> F["Streamlit app<br/>(plotly)"]
    G["GitHub Actions<br/>cron 01:15 UTC"] -. runs .-> B
    G -. runs .-> D
```

Every day at **01:15 UTC** (09:15 Singapore time), [`.github/workflows/daily.yml`](.github/workflows/daily.yml):

1. pulls the raw data and saves it as Parquet under `data/raw/<endpoint>/date=YYYY-MM-DD/`
2. rebuilds the DuckDB database from all of `data/raw/` and runs `dbt build` (models and tests)
3. checks source freshness, then exports every mart to `data/marts/*.parquet`
4. commits `data/` as `data: daily refresh YYYY-MM-DD`

If any step fails, the job fails and GitHub emails the repo owner. The dashboard reads only `data/marts/`, so it shows the new data as soon as the commit lands (data is cached for up to 1 hour).

> **Keep-alive:** GitHub turns off scheduled workflows in a repo that has had no activity for 60 days. The daily data commit counts as activity, so this should never trigger. If the daily commits ever stop, re-enable the workflow on the Actions tab and run it once by hand.

## What each metric means

| Metric | Definition |
|---|---|
| **Market size** | Total quote volume (in USDT) of every USDT pair over a UTC day, from daily candles, shown with 7-day and 30-day moving averages. |
| **Change vs 7 days ago** | Volume today vs 7 days earlier, counting **only pairs present on both days**, so pairs added to tracking can't fake growth. |
| **Top movers** | From the 24h ticker at the 01:15 UTC pull: top 10 USDT pairs by volume, by biggest % gain, and by biggest % loss. Gainers and losers need at least $1 m of 24h volume, so tiny illiquid pairs don't dominate. |
| **Concentration** | Share of the day's USDT volume that comes from the 5 biggest pairs, plus a 30-day average. Rising means activity is concentrating in a few pairs; falling means it is spreading out. Stablecoin pairs such as USDC/USDT count as volume. |
| **New listings** | See below. |
| **Listing cohorts** | For each new USDT listing: volume in its first 7 and first 30 trading days, and *week 4 ÷ week 1* (average daily volume in days 22–28 divided by days 1–7). Above 1× means the listing kept or grew its volume. |
| **Delistings** | A pair that disappears from `exchangeInfo`, or moves from `TRADING` to `BREAK`. |
| **Price history** | Daily close and volume for BTC, ETH, BNB, SOL, plus every listing detected since tracking began. |

## How new listings are detected

Each run saves a full `exchangeInfo` snapshot (every symbol and its status). A **new listing** is a symbol that:

- has status `TRADING` in today's snapshot, and
- was **not in the previous snapshot** at all.

"Previous" means the last snapshot we actually have, so a missed day can't hide a listing. The first snapshot is only the baseline, so **detection starts from the first run (3 Dec 2026)**. The dashboard says this as well.

To give the cohort chart something to show on day one, the dashboard can also show listings *inferred* from the backfill: pairs in the top 50 whose first daily candle falls inside the 365-day backfill window. These are labelled "Inferred from backfill" and kept separate from live detection. They only include listings that grew big enough to reach today's top 50, so they paint new listings in a better light than reality (survivorship bias).

The same rule exists in two places, and both are tested: SQL in [`mart_new_listings.sql`](transform/models/marts/mart_new_listings.sql) and Python in [`ingest/listings.py`](ingest/listings.py). The Python version decides which new pairs need candle history, and it has unit tests.

## Backfill

On the very first run, the ingest loads **365 days of daily candles for the top 50 USDT pairs** (by 24h volume), so the charts aren't empty on day one. From then on, every USDT pair that is trading gets its daily candle. The top 50 covered about 91% of USDT volume when the backfill ran. That means market totals before 3 Dec 2026 run slightly low, and the chart marks the switch with a dotted line.

## Data source

**Data: public Binance market data, no API key.**

- Primary: `https://data-api.binance.vision`, Binance's market-data-only endpoint (`/api/v3/exchangeInfo`, `/api/v3/ticker/24hr`, `/api/v3/klines`).
  `api.binance.com` is deliberately not used: it returns HTTP 451 to US IP addresses, and GitHub Actions runners are in the US.
- Fallback for candles: the daily and monthly zip archives at `https://data.binance.vision/data/spot/daily/klines/<SYMBOL>/1d/`, checked against their published SHA-256 checksums. Every candle row records which source it came from, and each run logs the source used in `data/raw/ingest_runs/`.
- Polite use: retries with exponential backoff (and `Retry-After` respected), a short sleep between candle calls, and candles requested only for USDT pairs.
- Size: raw data grows by about 120 KB a day. The ticker is stored for USDT pairs only.

## Repo layout

```
ingest/            Python: API client, zip fallback, parsing, listing diff, daily run
transform/         dbt-duckdb project: staging + marts + tests, export_marts.py
app/               Streamlit dashboard (reads data/marts only)
data/raw/          raw daily Parquet (committed: history is never lost)
data/marts/        exported marts (committed: the dashboard's only input)
tests/             pytest unit tests with small fixtures
.github/workflows/ daily.yml (refresh) and ci.yml (ruff + pytest + dbt parse)
```

The DuckDB file is rebuilt from `data/raw/` on every run and is not committed.

## Run it locally

Needs Python 3.12. Commands shown for macOS / Linux; on Windows use `.venv\Scripts\activate`.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-pipeline.txt     # pipeline + dev (requirements.txt = dashboard only)

python -m ingest.run                         # pull today's data (first run also backfills)
cd transform && dbt build --profiles-dir . && cd ..
python transform/export_marts.py             # write data/marts/*.parquet

streamlit run app/streamlit_app.py           # open http://localhost:8501
```

Tests and lint:

```bash
pytest -q
ruff check . && ruff format --check .
```

To test the fallback path on purpose: `python -m ingest.run --force-fallback`.

## License

[MIT](LICENSE)
