-- Structuring: several transfers just under the reporting threshold from one sender.
-- A payment is flagged when its sender made at least ${min_count} payments in
-- [${low}, ${threshold}) USD within ${half_window} seconds either side of it.
WITH near_threshold AS (
    SELECT payment_id, debtor_account, created_ts
    FROM payments
    WHERE amount_usd >= ${low} AND amount_usd < ${threshold}
),
counted AS (
    SELECT
        payment_id,
        COUNT(*) OVER (
            PARTITION BY debtor_account
            ORDER BY unix_timestamp(created_ts)
            RANGE BETWEEN ${half_window} PRECEDING AND ${half_window} FOLLOWING
        ) AS near_count
    FROM near_threshold
)
SELECT payment_id, TRUE AS flag
FROM counted
WHERE near_count >= ${min_count}
