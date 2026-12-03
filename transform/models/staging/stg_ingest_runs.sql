select
    cast(run_date as date)          as run_date,
    cast(endpoint as varchar)       as endpoint,
    cast(source as varchar)         as source,
    cast(rows as bigint)            as row_count,
    cast(failed_symbols as bigint)  as failed_symbols,
    cast(started_at as timestamptz) as started_at,
    cast(finished_at as timestamptz) as finished_at
from {{ source('raw', 'ingest_runs') }}
