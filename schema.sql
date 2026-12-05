-- ============================================================================
-- CS 452 Final Project: AppliancePartMatch AI
-- Core relational schema + sample seed data for the beachhead SKU (DG64-00473A)
--
-- Run:  psql -d appliancepartmatch -f schema.sql
--
-- NOTE: All seed rows are SAMPLE DATA for the demo. Verify real model numbers,
-- part numbers and fitment before presenting them as fact.
-- ============================================================================

DROP VIEW  IF EXISTS oem_canonical CASCADE;
DROP TABLE IF EXISTS search_log         CASCADE;
DROP TABLE IF EXISTS orders             CASCADE;
DROP TABLE IF EXISTS part_dimensions    CASCADE;
DROP TABLE IF EXISTS part_drawings      CASCADE;
DROP TABLE IF EXISTS part_compatibility CASCADE;
DROP TABLE IF EXISTS aftermarket_parts  CASCADE;
DROP TABLE IF EXISTS oem_parts          CASCADE;
DROP TABLE IF EXISTS appliances         CASCADE;

-- 1. Appliances: specific consumer appliance models
CREATE TABLE appliances (
    appliance_id   SERIAL PRIMARY KEY,
    brand          VARCHAR(50) NOT NULL,
    model_number   VARCHAR(50) NOT NULL UNIQUE,
    appliance_type VARCHAR(50) NOT NULL,          -- e.g. 'Gas Range'
    release_year   INT,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. OEM parts: self-referencing FK models "superseded by" chains
CREATE TABLE oem_parts (
    oem_part_id      SERIAL PRIMARY KEY,
    part_number      VARCHAR(50)  NOT NULL UNIQUE,
    part_name        VARCHAR(150) NOT NULL,
    material         VARCHAR(50)  DEFAULT 'Plastic',
    superseded_by_id INT REFERENCES oem_parts(oem_part_id) ON DELETE SET NULL,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (superseded_by_id IS NULL OR superseded_by_id <> oem_part_id)
);

-- 3. Aftermarket parts: our metal replacement SKUs
CREATE TABLE aftermarket_parts (
    aftermarket_part_id SERIAL PRIMARY KEY,
    sku                 VARCHAR(50)  NOT NULL UNIQUE,
    title               VARCHAR(150) NOT NULL,
    material            VARCHAR(80)  NOT NULL,    -- e.g. '304 Stainless Steel'
    shaft_diameter_mm   NUMERIC(5,2) NOT NULL,
    price_usd           NUMERIC(8,2) CHECK (price_usd >= 0),   -- NULL until priced
    availability        VARCHAR(20)  NOT NULL DEFAULT 'COMING_SOON'
        CHECK (availability IN ('COMING_SOON','AVAILABLE','DISCONTINUED')),
    stripe_price_id     TEXT,
    stock_qty           INT NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    in_stock            BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Part compatibility: many-to-many junction, enriched with provenance
CREATE TABLE part_compatibility (
    compatibility_id    SERIAL PRIMARY KEY,
    appliance_id        INT NOT NULL REFERENCES appliances(appliance_id)               ON DELETE CASCADE,
    oem_part_id         INT NOT NULL REFERENCES oem_parts(oem_part_id)                 ON DELETE CASCADE,
    aftermarket_part_id INT NOT NULL REFERENCES aftermarket_parts(aftermarket_part_id) ON DELETE CASCADE,
    confidence_score    NUMERIC(3,2) NOT NULL CHECK (confidence_score BETWEEN 0 AND 1),
    verification_status VARCHAR(20) NOT NULL DEFAULT 'AI_EXTRACTED'
        CHECK (verification_status IN ('AI_EXTRACTED', 'HUMAN_VERIFIED', 'REJECTED')),
    source_type         VARCHAR(50),              -- 'Repair Forum', 'Service Manual', ...
    source_excerpt      TEXT,
    source_url          TEXT,                     -- migration 002: page or sheet that proves the fit
    date_checked        DATE,                     -- migration 002
    reviewed_by         TEXT,                     -- migration 003: reviewer who verified/rejected
    physical_measurement BOOLEAN NOT NULL DEFAULT FALSE,  -- migration 003
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (appliance_id, oem_part_id, aftermarket_part_id)
);

-- Indexes for fast lookups (unique constraints already index model_number,
-- part_number and sku; these cover the FK joins and the sort).
CREATE INDEX idx_compat_appliance  ON part_compatibility(appliance_id);
CREATE INDEX idx_compat_oem        ON part_compatibility(oem_part_id);
CREATE INDEX idx_compat_aftermkt   ON part_compatibility(aftermarket_part_id);
CREATE INDEX idx_compat_confidence ON part_compatibility(confidence_score DESC);
CREATE INDEX idx_oem_superseded_by ON oem_parts(superseded_by_id);

-- View: resolve ANY OEM part number to the end of its superseded chain.
-- Handles multi-hop chains (A -> B -> C) and is depth-limited to survive bad
-- data / cycles.
CREATE VIEW oem_canonical AS
WITH RECURSIVE chain AS (
    SELECT oem_part_id AS start_id, oem_part_id AS current_id,
           superseded_by_id, 0 AS depth
    FROM oem_parts
    UNION ALL
    SELECT c.start_id, o.oem_part_id, o.superseded_by_id, c.depth + 1
    FROM chain c
    JOIN oem_parts o ON o.oem_part_id = c.superseded_by_id
    WHERE c.depth < 10
)
SELECT start_id   AS oem_part_id,
       current_id AS canonical_oem_part_id,
       depth      AS hops
FROM chain
WHERE superseded_by_id IS NULL;

-- 5. Search log: every customer search. Zero-result searches are the
--    demand signal for which fitment data to add next.
-- Measurements of OEM and aftermarket parts (migration 004)
CREATE TABLE part_drawings (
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

CREATE INDEX idx_part_drawings_oem ON part_drawings (oem_part_id);
CREATE INDEX idx_part_drawings_aftermarket ON part_drawings (aftermarket_part_id);

CREATE TABLE part_dimensions (
    dimension_id        SERIAL PRIMARY KEY,
    oem_part_id         INT REFERENCES oem_parts(oem_part_id)                 ON DELETE CASCADE,
    aftermarket_part_id INT REFERENCES aftermarket_parts(aftermarket_part_id) ON DELETE CASCADE,
    drawing_id          INT REFERENCES part_drawings(drawing_id)              ON DELETE SET NULL,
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

CREATE INDEX idx_part_dimensions_oem ON part_dimensions (oem_part_id);
CREATE INDEX idx_part_dimensions_aftermarket ON part_dimensions (aftermarket_part_id);

CREATE TABLE orders (
    order_id              SERIAL PRIMARY KEY,
    stripe_session_id     TEXT NOT NULL UNIQUE,
    stripe_payment_intent TEXT,
    sku                   TEXT NOT NULL,
    quantity              INT  NOT NULL DEFAULT 1 CHECK (quantity > 0),
    amount_total_cents    INT,
    currency              TEXT,
    customer_email        TEXT,
    status                TEXT NOT NULL DEFAULT 'paid'
        CHECK (status IN ('paid', 'fulfilled', 'refunded', 'cancelled')),
    created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_orders_sku ON orders (sku);

CREATE TABLE search_log (
    search_id        SERIAL PRIMARY KEY,
    query_text       VARCHAR(100) NOT NULL,
    normalized_query VARCHAR(100) NOT NULL,
    result_count     INT NOT NULL CHECK (result_count >= 0),
    searched_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_search_log_time ON search_log(searched_at);

-- ============================================================================
-- Seed data (SAMPLE - verify before claiming as fact)
-- ============================================================================

INSERT INTO appliances (brand, model_number, appliance_type, release_year) VALUES
('Samsung', 'NX58H5600SS', 'Gas Range', 2016),
('Samsung', 'NX58H5650WS', 'Gas Range', 2017),
('Samsung', 'NX58J7750SS', 'Gas Range', 2018),
('Samsung', 'NX58K7850SS', 'Gas Range', 2019);

-- Canonical part first, then rows that point at it
INSERT INTO oem_parts (part_number, part_name, material, superseded_by_id) VALUES
('DG64-00473A', 'Burner Control Knob (Stainless Finish)', 'Plastic', NULL);

INSERT INTO oem_parts (part_number, part_name, material, superseded_by_id) VALUES
('DG64-00347A', 'Burner Control Knob (Legacy)', 'Plastic',
    (SELECT oem_part_id FROM oem_parts WHERE part_number = 'DG64-00473A')),
('AP5917439',   'Retailer cross-reference alias', 'Plastic',
    (SELECT oem_part_id FROM oem_parts WHERE part_number = 'DG64-00473A'));

INSERT INTO aftermarket_parts (sku, title, material, shaft_diameter_mm, price_usd, availability) VALUES
('APM-SS-473A', 'Solid Stainless Steel Stove Knob (replaces DG64-00473A)',
 '304 Stainless Steel', 6.00, NULL, 'COMING_SOON');

-- Compatibility rows. Looked up by natural keys so no hard-coded IDs.
-- All start as AI_EXTRACTED; promote to HUMAN_VERIFIED only after you check.
INSERT INTO part_compatibility
    (appliance_id, oem_part_id, aftermarket_part_id,
     confidence_score, verification_status, source_type, source_excerpt)
SELECT a.appliance_id, o.oem_part_id, ap.aftermarket_part_id,
       v.conf, 'AI_EXTRACTED', v.stype, v.excerpt
FROM (VALUES
    ('NX58H5600SS', 'DG64-00473A', 'APM-SS-473A', 0.95, 'Service Manual',
     '[SAMPLE] Knob DG64-00473A listed as control knob for NX58H5600SS.'),
    ('NX58H5650WS', 'DG64-00473A', 'APM-SS-473A', 0.90, 'Repair Forum',
     '[SAMPLE] OEM knob DG64-00473A cracked on NX58H5650WS; 6mm D-shaft metal replacement fit.'),
    ('NX58J7750SS', 'DG64-00347A', 'APM-SS-473A', 0.85, 'Parts Cross-Reference',
     '[SAMPLE] Legacy DG64-00347A superseded by DG64-00473A on NX58J7750SS.'),
    ('NX58K7850SS', 'DG64-00473A', 'APM-SS-473A', 0.80, 'Repair Forum',
     '[SAMPLE] Reports of 6.0mm D-shaft knob fitting NX58K7850SS.')
) AS v(model, oem, sku, conf, stype, excerpt)
JOIN appliances        a  ON a.model_number = v.model
JOIN oem_parts         o  ON o.part_number  = v.oem
JOIN aftermarket_parts ap ON ap.sku         = v.sku;

-- After you personally verify a row (e.g. with calipers), promote it:
-- UPDATE part_compatibility SET verification_status = 'HUMAN_VERIFIED', confidence_score = 0.99
-- WHERE appliance_id = (SELECT appliance_id FROM appliances WHERE model_number = 'NX58H5600SS');
