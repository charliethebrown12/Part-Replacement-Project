"""Import scraped fitment rows as AI_EXTRACTED.

CSV columns: brand, model_number, oem_part_number, source_url, source_excerpt
Usage: DATABASE_URL=... python scripts/import_compatibility_csv.py rows.csv [AFTERMARKET_SKU]
The OEM part must already exist in oem_parts. Never sets HUMAN_VERIFIED.
"""
import csv
import os
import sys

import psycopg2


def norm(s: str) -> str:
    return s.strip().upper().replace(" ", "").split("/")[0]


def main(path: str, sku: str = "APM-SS-473A") -> None:
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    added = skipped = 0
    with conn, conn.cursor() as cur, open(path, newline="", encoding="utf-8") as f:
        cur.execute("SELECT aftermarket_part_id FROM aftermarket_parts WHERE sku=%s", (sku,))
        row = cur.fetchone()
        if not row:
            sys.exit(f"Unknown aftermarket SKU {sku}")
        apid = row[0]
        for r in csv.DictReader(f):
            model, oem = norm(r["model_number"]), norm(r["oem_part_number"])
            cur.execute("""INSERT INTO appliances (brand, model_number, appliance_type)
                           VALUES (%s,%s,'Gas Range') ON CONFLICT (model_number) DO NOTHING""",
                        (r["brand"].strip(), model))
            cur.execute("SELECT oem_part_id FROM oem_parts WHERE part_number=%s", (oem,))
            o = cur.fetchone()
            if not o:
                print(f"skip {model}: unknown OEM part {oem}")
                skipped += 1
                continue
            excerpt = f"{r['source_excerpt'].strip()} [{r['source_url'].strip()}]"
            cur.execute("""
                INSERT INTO part_compatibility (appliance_id, oem_part_id, aftermarket_part_id,
                    confidence_score, verification_status, source_type, source_excerpt)
                SELECT appliance_id, %s, %s, 0.60, 'AI_EXTRACTED', 'Scraped', %s
                FROM appliances WHERE model_number=%s
                ON CONFLICT (appliance_id, oem_part_id, aftermarket_part_id) DO NOTHING""",
                (o[0], apid, excerpt, model))
            added += cur.rowcount
    print(f"added {added}, skipped {skipped}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(*sys.argv[1:3])
