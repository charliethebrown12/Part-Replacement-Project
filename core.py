"""Database logic shared by the web app (app.py) and the CLI (lookup.py)."""
import os
from contextlib import closing
from datetime import date

import psycopg2
import psycopg2.extras

import auth

def _database_url() -> str:
    """Env var first, then Streamlit secrets (if running under Streamlit), then local default."""
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    try:
        import streamlit as st
        url = st.secrets.get("DATABASE_URL")
        if url:
            return url
    except Exception:  # streamlit not installed, or no secrets file
        pass
    return "postgresql://localhost/appliancepartmatch"

SEARCH_SQL = """
SELECT a.brand, a.model_number, o.part_number AS matched_oem,
       canon.part_number AS canonical_oem, ap.sku, ap.title, ap.material,
       ap.price_usd, ap.availability, pc.compatibility_id, pc.confidence_score,
       pc.verification_status, pc.source_type, pc.source_excerpt
FROM part_compatibility pc
JOIN appliances        a     ON a.appliance_id          = pc.appliance_id
JOIN oem_parts         o     ON o.oem_part_id           = pc.oem_part_id
JOIN oem_canonical     oc    ON oc.oem_part_id          = o.oem_part_id
JOIN oem_parts         canon ON canon.oem_part_id       = oc.canonical_oem_part_id
JOIN aftermarket_parts ap    ON ap.aftermarket_part_id  = pc.aftermarket_part_id
WHERE pc.verification_status <> 'REJECTED'
  AND ap.in_stock
  AND (a.model_number = %(q)s
       OR oc.canonical_oem_part_id IN (
            SELECT oc2.canonical_oem_part_id
            FROM oem_parts o2
            JOIN oem_canonical oc2 ON oc2.oem_part_id = o2.oem_part_id
            WHERE o2.part_number = %(q)s))
ORDER BY (pc.verification_status = 'HUMAN_VERIFIED') DESC,
         pc.confidence_score DESC
"""


def connect():
    return psycopg2.connect(_database_url())


def normalize(raw: str) -> str:
    """'nx58h5600ss/aa ' -> 'NX58H5600SS'. Strips spaces and the /AA-style suffix."""
    return raw.strip().upper().replace(" ", "").split("/")[0]


def search(raw: str) -> list[dict]:
    q = normalize(raw)
    if not q:
        return []
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(SEARCH_SQL, {"q": q})
        return [dict(r) for r in cur.fetchall()]


def log_search(raw: str, result_count: int) -> None:
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO search_log (query_text, normalized_query, result_count) VALUES (%s, %s, %s)",
            (raw[:100], normalize(raw)[:100], result_count))
        conn.commit()


def pending_rows() -> list[dict]:
    """AI-extracted rows waiting for a human to verify or reject them."""
    sql = """
        SELECT pc.compatibility_id, a.model_number, o.part_number AS oem_part,
               ap.sku, pc.confidence_score, pc.source_type, pc.source_excerpt
        FROM part_compatibility pc
        JOIN appliances a        ON a.appliance_id = pc.appliance_id
        JOIN oem_parts o         ON o.oem_part_id = pc.oem_part_id
        JOIN aftermarket_parts ap ON ap.aftermarket_part_id = pc.aftermarket_part_id
        WHERE pc.verification_status = 'AI_EXTRACTED'
        ORDER BY pc.confidence_score DESC"""
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql)
        return [dict(r) for r in cur.fetchall()]


def set_status(compatibility_id: int, status: str, *, reviewed_by: str,
               source_url: str | None = None, date_checked: date | None = None,
               physical_measurement: bool = False) -> None:
    """Verify or reject a row and record who did it.

    Verifying needs: an https:// source URL, the date checked, and either a Samsung-controlled
    source (samsung.com / samsungparts.com) or physical_measurement=True for any other https link.
    """
    if status not in ("HUMAN_VERIFIED", "REJECTED"):
        raise ValueError(status)
    if not reviewed_by or not reviewed_by.strip():
        raise ValueError("Sign in before changing a row.")
    if status == "HUMAN_VERIFIED":
        if not source_url or not source_url.strip().lower().startswith("https://"):
            raise ValueError("Verifying a row needs an https:// source URL.")
        if date_checked is None:
            raise ValueError("Verifying a row needs the date you checked it.")
        source_url = source_url.strip()
        if not auth.is_samsung_source(source_url) and not physical_measurement:
            raise ValueError("This source is not samsung.com or samsungparts.com. "
                             "Tick 'physical measurement' only if it shows a real part you measured.")
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE part_compatibility SET verification_status = %s, reviewed_by = %s, "
            "source_url = COALESCE(%s, source_url), date_checked = COALESCE(%s, date_checked), "
            "physical_measurement = %s WHERE compatibility_id = %s",
            (status, reviewed_by.strip(), source_url, date_checked,
             bool(physical_measurement) if status == "HUMAN_VERIFIED" else False, compatibility_id))
        conn.commit()


def metrics() -> dict:
    sql = """
        SELECT
          (SELECT count(*) FROM search_log)                                   AS total_searches,
          (SELECT count(*) FROM search_log WHERE result_count > 0)            AS searches_with_match,
          (SELECT count(*) FROM part_compatibility
             WHERE verification_status = 'HUMAN_VERIFIED')                    AS verified_rows,
          (SELECT count(*) FROM part_compatibility
             WHERE verification_status = 'AI_EXTRACTED')                      AS pending_rows"""
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql)
        m = dict(cur.fetchone())
        cur.execute("""
            SELECT normalized_query, count(*) AS searches
            FROM search_log WHERE result_count = 0
            GROUP BY normalized_query ORDER BY searches DESC, normalized_query LIMIT 20""")
        m["no_match_queries"] = [dict(r) for r in cur.fetchall()]
    return m
