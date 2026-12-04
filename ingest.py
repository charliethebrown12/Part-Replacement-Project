#!/usr/bin/env python3
"""
AI ingestion: messy repair-forum / manual text  ->  validated rows in PostgreSQL.

Usage:
    export DATABASE_URL=postgresql://localhost/appliancepartmatch
    export ANTHROPIC_API_KEY=...        # or OPENAI_API_KEY=...
    python ingest.py sample_forum_post.txt
    python ingest.py sample_forum_post.txt --offline   # no API call (backup for class)
    python ingest.py sample_forum_post.txt --dry-run   # show JSON, don't touch DB

Guardrails (the answer to "how do you stop hallucinations polluting the DB?"):
  1. LLM must return JSON matching a fixed schema.
  2. The model number, OEM part number and evidence quote must appear
     VERBATIM in the source text, otherwise the row is rejected.
  3. Confidence must be 0..1 (also enforced by a CHECK constraint).
  4. Rows are always inserted as AI_EXTRACTED, never HUMAN_VERIFIED.
  5. Target aftermarket SKU must already exist (FK).
"""
import argparse
import json
import os
import re
import sys

SOURCE_TYPE = "Repair Forum"

PROMPT = """You extract appliance part fitment data from messy text.
Return ONLY rows that are explicitly supported by the text. Do not guess.
For each (appliance model, OEM part number) pair that the text says a
replacement knob fits, return:
  brand, model_number, appliance_type, oem_part_number, fits (bool),
  confidence (0-1, how explicit the text is), evidence_quote (an exact,
  verbatim substring of the text supporting the row).

Text:
\"\"\"{text}\"\"\"
"""

ROW_SCHEMA = {
    "type": "object",
    "properties": {
        "brand": {"type": "string"},
        "model_number": {"type": "string"},
        "appliance_type": {"type": "string"},
        "oem_part_number": {"type": "string"},
        "fits": {"type": "boolean"},
        "confidence": {"type": "number"},
        "evidence_quote": {"type": "string"},
    },
    "required": ["brand", "model_number", "appliance_type", "oem_part_number",
                 "fits", "confidence", "evidence_quote"],
}
TOOL_SCHEMA = {
    "type": "object",
    "properties": {"rows": {"type": "array", "items": ROW_SCHEMA}},
    "required": ["rows"],
}


def extract_with_llm(text: str) -> list[dict]:
    prompt = PROMPT.format(text=text)
    if os.getenv("ANTHROPIC_API_KEY"):
        import anthropic  # pip install anthropic
        client = anthropic.Anthropic()
        resp = client.messages.create(
            model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
            max_tokens=1500,
            tools=[{"name": "record_fitment", "description": "Record extracted fitment rows",
                    "input_schema": TOOL_SCHEMA}],
            tool_choice={"type": "tool", "name": "record_fitment"},
            messages=[{"role": "user", "content": prompt}],
        )
        for block in resp.content:
            if block.type == "tool_use":
                return block.input["rows"]
        return []
    if os.getenv("OPENAI_API_KEY"):
        from openai import OpenAI  # pip install openai
        client = OpenAI()
        resp = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_schema", "json_schema": {
                "name": "fitment", "strict": True,
                "schema": {**TOOL_SCHEMA, "additionalProperties": False,
                           "properties": {"rows": {"type": "array", "items": {
                               **ROW_SCHEMA, "additionalProperties": False}}}}}},
        )
        return json.loads(resp.choices[0].message.content)["rows"]
    sys.exit("Set ANTHROPIC_API_KEY or OPENAI_API_KEY, or use --offline.")


def extract_offline(text: str) -> list[dict]:
    """Canned extraction for the sample post so the demo works with no network."""
    return [{
        "brand": "Samsung", "model_number": "NX58H5650WS", "appliance_type": "Gas Range",
        "oem_part_number": "DG64-00473A", "fits": True, "confidence": 0.90,
        "evidence_quote": "metal aftermarket replacement fit right on",
    }]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def validate(rows: list[dict], text: str) -> tuple[list[dict], list[str]]:
    good, rejected = [], []
    haystack = norm(text)
    for r in rows:
        why = None
        if not r.get("fits"):
            why = "text does not say it fits"
        elif not (0 <= float(r.get("confidence", -1)) <= 1):
            why = "confidence out of range"
        elif norm(r["model_number"]) not in haystack:
            why = f"model {r['model_number']} not found in source text"
        elif norm(r["oem_part_number"]) not in haystack:
            why = f"OEM part {r['oem_part_number']} not found in source text"
        elif norm(r["evidence_quote"]) not in haystack:
            why = "evidence quote is not verbatim from source text"
        (rejected if why else good).append(why or r)
    return good, rejected


def insert_rows(rows: list[dict], sku: str) -> int:
    import psycopg2  # pip install psycopg2-binary
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    n = 0
    with conn, conn.cursor() as cur:
        cur.execute("SELECT aftermarket_part_id FROM aftermarket_parts WHERE sku = %s", (sku,))
        found = cur.fetchone()
        if not found:
            sys.exit(f"Aftermarket SKU {sku} not in DB; run schema.sql first.")
        am_id = found[0]
        for r in rows:
            cur.execute(
                """INSERT INTO appliances (brand, model_number, appliance_type)
                   VALUES (%s, upper(%s), %s)
                   ON CONFLICT (model_number) DO UPDATE SET model_number = EXCLUDED.model_number
                   RETURNING appliance_id""",
                (r["brand"], r["model_number"], r["appliance_type"]))
            appliance_id = cur.fetchone()[0]
            cur.execute(
                """INSERT INTO oem_parts (part_number, part_name)
                   VALUES (upper(%s), 'Unknown (added by ingestion)')
                   ON CONFLICT (part_number) DO UPDATE SET part_number = EXCLUDED.part_number
                   RETURNING oem_part_id""",
                (r["oem_part_number"],))
            oem_id = cur.fetchone()[0]
            cur.execute(
                """INSERT INTO part_compatibility
                     (appliance_id, oem_part_id, aftermarket_part_id, confidence_score,
                      verification_status, source_type, source_excerpt)
                   VALUES (%s, %s, %s, %s, 'AI_EXTRACTED', %s, %s)
                   ON CONFLICT (appliance_id, oem_part_id, aftermarket_part_id) DO NOTHING""",
                (appliance_id, oem_id, am_id, r["confidence"], SOURCE_TYPE, r["evidence_quote"]))
            n += cur.rowcount
    conn.close()
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--sku", default="APM-SS-473A")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    text = open(args.file, encoding="utf-8").read()
    print("=== RAW TEXT ===\n" + text.strip() + "\n")
    rows = extract_offline(text) if args.offline else extract_with_llm(text)
    print("=== LLM JSON ===\n" + json.dumps(rows, indent=2) + "\n")
    good, rejected = validate(rows, text)
    for why in rejected:
        print(f"REJECTED: {why}")
    print(f"{len(good)} row(s) passed validation")
    if args.dry_run:
        return
    print(f"Inserted {insert_rows(good, args.sku)} new compatibility row(s) as AI_EXTRACTED")


if __name__ == "__main__":
    main()
