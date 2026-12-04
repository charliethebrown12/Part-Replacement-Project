-- 001_availability: replace the placeholder price with an availability state.
-- Idempotent; safe to re-run. No data is dropped.
ALTER TABLE aftermarket_parts
    ADD COLUMN IF NOT EXISTS availability VARCHAR(20) NOT NULL DEFAULT 'COMING_SOON'
    CHECK (availability IN ('COMING_SOON','AVAILABLE','DISCONTINUED'));

ALTER TABLE aftermarket_parts ALTER COLUMN price_usd DROP NOT NULL;

UPDATE aftermarket_parts SET price_usd = NULL, availability = 'COMING_SOON'
WHERE sku = 'APM-SS-473A';
