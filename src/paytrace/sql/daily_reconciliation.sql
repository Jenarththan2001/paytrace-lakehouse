-- Daily reconciliation per source file date and format:
-- every message received must end up as a clean payment, a quarantined
-- message or a duplicate. `balanced` is FALSE if any message went missing.
WITH received AS (
    SELECT regexp_extract(source_file, '[0-9]{4}-[0-9]{2}-[0-9]{2}', 0) AS file_date,
           msg_format, COUNT(*) AS received
    FROM bronze GROUP BY 1, 2
),
clean AS (
    SELECT regexp_extract(source_file, '[0-9]{4}-[0-9]{2}-[0-9]{2}', 0) AS file_date,
           msg_format, COUNT(*) AS clean_payments, ROUND(SUM(amount_usd), 2) AS total_usd
    FROM payments GROUP BY 1, 2
),
quarantined AS (
    SELECT regexp_extract(source_file, '[0-9]{4}-[0-9]{2}-[0-9]{2}', 0) AS file_date,
           msg_format, COUNT(*) AS quarantined
    FROM quarantine GROUP BY 1, 2
),
dups AS (
    SELECT regexp_extract(source_file, '[0-9]{4}-[0-9]{2}-[0-9]{2}', 0) AS file_date,
           msg_format, COUNT(*) AS duplicates
    FROM duplicates GROUP BY 1, 2
)
SELECT
    r.file_date, r.msg_format, r.received,
    COALESCE(c.clean_payments, 0) AS clean_payments,
    COALESCE(q.quarantined, 0)    AS quarantined,
    COALESCE(d.duplicates, 0)     AS duplicates,
    COALESCE(c.total_usd, 0)      AS total_usd,
    r.received = COALESCE(c.clean_payments, 0) + COALESCE(q.quarantined, 0) + COALESCE(d.duplicates, 0) AS balanced
FROM received r
LEFT JOIN clean c       ON c.file_date = r.file_date AND c.msg_format = r.msg_format
LEFT JOIN quarantined q ON q.file_date = r.file_date AND q.msg_format = r.msg_format
LEFT JOIN dups d        ON d.file_date = r.file_date AND d.msg_format = r.msg_format
ORDER BY r.file_date, r.msg_format
