-- Share of the day's USDT quote volume that comes from the 5 biggest pairs.
-- Rising share = activity concentrating; falling share = activity spreading out.
with usdt as (
    select distinct symbol from {{ ref('stg_exchange_info') }} where quote_asset = 'USDT'
),
k as (
    select k.open_date, k.symbol, k.quote_volume
    from {{ ref('stg_klines') }} k join usdt using (symbol)
    where k.quote_volume > 0
),
ranked as (
    select *,
           row_number() over (partition by open_date order by quote_volume desc, symbol) as rn,
           sum(quote_volume) over (partition by open_date)                                as day_total
    from k
),
tracking as (select min(snapshot_date) as tracking_start from {{ ref('stg_exchange_info') }}),
daily as (
    select
        open_date                                                    as date,
        max(day_total)                                               as total_quote_volume,
        sum(quote_volume) filter (where rn <= 5)                     as top5_quote_volume,
        sum(quote_volume) filter (where rn <= 5) / max(day_total)    as top5_share,
        sum(power(quote_volume / day_total, 2))                      as hhi,
        string_agg(symbol, ', ' order by rn) filter (where rn <= 5)  as top5_symbols,
        count(*)                                                     as pairs_counted
    from ranked
    group by 1
)
select
    d.*,
    avg(top5_share) over (order by date range between interval 29 day preceding and current row) as top5_share_ma_30d,
    case when d.date >= t.tracking_start - interval 1 day
         then 'all_usdt_pairs' else 'top50_backfill' end as coverage
from daily d cross join tracking t
order by date
