-- New listing = status TRADING in a snapshot and absent from the previous snapshot.
-- The first snapshot is the baseline, so detection starts from the first run.
-- "Previous" = the previous snapshot we have, so a skipped day does not hide a listing.
with snaps as (
    select snapshot_date, lag(snapshot_date) over (order by snapshot_date) as previous_snapshot_date
    from (select distinct snapshot_date from {{ ref('stg_exchange_info') }})
),
cur as (
    select e.*, s.previous_snapshot_date
    from {{ ref('stg_exchange_info') }} e
    join snaps s using (snapshot_date)
    where s.previous_snapshot_date is not null
)
select
    cur.snapshot_date            as listing_date,
    cur.symbol,
    cur.base_asset,
    cur.quote_asset,
    cur.previous_snapshot_date,
    latest.status                as current_status
from cur
left join {{ ref('stg_exchange_info') }} prev
  on prev.snapshot_date = cur.previous_snapshot_date
 and prev.symbol = cur.symbol
left join {{ ref('stg_exchange_info') }} latest
  on latest.symbol = cur.symbol
 and latest.snapshot_date = (select max(snapshot_date) from {{ ref('stg_exchange_info') }})
where cur.status = 'TRADING'
  and prev.symbol is null
qualify row_number() over (partition by cur.symbol order by cur.snapshot_date) = 1
order by listing_date, symbol
