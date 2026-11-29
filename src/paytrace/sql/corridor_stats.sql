-- Country corridors (debtor country -> creditor country) ranked by flag rate.
-- Corridors with fewer than ${min_payments} payments are ignored, so a corridor
-- with one flagged payment out of two does not top the ranking.
WITH corridor AS (
    SELECT
        debtor_country, creditor_country,
        COUNT(*)                                       AS payments,
        ROUND(SUM(amount_usd), 2)                      AS total_usd,
        ROUND(AVG(amount_usd), 2)                      AS avg_usd,
        SUM(CASE WHEN flag_count > 0 THEN 1 ELSE 0 END) AS flagged
    FROM scored
    GROUP BY debtor_country, creditor_country
    HAVING COUNT(*) >= ${min_payments}
)
SELECT
    debtor_country, creditor_country, payments, total_usd, avg_usd, flagged,
    ROUND(flagged / payments, 4)                                   AS flag_rate,
    RANK() OVER (ORDER BY flagged / payments DESC, payments DESC)  AS risk_rank
FROM corridor
ORDER BY risk_rank
