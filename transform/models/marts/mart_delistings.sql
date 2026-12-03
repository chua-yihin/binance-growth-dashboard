-- Delisting = a symbol that disappears from exchangeInfo, or moves from TRADING to BREAK.
with snaps as (
    select snapshot_date, lag(snapshot_date) over (order by snapshot_date) as previous_snapshot_date
    from (select distinct snapshot_date from {{ ref('stg_exchange_info') }})
),
pairs as (
    select snapshot_date, previous_snapshot_date from snaps where previous_snapshot_date is not null
),
removed as (
    select p.snapshot_date as event_date, prev.symbol, prev.base_asset, prev.quote_asset,
           prev.status as previous_status, 'REMOVED' as new_status
    from pairs p
    join {{ ref('stg_exchange_info') }} prev on prev.snapshot_date = p.previous_snapshot_date
    left join {{ ref('stg_exchange_info') }} cur
      on cur.snapshot_date = p.snapshot_date and cur.symbol = prev.symbol
    where cur.symbol is null
),
to_break as (
    select p.snapshot_date, cur.symbol, cur.base_asset, cur.quote_asset, prev.status, cur.status
    from pairs p
    join {{ ref('stg_exchange_info') }} prev on prev.snapshot_date = p.previous_snapshot_date
    join {{ ref('stg_exchange_info') }} cur
      on cur.snapshot_date = p.snapshot_date and cur.symbol = prev.symbol
    where prev.status = 'TRADING' and cur.status = 'BREAK'
)
select event_date || '|' || symbol as delisting_id, *
from (select * from removed union all select * from to_break)
order by event_date, symbol
