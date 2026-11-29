-- High-risk jurisdiction: debtor or creditor country is on the FATF call-for-action list.
SELECT DISTINCT p.payment_id, TRUE AS flag
FROM payments p
JOIN fatf f
  ON f.iso2 = p.creditor_country OR f.iso2 = p.debtor_country
WHERE f.list = 'call_for_action'
