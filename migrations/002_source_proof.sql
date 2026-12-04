-- 002_source_proof: record where and when a fitment row was checked.
-- Idempotent; safe to re-run. No data is dropped.
ALTER TABLE part_compatibility
    ADD COLUMN IF NOT EXISTS source_url TEXT,
    ADD COLUMN IF NOT EXISTS date_checked DATE;
