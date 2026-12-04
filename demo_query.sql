-- Demo lookup. Change the search term in the WITH clause and re-run.
-- Works for a model number OR any OEM part number (current, superseded, alias).
--
--   Try:  'NX58H5650WS'   exact model, direct OEM match
--         'DG64-00347A'   superseded part -> resolves to DG64-00473A
--         'AP5917439'     retailer alias   -> resolves to DG64-00473A
--         'ZZ99'          no match (edge case)

WITH search AS (SELECT upper('DG64-00347A') AS q)
SELECT
    a.brand,
    a.model_number,
    o.part_number      AS matched_oem_part,
    canon.part_number  AS canonical_oem_part,
    ap.sku             AS aftermarket_sku,
    ap.material,
    ap.price_usd,
    pc.confidence_score,
    pc.verification_status,
    pc.source_type,
    pc.source_excerpt
FROM search s
JOIN part_compatibility pc ON TRUE
JOIN appliances        a     ON a.appliance_id        = pc.appliance_id
JOIN oem_parts         o     ON o.oem_part_id         = pc.oem_part_id
JOIN oem_canonical     oc    ON oc.oem_part_id        = o.oem_part_id
JOIN oem_parts         canon ON canon.oem_part_id     = oc.canonical_oem_part_id
JOIN aftermarket_parts ap    ON ap.aftermarket_part_id = pc.aftermarket_part_id
WHERE pc.verification_status <> 'REJECTED'
  AND (
        a.model_number = s.q
     OR oc.canonical_oem_part_id IN (
            SELECT oc2.canonical_oem_part_id
            FROM oem_parts o2
            JOIN oem_canonical oc2 ON oc2.oem_part_id = o2.oem_part_id
            WHERE o2.part_number = s.q)
      )
ORDER BY (pc.verification_status = 'HUMAN_VERIFIED') DESC,
         pc.confidence_score DESC;

-- For the "indexing" slide / report:
-- EXPLAIN ANALYZE <the query above>;
