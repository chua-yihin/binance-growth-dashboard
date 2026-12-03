-- One row per (snapshot_date, symbol): the trading status of every symbol on that day.
select
    cast(snapshot_date as date)        as snapshot_date,
    cast(symbol as varchar)            as symbol,
    upper(cast(status as varchar))     as status,
    cast(base_asset as varchar)        as base_asset,
    cast(quote_asset as varchar)       as quote_asset,
    cast(fetched_at as timestamptz)    as fetched_at
from {{ source('raw', 'exchange_info') }}
