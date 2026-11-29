-- Every clean payment with one boolean column per rule and a flag count.
SELECT
    p.payment_id, p.msg_format, p.created_ts, p.payment_date,
    p.debtor_account, p.debtor_name, p.debtor_country,
    p.creditor_name, p.creditor_country,
    p.currency, p.amount, p.amount_usd,
    COALESCE(st.flag, FALSE) AS structuring,
    COALESCE(ve.flag, FALSE) AS velocity,
    COALESCE(sa.flag, FALSE) AS sanctioned,
    COALESCE(hr.flag, FALSE) AS high_risk,
    CAST(COALESCE(st.flag, FALSE) AS INT) + CAST(COALESCE(ve.flag, FALSE) AS INT)
      + CAST(COALESCE(sa.flag, FALSE) AS INT) + CAST(COALESCE(hr.flag, FALSE) AS INT) AS flag_count
FROM payments p
LEFT JOIN flags_structuring st ON st.payment_id = p.payment_id
LEFT JOIN flags_velocity    ve ON ve.payment_id = p.payment_id
LEFT JOIN flags_sanctioned  sa ON sa.payment_id = p.payment_id
LEFT JOIN flags_high_risk   hr ON hr.payment_id = p.payment_id
