-- Daily USDT volume of each new listing over its first 30 trading days (day 1 = first candle).
-- detection_method:
--   'snapshot_diff'         detected live by comparing exchangeInfo snapshots (the real rule)
--   'first_candle_backfill' listed during the backfill year, inferred from its first candle.
--                           Only covers pairs that were in the top 50 when tracking began, so it is
--                           biased toward listings that did well. Shown separately on the dashboard.
with detected as (
    select symbol, listing_date, 'snapshot_diff' as detection_method
    from {{ ref('mart_new_listings') }}
    where quote_asset = 'USDT'
),
backfill_window as (
    select min(open_date) as window_start from {{ ref('stg_klines') }} where is_backfill
),
tracking as (select min(snapshot_date) as tracking_start from {{ ref('stg_exchange_info') }}),
inferred as (
    select k.symbol, min(k.open_date) as listing_date, 'first_candle_backfill' as detection_method
    from {{ ref('stg_klines') }} k
    where k.symbol in (select symbol from {{ ref('stg_klines') }} where is_backfill)
    group by k.symbol
    having min(k.open_date) > (select window_start from backfill_window)
       and min(k.open_date) < (select tracking_start from tracking)
),
listings as (
    select * from detected
    union all
    select * from inferred where symbol not in (select symbol from detected)
),
candles as (
    select l.symbol, l.listing_date, l.detection_method, k.open_date, k.quote_volume, k.close_price
    from listings l
    join {{ ref('stg_klines') }} k
      on k.symbol = l.symbol and k.open_date >= l.listing_date - interval 1 day
),
numbered as (
    select *,
           (open_date - min(open_date) over (partition by symbol)) + 1 as day_number
    from candles
)
select
    symbol || '|' || day_number                                   as cohort_day_id,
    symbol,
    listing_date,
    detection_method,
    day_number,
    open_date,
    quote_volume,
    sum(quote_volume) over (partition by symbol order by day_number) as cumulative_quote_volume,
    close_price
from numbered
where day_number <= 30
order by listing_date, symbol, day_number
