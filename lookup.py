#!/usr/bin/env python3
"""CLI compatibility lookup.  python lookup.py NX58J7750SS   |   python lookup.py DG64-00347A"""
import os
import sys

import psycopg2
import psycopg2.extras

QUERY = """
SELECT a.brand, a.model_number, o.part_number AS matched_oem, canon.part_number AS canonical_oem,
       ap.sku, ap.material, ap.price_usd, ap.availability, pc.confidence_score, pc.verification_status,
       pc.source_type, pc.source_excerpt
FROM part_compatibility pc
JOIN appliances        a     ON a.appliance_id         = pc.appliance_id
JOIN oem_parts         o     ON o.oem_part_id          = pc.oem_part_id
JOIN oem_canonical     oc    ON oc.oem_part_id         = o.oem_part_id
JOIN oem_parts         canon ON canon.oem_part_id      = oc.canonical_oem_part_id
JOIN aftermarket_parts ap    ON ap.aftermarket_part_id = pc.aftermarket_part_id
WHERE pc.verification_status <> 'REJECTED'
  AND (a.model_number = %(q)s
       OR oc.canonical_oem_part_id IN (
            SELECT oc2.canonical_oem_part_id FROM oem_parts o2
            JOIN oem_canonical oc2 ON oc2.oem_part_id = o2.oem_part_id
            WHERE o2.part_number = %(q)s))
ORDER BY (pc.verification_status = 'HUMAN_VERIFIED') DESC, pc.confidence_score DESC
"""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    q = sys.argv[1].strip().upper()
    conn = psycopg2.connect(os.environ.get("DATABASE_URL", "postgresql://localhost/appliancepartmatch"))
    with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
        cur.execute(QUERY, {"q": q})
        rows = cur.fetchall()
    print(f"\nSearch: {q}")
    if not rows:
        print("  No verified or extracted match found. (Unknown model/part: do NOT sell as compatible.)")
        return
    for r in rows:
        print("-" * 78)
        print(f"  {r['brand']} {r['model_number']}   OEM {r['matched_oem']} -> {r['canonical_oem']}")
        price = (f"${r['price_usd']}" if r['availability'] == 'AVAILABLE' and r['price_usd'] is not None
                 else "Coming soon")
        print(f"  FITS: {r['sku']} ({r['material']}) {price}")
        print(f"  confidence {r['confidence_score']}  [{r['verification_status']}]  via {r['source_type']}")
        print(f"  evidence: {r['source_excerpt']}")
    print("-" * 78)


if __name__ == "__main__":
    main()
