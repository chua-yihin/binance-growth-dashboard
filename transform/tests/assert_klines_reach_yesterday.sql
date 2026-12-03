-- Freshness: yesterday's (UTC) daily candle must be loaded for BTCUSDT and for at least 90% of
-- the USDT pairs that were TRADING in today's snapshot.
with today_pairs as (
    select symbol from {{ ref('stg_exchange_info') }}
    where snapshot_date = current_date and quote_asset = 'USDT' and status = 'TRADING'
),
have as (
    select symbol from {{ ref('stg_klines') }} where open_date = current_date - interval 1 day
)
select 'coverage' as check_name,
       (select count(*) from today_pairs where symbol in (select symbol from have)) as covered,
       (select count(*) from today_pairs) as expected
where (select count(*) from today_pairs where symbol in (select symbol from have))
      < 0.9 * (select count(*) from today_pairs)
union all
select 'btc', 0, 1
where not exists (select 1 from have where symbol = 'BTCUSDT')
