-- Top 10 USDT pairs per snapshot by 24h volume, biggest % gain and biggest % loss.
-- Gainers / losers need at least var('movers_min_quote_volume') USDT of 24h volume.
with base as (
    select t.*, e.base_asset
    from {{ ref('stg_ticker_24hr') }} t
    join {{ ref('stg_exchange_info') }} e using (snapshot_date, symbol)
    where e.quote_asset = 'USDT' and e.status = 'TRADING'
),
ranked as (
    select 'volume' as ranking,
           row_number() over (partition by snapshot_date order by quote_volume desc, symbol) as rank, *
    from base
    union all
    select 'gainers',
           row_number() over (partition by snapshot_date order by price_change_percent desc, symbol), *
    from base where quote_volume >= {{ var('movers_min_quote_volume') }}
    union all
    select 'losers',
           row_number() over (partition by snapshot_date order by price_change_percent asc, symbol), *
    from base where quote_volume >= {{ var('movers_min_quote_volume') }}
)
select
    snapshot_date || '|' || ranking || '|' || rank   as mover_id,
    snapshot_date,
    ranking,
    rank,
    symbol,
    base_asset,
    last_price,
    price_change_percent,
    quote_volume,
    trade_count
from ranked
where rank <= 10
order by snapshot_date, ranking, rank
