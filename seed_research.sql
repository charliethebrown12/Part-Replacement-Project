-- ============================================================================
-- Research seed: Samsung DG64-00473A burner knob. Desk research, NOT verified.
-- Run AFTER schema.sql:  psql "$DATABASE_URL" -f seed_research.sql
-- All compat rows are AI_EXTRACTED. Nothing is HUMAN_VERIFIED.
-- SOURCES (confirm each page before trusting; URLs are search entry points):
--   AppliancePartsPros: https://www.appliancepartspros.com/  (search DG64-00473A; "fits 21 models" table)
--   PartSelect:         https://www.partselect.com/          (search PS9606608; ~$87.87)
--   samsungpartsusa:    https://www.samsungpartsusa.com/     (~$85.95)
-- ============================================================================
BEGIN;

-- Appliances (model numbers normalized: no /AA suffix)
INSERT INTO appliances (brand, model_number, appliance_type) VALUES
 ('Samsung','NX58F5700WS','Gas Range'),
 ('Samsung','NX58H5600SS','Gas Range'),
 ('Samsung','NX58H5650WS','Gas Range'),
 ('Samsung','NX58J7750SS','Gas Range'),
 ('Samsung','NX58K7850SS','Gas Range'),
 ('Samsung','NX58M6850SS','Gas Range'),
 ('Samsung','NX58R5601SS','Gas Range'),
 ('Samsung','NX58T5601SS','Gas Range'),
 ('Samsung','NX58T7511SS','Gas Range')
ON CONFLICT (model_number) DO NOTHING;

-- Canonical OEM part
INSERT INTO oem_parts (part_number, part_name, material)
VALUES ('DG64-00473A','Burner Control Knob (Stainless Finish)','Plastic')
ON CONFLICT (part_number) DO UPDATE SET part_name = EXCLUDED.part_name;

-- Aliases pointing to canonical. SOURCE: AppliancePartsPros / PartSelect cross-reference lists.
-- DG64-00473B = black finish cosmetic variant, same mechanical fit (treated as alias).
INSERT INTO oem_parts (part_number, part_name, material, superseded_by_id)
SELECT v.pn, v.nm, 'Plastic', (SELECT oem_part_id FROM oem_parts WHERE part_number='DG64-00473A')
FROM (VALUES
  ('AP5917439',   'Retailer cross-reference alias (AppliancePartsPros)'),
  ('PS9606608',   'Retailer cross-reference alias (PartSelect)'),
  ('3447565',     'Cross-reference alias'),
  ('EAP9606608',  'Cross-reference alias'),
  ('DG64-00473B', 'Burner Control Knob (Black Finish, cosmetic variant)'),
  -- LOW CONFIDENCE: only aftermarket sellers claim 00473A replaced 00347A; no Samsung source found.
  ('DG64-00347A', 'Burner Control Knob (Legacy; supersession per sellers only)')
) AS v(pn, nm)
ON CONFLICT (part_number) DO UPDATE SET superseded_by_id = EXCLUDED.superseded_by_id;

-- Our aftermarket SKU. shaft_diameter_mm is a PLACEHOLDER: aftermarket listing says D-shaft opening ~0.45 in
-- (~11.4 mm); that is a knob opening, not verified. Brother must caliper before trusting.
INSERT INTO aftermarket_parts (sku, title, material, shaft_diameter_mm, price_usd, availability)
VALUES ('APM-SS-473A','Solid Stainless Steel Stove Knob (replaces DG64-00473A)','304 Stainless Steel',6.00,NULL,'COMING_SOON')
ON CONFLICT (sku) DO NOTHING;

-- Compatibility: 9 models x canonical OEM
INSERT INTO part_compatibility
  (appliance_id, oem_part_id, aftermarket_part_id, confidence_score,
   verification_status, source_type, source_excerpt)
SELECT a.appliance_id, o.oem_part_id, ap.aftermarket_part_id, 0.80, 'AI_EXTRACTED',
       'AppliancePartsPros',
       'Model listed in AppliancePartsPros "fits 21 models" table for DG64-00473A (paraphrase; unverified).'
FROM appliances a
JOIN oem_parts o ON o.part_number = 'DG64-00473A'
JOIN aftermarket_parts ap ON ap.sku = 'APM-SS-473A'
WHERE a.model_number IN ('NX58F5700WS','NX58H5600SS','NX58H5650WS','NX58J7750SS','NX58K7850SS',
                         'NX58M6850SS','NX58R5601SS','NX58T5601SS','NX58T7511SS')
ON CONFLICT (appliance_id, oem_part_id, aftermarket_part_id) DO UPDATE
  SET source_type = EXCLUDED.source_type,
      source_excerpt = EXCLUDED.source_excerpt,
      confidence_score = EXCLUDED.confidence_score
  WHERE part_compatibility.verification_status = 'AI_EXTRACTED';

-- Low-confidence legacy row: cites sellers, not Samsung
INSERT INTO part_compatibility
  (appliance_id, oem_part_id, aftermarket_part_id, confidence_score,
   verification_status, source_type, source_excerpt)
SELECT a.appliance_id, o.oem_part_id, ap.aftermarket_part_id, 0.50, 'AI_EXTRACTED',
       'Parts Cross-Reference',
       'Aftermarket sellers state DG64-00473A replaces DG64-00347A; no Samsung source found.'
FROM appliances a
JOIN oem_parts o ON o.part_number = 'DG64-00347A'
JOIN aftermarket_parts ap ON ap.sku = 'APM-SS-473A'
WHERE a.model_number = 'NX58J7750SS'
ON CONFLICT (appliance_id, oem_part_id, aftermarket_part_id) DO UPDATE
  SET source_type = EXCLUDED.source_type,
      source_excerpt = EXCLUDED.source_excerpt,
      confidence_score = EXCLUDED.confidence_score
  WHERE part_compatibility.verification_status = 'AI_EXTRACTED';

COMMIT;
