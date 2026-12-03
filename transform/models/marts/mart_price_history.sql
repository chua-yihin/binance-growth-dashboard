-- Daily close and USDT volume for the core coins plus every listing detected since tracking began.
with tracked as (
    select unnest({{ var('core_symbols') }}) as symbol, 'core' as category
    union all
    select symbol, 'new_listing' from {{ ref('mart_new_listings') }} where quote_asset = 'USDT'
)
select
    k.symbol || '|' || k.open_date as price_id,
    k.symbol,
    t.category,
    k.open_date                    as date,
    k.open_price,
    k.high_price,
    k.low_price,
    k.close_price,
    k.quote_volume,
    k.trade_count
from {{ ref('stg_klines') }} k
join tracked t using (symbol)
order by k.symbol, k.open_date
