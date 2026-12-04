-- 004_part_dimensions: measurements of OEM parts and our aftermarket parts, entered by reviewers.
-- Each row is one reading. Several readings of the same measurement are allowed (repeat measurements).
-- Idempotent; safe to re-run. No data is dropped.
CREATE TABLE IF NOT EXISTS part_dimensions (
    dimension_id        SERIAL PRIMARY KEY,
    oem_part_id         INT REFERENCES oem_parts(oem_part_id)                 ON DELETE CASCADE,
    aftermarket_part_id INT REFERENCES aftermarket_parts(aftermarket_part_id) ON DELETE CASCADE,
    measurement         VARCHAR(30)  NOT NULL CHECK (measurement IN (
        'SHAFT_ROUND_DIAMETER', 'SHAFT_FLAT_WIDTH', 'SHAFT_LENGTH',
        'SOCKET_DIAMETER', 'SOCKET_DEPTH', 'SET_SCREW_DISTANCE',
        'OVERALL_HEIGHT', 'BASE_DIAMETER', 'OTHER')),
    value_mm            NUMERIC(8,3) NOT NULL CHECK (value_mm > 0 AND value_mm < 1000),
    basis               VARCHAR(25)  NOT NULL CHECK (basis IN ('PHYSICAL_MEASUREMENT', 'CAD_DESIGN')),
    source_url          TEXT CHECK (source_url IS NULL OR source_url LIKE 'https://%'),
    notes               TEXT,
    measured_by         TEXT         NOT NULL,
    date_measured       DATE         NOT NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK ((oem_part_id IS NOT NULL)::int + (aftermarket_part_id IS NOT NULL)::int = 1)
);

CREATE INDEX IF NOT EXISTS idx_part_dimensions_oem ON part_dimensions (oem_part_id);
CREATE INDEX IF NOT EXISTS idx_part_dimensions_aftermarket ON part_dimensions (aftermarket_part_id);
