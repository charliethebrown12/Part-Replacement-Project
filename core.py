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
       ap.price_usd, ap.availability, ap.stripe_price_id, ap.stock_qty, pc.compatibility_id, pc.confidence_score,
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



def product_by_sku(sku: str) -> dict | None:
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "SELECT aftermarket_part_id, sku, title, material, price_usd, availability, "
            "stripe_price_id, stock_qty, in_stock FROM aftermarket_parts WHERE sku = %s", (sku,))
        row = cur.fetchone()
        return dict(row) if row else None


def shop_catalog() -> list[dict]:
    """Aftermarket parts shown on the storefront (in_stock only)."""
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "SELECT aftermarket_part_id, sku, title, material, price_usd, availability, "
            "shaft_diameter_mm, stripe_price_id, stock_qty FROM aftermarket_parts WHERE in_stock "
            "ORDER BY sku")
        return [dict(r) for r in cur.fetchall()]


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


# ---------------------------------------------------------------- Dimensions
MEASUREMENTS = {
    "SHAFT_ROUND_DIAMETER": "Shaft: round diameter",
    "SHAFT_FLAT_WIDTH": "Shaft: width across the flats (D-flat)",
    "SHAFT_LENGTH": "Shaft: length",
    "SOCKET_DIAMETER": "Knob socket: inside diameter",
    "SOCKET_DEPTH": "Knob socket: depth",
    "SET_SCREW_DISTANCE": "Set-screw: distance from top face",
    "OVERALL_HEIGHT": "Knob: overall height",
    "BASE_DIAMETER": "Knob: base diameter",
    "OTHER": "Other (explain in notes)",
}
BASES = {
    "PHYSICAL_MEASUREMENT": "Measured on a real part",
    "CAD_DESIGN": "CAD design value (a target, not proof of fit)",
}
MM_PER_INCH = 25.4


def dimension_parts() -> dict:
    """OEM parts and our SKUs that readings can be attached to."""
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        # Canonical parts only: alias numbers (superseded rows like AP5917439) are not separate parts.
        cur.execute("SELECT oem_part_id AS id, part_number AS label FROM oem_parts "
                    "WHERE superseded_by_id IS NULL ORDER BY part_number")
        oem = [dict(r) for r in cur.fetchall()]
        cur.execute("SELECT aftermarket_part_id AS id, sku AS label FROM aftermarket_parts ORDER BY sku")
        ours = [dict(r) for r in cur.fetchall()]
    return {"OEM": oem, "AFTERMARKET": ours}


def add_dimension(kind: str, part_id: int, measurement: str, value: float, unit: str, basis: str,
                  *, measured_by: str, date_measured: date,
                  source_url: str | None = None, notes: str | None = None,
                  drawing_id: int | None = None) -> float:
    """Save one reading. Returns the value stored in millimetres."""
    if kind not in ("OEM", "AFTERMARKET"):
        raise ValueError("Choose an OEM part or one of our SKUs.")
    if measurement not in MEASUREMENTS:
        raise ValueError("Choose what was measured.")
    if basis not in BASES:
        raise ValueError("Say whether this is a measurement or a CAD value.")
    if unit not in ("mm", "in"):
        raise ValueError("Unit must be mm or in.")
    if not measured_by or not measured_by.strip():
        raise ValueError("Sign in before saving a reading.")
    if date_measured is None or date_measured > date.today():
        raise ValueError("Enter the date of the measurement (not in the future).")
    if value is None or value <= 0:
        raise ValueError("Enter a value greater than zero.")
    value_mm = round(float(value) * (MM_PER_INCH if unit == "in" else 1.0), 3)
    if not 0.1 <= value_mm <= 500:
        raise ValueError(f"{value_mm} mm is outside the expected range (0.1 to 500 mm). Check the unit.")
    source_url = (source_url or "").strip() or None
    if source_url and not source_url.lower().startswith("https://"):
        raise ValueError("The photo or sheet link must start with https://")
    if measurement == "OTHER" and not (notes and notes.strip()):
        raise ValueError("Explain what 'Other' is in the notes.")
    if drawing_id is not None:
        drawing_id = int(drawing_id)
    column = "oem_part_id" if kind == "OEM" else "aftermarket_part_id"
    with closing(connect()) as conn, conn.cursor() as cur:
        if drawing_id is not None:
            cur.execute(
                f"SELECT 1 FROM part_drawings WHERE drawing_id = %s AND {column} = %s",
                (drawing_id, part_id))
            if cur.fetchone() is None:
                raise ValueError("That drawing does not belong to the selected part.")
        cur.execute(
            f"INSERT INTO part_dimensions ({column}, drawing_id, measurement, value_mm, basis, source_url, notes, "
            "measured_by, date_measured) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (part_id, drawing_id, measurement, value_mm, basis, source_url, (notes or "").strip() or None,
             measured_by.strip(), date_measured))
        conn.commit()
    return value_mm


def delete_dimension(dimension_id: int, *, deleted_by: str) -> bool:
    """Remove a reading. Only the person who entered it can delete it."""
    if not deleted_by or not deleted_by.strip():
        raise ValueError("Sign in first.")
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM part_dimensions WHERE dimension_id = %s AND measured_by = %s",
                    (dimension_id, deleted_by.strip()))
        deleted = cur.rowcount == 1
        conn.commit()
    return deleted


def list_dimensions(kind: str, part_id: int) -> list[dict]:
    column = "oem_part_id" if kind == "OEM" else "aftermarket_part_id"
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            f"SELECT d.dimension_id, d.measurement, d.value_mm, d.basis, d.source_url, d.notes, "
            f"d.measured_by, d.date_measured, d.created_at, d.drawing_id, "
            f"dr.filename AS drawing_filename "
            f"FROM part_dimensions d "
            f"LEFT JOIN part_drawings dr ON dr.drawing_id = d.drawing_id "
            f"WHERE d.{column} = %s "
            "ORDER BY d.measurement, d.date_measured DESC, d.dimension_id DESC", (part_id,))
        return [dict(r) for r in cur.fetchall()]




DRAWING_MAX_BYTES = 10 * 1024 * 1024  # 10 MB
DRAWING_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".slddrw": "application/vnd.solidworks.drawing",
    ".sldprt": "application/vnd.solidworks.part",
    ".sldasm": "application/vnd.solidworks.assembly",
}


def _guess_mime(filename: str, reported: str | None) -> str:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext in DRAWING_MIME:
        return DRAWING_MIME[ext]
    if reported and reported.startswith(("image/", "application/pdf", "application/octet-stream")):
        return reported
    raise ValueError(
        "Upload a PNG, JPEG, WebP, PDF, or a SolidWorks file (.slddrw / .sldprt / .sldasm).")


def add_drawing(kind: str, part_id: int, *, filename: str, data: bytes, mime_type: str | None,
                uploaded_by: str, notes: str | None = None) -> int:
    """Store a drawing or PNG for a part. Returns drawing_id."""
    if kind not in ("OEM", "AFTERMARKET"):
        raise ValueError("Choose an OEM part or one of our SKUs.")
    if not uploaded_by or not uploaded_by.strip():
        raise ValueError("Sign in before uploading a drawing.")
    if not filename or not filename.strip():
        raise ValueError("The file needs a name.")
    if not data:
        raise ValueError("The file is empty.")
    if len(data) > DRAWING_MAX_BYTES:
        raise ValueError(f"File is too large ({len(data)} bytes). Max is 10 MB. Export a PNG of the sheet.")
    mime = _guess_mime(filename.strip(), mime_type)
    column = "oem_part_id" if kind == "OEM" else "aftermarket_part_id"
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO part_drawings ({column}, filename, mime_type, file_bytes, byte_size, "
            "uploaded_by, notes) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING drawing_id",
            (part_id, filename.strip(), mime, psycopg2.Binary(data), len(data),
             uploaded_by.strip(), (notes or "").strip() or None))
        drawing_id = cur.fetchone()[0]
        conn.commit()
    return drawing_id


def list_drawings(kind: str, part_id: int) -> list[dict]:
    column = "oem_part_id" if kind == "OEM" else "aftermarket_part_id"
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            f"SELECT drawing_id, filename, mime_type, byte_size, uploaded_by, notes, created_at "
            f"FROM part_drawings WHERE {column} = %s ORDER BY created_at DESC, drawing_id DESC",
            (part_id,))
        return [dict(r) for r in cur.fetchall()]


def get_drawing(drawing_id: int) -> dict | None:
    with closing(connect()) as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "SELECT drawing_id, filename, mime_type, file_bytes, byte_size, uploaded_by, notes, "
            "created_at, oem_part_id, aftermarket_part_id "
            "FROM part_drawings WHERE drawing_id = %s", (drawing_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def delete_drawing(drawing_id: int, *, deleted_by: str) -> bool:
    if not deleted_by or not deleted_by.strip():
        raise ValueError("Sign in first.")
    with closing(connect()) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM part_drawings WHERE drawing_id = %s AND uploaded_by = %s",
                    (drawing_id, deleted_by.strip()))
        deleted = cur.rowcount == 1
        conn.commit()
    return deleted


def compare_dimensions(oem_rows: list[dict], our_rows: list[dict]) -> list[dict]:
    """One line per measurement: average physical reading on the OEM part vs. on ours, and the gap.

    CAD design values are shown separately and never counted as a physical match.
    """
    def physical(rows, key):
        return [float(r["value_mm"]) for r in rows
                if r["measurement"] == key and r["basis"] == "PHYSICAL_MEASUREMENT"]

    def cad(rows, key):
        return [float(r["value_mm"]) for r in rows
                if r["measurement"] == key and r["basis"] == "CAD_DESIGN"]

    def avg(values):
        return round(sum(values) / len(values), 3) if values else None

    out = []
    for key, label in MEASUREMENTS.items():
        o, a, c = physical(oem_rows, key), physical(our_rows, key), cad(our_rows, key)
        if not (o or a or c):
            continue
        o_avg, a_avg = avg(o), avg(a)
        out.append({
            "Measurement": label,
            "OEM readings": len(o), "OEM avg (mm)": o_avg,
            "Ours measured": len(a), "Ours avg (mm)": a_avg,
            "Difference (mm)": round(a_avg - o_avg, 3) if o_avg is not None and a_avg is not None else None,
            "Our CAD value (mm)": avg(c),
        })
    return out
