-- Freshness: fails if today's (UTC) exchangeInfo or ticker snapshot is missing.
select 'exchange_info' as endpoint, max(snapshot_date) as latest
from {{ ref('stg_exchange_info') }}
having max(snapshot_date) is distinct from current_date
union all
select 'ticker_24hr', max(snapshot_date)
from {{ ref('stg_ticker_24hr') }}
having max(snapshot_date) is distinct from current_date
