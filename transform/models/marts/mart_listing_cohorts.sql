-- One row per new USDT listing: did it keep its volume after the first week?
-- week4_vs_week1 = average daily volume in days 22-28 / average in days 1-7 (null until day 28 exists).
with d as (select * from {{ ref('mart_listing_cohort_daily') }}),
latest as (
    select symbol, status from {{ ref('stg_exchange_info') }}
    where snapshot_date = (select max(snapshot_date) from {{ ref('stg_exchange_info') }})
)
select
    d.symbol,
    min(d.listing_date)                                               as listing_date,
    min(d.detection_method)                                           as detection_method,
    min(d.open_date)                                                  as first_trade_date,
    max(d.day_number)                                                 as days_observed,
    sum(d.quote_volume) filter (where d.day_number <= 7)              as volume_first_7d,
    sum(d.quote_volume)                                               as volume_first_30d,
    max(d.day_number) >= 7                                            as is_7d_complete,
    max(d.day_number) >= 30                                           as is_30d_complete,
    avg(d.quote_volume) filter (where d.day_number <= 7)              as avg_daily_volume_week1,
    avg(d.quote_volume) filter (where d.day_number between 22 and 28) as avg_daily_volume_week4,
    case when max(d.day_number) >= 28 then
        avg(d.quote_volume) filter (where d.day_number between 22 and 28)
        / nullif(avg(d.quote_volume) filter (where d.day_number <= 7), 0)
    end                                                               as week4_vs_week1,
    coalesce(any_value(l.status), 'REMOVED')                          as current_status
from d
left join latest l using (symbol)
group by d.symbol
order by listing_date desc, symbol
