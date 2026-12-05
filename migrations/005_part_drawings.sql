-- 005_part_drawings: SolidWorks drawings / PNG exports attached to a part.
-- Files are stored in Postgres (BYTEA). Native .slddrw files are evidence only;
-- the app cannot read dimensions out of them. Prefer a PNG/PDF export for preview.
-- Idempotent; safe to re-run. No data is dropped.
CREATE TABLE IF NOT EXISTS part_drawings (
    drawing_id          SERIAL PRIMARY KEY,
    oem_part_id         INT REFERENCES oem_parts(oem_part_id)                 ON DELETE CASCADE,
    aftermarket_part_id INT REFERENCES aftermarket_parts(aftermarket_part_id) ON DELETE CASCADE,
    filename            TEXT         NOT NULL,
    mime_type           TEXT         NOT NULL,
    file_bytes          BYTEA        NOT NULL,
    byte_size           INT          NOT NULL CHECK (byte_size > 0 AND byte_size <= 10485760),
    uploaded_by         TEXT         NOT NULL,
    notes               TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK ((oem_part_id IS NOT NULL)::int + (aftermarket_part_id IS NOT NULL)::int = 1)
);

CREATE INDEX IF NOT EXISTS idx_part_drawings_oem ON part_drawings (oem_part_id);
CREATE INDEX IF NOT EXISTS idx_part_drawings_aftermarket ON part_drawings (aftermarket_part_id);

ALTER TABLE part_dimensions
    ADD COLUMN IF NOT EXISTS drawing_id INT REFERENCES part_drawings(drawing_id) ON DELETE SET NULL;
