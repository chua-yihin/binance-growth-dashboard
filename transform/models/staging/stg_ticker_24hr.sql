-- One row per (snapshot_date, symbol): the rolling 24h window ending at fetch time.
select
    cast(snapshot_date as date)              as snapshot_date,
    cast(symbol as varchar)                  as symbol,
    cast(last_price as double)               as last_price,
    cast(price_change_percent as double)     as price_change_percent,
    cast(volume as double)                   as base_volume,
    cast(quote_volume as double)             as quote_volume,
    cast(trade_count as bigint)              as trade_count,
    cast(window_open_time as timestamptz)    as window_open_time,
    cast(window_close_time as timestamptz)   as window_close_time,
    cast(fetched_at as timestamptz)          as fetched_at
from {{ source('raw', 'ticker_24hr') }}
