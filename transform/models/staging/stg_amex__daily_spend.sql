-- One row per day and spend category, exactly as amex-pipeline publishes it.
select
    spend_date,
    category,
    category_group,
    purchase_count,
    gross_spend,
    refunds,
    net_spend
from {{ source('amex', 'fct_daily_spend_by_category') }}
