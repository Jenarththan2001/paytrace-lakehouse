-- Sanctions screening: debtor or creditor name equals an OFAC SDN name or alias
-- after normalisation (upper case, punctuation removed, spaces collapsed).
-- Exact matching only; fuzzy matching is listed as future work in the README.
SELECT DISTINCT p.payment_id, TRUE AS flag
FROM payments p
JOIN sanctions s
  ON s.name_norm = p.creditor_name_norm OR s.name_norm = p.debtor_name_norm
