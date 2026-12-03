-- One row per (symbol, open_date): a closed daily UTC candle.
-- The same candle can arrive twice (backfill + daily run, or a re-run); keep the latest fetch.
with ranked as (
    select
        cast(symbol as varchar)                   as symbol,
        cast(open_date as date)                   as open_date,
        cast(open as double)                      as open_price,
        cast(high as double)                      as high_price,
        cast(low as double)                       as low_price,
        cast(close as double)                     as close_price,
        cast(volume as double)                    as base_volume,
        cast(quote_volume as double)              as quote_volume,
        cast(trades as bigint)                    as trade_count,
        cast(taker_buy_quote_volume as double)    as taker_buy_quote_volume,
        cast(source as varchar)                   as source,
        cast(fetched_at as timestamptz)           as fetched_at,
        filename like '%klines_backfill%'         as is_backfill,
        row_number() over (
            partition by symbol, open_date order by fetched_at desc
        ) as rn
    from {{ source('raw', 'klines') }}
)
select * exclude (rn)
from ranked
where rn = 1
