-- One row describing the latest build: dates, coverage and which source served the last run.
with last_run as (
    select * from {{ ref('stg_ingest_runs') }}
    where run_date = (select max(run_date) from {{ ref('stg_ingest_runs') }})
)
select
    now()                                                                   as built_at_utc,
    (select min(snapshot_date) from {{ ref('stg_exchange_info') }})        as tracking_start_date,
    (select max(snapshot_date) from {{ ref('stg_exchange_info') }})        as latest_snapshot_date,
    (select max(open_date) from {{ ref('stg_klines') }})                   as latest_kline_date,
    (select count(distinct snapshot_date) from {{ ref('stg_exchange_info') }}) as snapshots_collected,
    (select max(finished_at) from last_run)                                 as last_ingest_finished_at,
    (select string_agg(distinct source, ', ' order by source) from last_run
      where endpoint like 'klines%' and row_count > 0)                     as last_kline_sources,
    (select coalesce(sum(failed_symbols), 0) from last_run)                 as last_failed_symbols
