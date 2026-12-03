-- Market size per UTC day: total quote volume of all USDT pairs, with 7d / 30d moving averages.
-- Before tracking started, only the backfilled top-50 pairs exist (coverage = 'top50_backfill'),
-- so change_vs_7d_pct compares the same pairs on both days (like-for-like) to avoid a fake jump.
with usdt as (
    select distinct symbol from {{ ref('stg_exchange_info') }} where quote_asset = 'USDT'
),
k as (
    select k.* from {{ ref('stg_klines') }} k join usdt using (symbol)
),
tracking as (
    select min(snapshot_date) as tracking_start from {{ ref('stg_exchange_info') }}
),
daily as (
    select
        open_date                as date,
        sum(quote_volume)        as total_quote_volume,
        sum(trade_count)         as total_trades,
        count(*)                 as pairs_counted
    from k
    group by 1
),
like_for_like as (
    select
        cur.open_date            as date,
        sum(cur.quote_volume)    as lfl_current,
        sum(prev.quote_volume)   as lfl_7d_ago
    from k cur
    join k prev
      on prev.symbol = cur.symbol
     and prev.open_date = cur.open_date - interval 7 day
    group by 1
),
ticker as (
    select t.snapshot_date, sum(t.quote_volume) as ticker_24h_quote_volume
    from {{ ref('stg_ticker_24hr') }} t
    join {{ ref('stg_exchange_info') }} e using (snapshot_date, symbol)
    where e.quote_asset = 'USDT' and e.status = 'TRADING'
    group by 1
)
select
    d.date,
    d.total_quote_volume,
    avg(d.total_quote_volume) over (
        order by d.date range between interval 6 day preceding and current row
    )                                                         as ma_7d,
    avg(d.total_quote_volume) over (
        order by d.date range between interval 29 day preceding and current row
    )                                                         as ma_30d,
    l.lfl_current / nullif(l.lfl_7d_ago, 0) - 1               as change_vs_7d_pct,
    d.total_trades,
    d.pairs_counted,
    case when d.date >= t.tracking_start - interval 1 day
         then 'all_usdt_pairs' else 'top50_backfill' end       as coverage,
    tk.ticker_24h_quote_volume
from daily d
cross join tracking t
left join like_for_like l using (date)
left join ticker tk on tk.snapshot_date = d.date + interval 1 day
order by d.date
