-- Velocity: a burst of payments from one sender.
-- Payments of a sender are split into sessions: a gap longer than ${max_gap}
-- seconds starts a new session. Every payment in a session with at least
-- ${min_count} payments is flagged.
WITH gaps AS (
    SELECT
        payment_id, debtor_account, created_ts,
        unix_timestamp(created_ts) - LAG(unix_timestamp(created_ts)) OVER (
            PARTITION BY debtor_account ORDER BY created_ts, payment_id
        ) AS gap_seconds
    FROM payments
),
sessions AS (
    SELECT
        payment_id, debtor_account,
        SUM(CASE WHEN gap_seconds IS NULL OR gap_seconds > ${max_gap} THEN 1 ELSE 0 END) OVER (
            PARTITION BY debtor_account ORDER BY created_ts, payment_id
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS session_id
    FROM gaps
),
sized AS (
    SELECT
        payment_id,
        COUNT(*) OVER (PARTITION BY debtor_account, session_id) AS session_size
    FROM sessions
)
SELECT payment_id, TRUE AS flag
FROM sized
WHERE session_size >= ${min_count}
