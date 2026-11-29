-- Daily volume with a 7-day moving average and the change against the average.
WITH daily AS (
    SELECT payment_date, COUNT(*) AS payments, ROUND(SUM(amount_usd), 2) AS total_usd,
           SUM(CASE WHEN flag_count > 0 THEN 1 ELSE 0 END) AS flagged
    FROM scored
    GROUP BY payment_date
)
SELECT
    payment_date, payments, total_usd, flagged,
    ROUND(AVG(payments) OVER (ORDER BY payment_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS payments_7d_avg,
    ROUND(AVG(total_usd) OVER (ORDER BY payment_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS total_usd_7d_avg,
    ROUND(total_usd / LAG(total_usd) OVER (ORDER BY payment_date) - 1, 4) AS total_usd_change_vs_prev_day
FROM daily
ORDER BY payment_date
