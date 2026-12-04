-- 003_reviewer_audit: record who verified or rejected a row, and whether the proof was
-- a physical measurement (for non-Samsung sources). Idempotent; no data is dropped.
ALTER TABLE part_compatibility
    ADD COLUMN IF NOT EXISTS reviewed_by TEXT,
    ADD COLUMN IF NOT EXISTS physical_measurement BOOLEAN NOT NULL DEFAULT FALSE;
