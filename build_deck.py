#!/usr/bin/env python3
"""Builds AppliancePartMatch.pptx (5 slides + speaker notes). Run: python build_deck.py"""
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

NAVY = RGBColor(0x14, 0x2B, 0x4D)
ORANGE = RGBColor(0xE0, 0x6C, 0x1B)
LIGHT = RGBColor(0xF3, 0xF5, 0xF8)
GRAY = RGBColor(0x44, 0x4B, 0x57)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x1E, 0x7B, 0x4A)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def text(slide, x, y, w, h, lines, size=22, color=GRAY, bold=False, font="Calibri",
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for i, line in enumerate(lines if isinstance(lines, list) else [lines]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(8)
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, font
        r.font.color.rgb = color
    return tb


def title(slide, s):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(1.1))
    bar.fill.solid(); bar.fill.fore_color.rgb = NAVY; bar.line.fill.background()
    text(slide, 0.5, 0.15, 12.3, 0.8, s, size=34, color=WHITE, bold=True, anchor=MSO_ANCHOR.MIDDLE)


def box(slide, x, y, w, h, fill=LIGHT, line=NAVY):
    b = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    b.fill.solid(); b.fill.fore_color.rgb = fill
    b.line.color.rgb = line; b.line.width = Pt(2)
    return b


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


# ---------------------------------------------------------------- Slide 1
s = prs.slides.add_slide(BLANK)
bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
bg.fill.solid(); bg.fill.fore_color.rgb = NAVY; bg.line.fill.background()
text(s, 0.8, 0.9, 11.5, 1.2, "AppliancePartMatch AI", size=54, color=WHITE, bold=True)
text(s, 0.8, 2.0, 11.5, 0.8, "A relational compatibility engine for aftermarket metal appliance parts",
     size=26, color=ORANGE)
text(s, 0.8, 3.5, 11.8, 3.0, [
    "The product: solid-metal replacements for plastic appliance parts (first SKU: Samsung gas range knob DG64-00473A)",
    "The real bottleneck: fitment data. Part numbers get superseded, specs hide in PDFs, evidence lives in forum posts",
    "Wrong fitment = returns. The goal: turn messy evidence into constrained, queryable PostgreSQL data",
], size=24, color=WHITE)
text(s, 0.8, 6.7, 11, 0.5, "CS 452 Final Project   |   [Your Name]", size=18, color=RGBColor(0xBB, 0xC4, 0xD2))
notes(s, """(~1 min)
- I run a small business making CNC-machined metal replacements for appliance parts that are usually plastic and crack. Our first SKU is a stainless replacement for the Samsung DG64-00473A gas range knob.
- Making the metal part is the easy part. The hard part is knowing, with confidence, which appliance models it fits.
- OEMs supersede part numbers, retailers invent their own aliases, and the real fitment evidence is in manuals and repair forums.
- For this class I modeled that problem relationally and built an AI pipeline to feed it. Today is a work in progress: schema + one working end-to-end slice; final report is Dec 10.""")

# ---------------------------------------------------------------- Slide 2 (ER diagram)
s = prs.slides.add_slide(BLANK)
title(s, "Schema: 4 tables, one enriched junction table")


def table_box(x, y, w, name, cols, hl=False):
    h = 0.55 + 0.34 * len(cols)
    b = box(s, x, y, w, h, fill=RGBColor(0xFF, 0xF1, 0xE6) if hl else LIGHT,
            line=ORANGE if hl else NAVY)
    hd = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.5))
    hd.fill.solid(); hd.fill.fore_color.rgb = ORANGE if hl else NAVY; hd.line.fill.background()
    text(s, x, y, w, 0.5, name, size=18, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.1, y + 0.55, w - 0.2, h, cols, size=14, color=GRAY, font="Consolas")
    return (x, y, w, h)


def link(a, b, a_side, b_side, label=None, lx=0, ly=0):
    def pt(r, side):
        x, y, w, h = r
        return {"r": (x + w, y + h / 2), "l": (x, y + h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y + h)}[side]
    (x1, y1), (x2, y2) = pt(a, a_side), pt(b, b_side)
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = NAVY; c.line.width = Pt(2.5)
    if label:
        text(s, lx, ly, 1.2, 0.4, label, size=14, color=NAVY, bold=True)


app = table_box(0.5, 1.4, 3.4, "appliances",
                ["PK appliance_id", "brand", "model_number  UNIQUE", "appliance_type", "release_year"])
oem = table_box(0.5, 4.0, 3.9, "oem_parts",
                ["PK oem_part_id", "part_number  UNIQUE", "part_name", "FK superseded_by_id -> self"])
pc = table_box(5.2, 1.4, 4.2, "part_compatibility",
               ["PK compatibility_id", "FK appliance_id", "FK oem_part_id", "FK aftermarket_part_id",
                "confidence_score 0..1", "verification_status", "source_type", "source_excerpt"], hl=True)
am = table_box(10.2, 1.4, 2.7, "aftermarket_parts",
               ["PK part_id", "sku  UNIQUE", "title", "material", "shaft_diameter_mm", "price_usd", "in_stock"])
link(app, pc, "r", "l")
link(oem, pc, "r", "l")
link(pc, am, "r", "l")
text(s, 4.7, 5.0, 8.2, 2.4, [
    "Many-to-many: appliance x OEM part x our SKU",
    "Self-FK + recursive view: superseded and alias part numbers resolve to the current part",
    "Provenance on every fact: confidence, status (AI_EXTRACTED / HUMAN_VERIFIED / REJECTED), source excerpt",
], size=18, color=NAVY)
notes(s, """(~1.5 min)
- Four tables. appliances and oem_parts are the world as manufacturers define it; aftermarket_parts is our catalog.
- part_compatibility is the interesting one: a many-to-many junction between appliance, OEM part, and our SKU, with attributes of its own: confidence score, verification status, source type, and the source excerpt.
- oem_parts has a self-referencing foreign key, superseded_by_id. A recursive view (oem_canonical) follows the chain, so a customer who searches an old or alias part number lands on the current part. Depth-limited so bad data / cycles can't hang a query; a CHECK stops a part from superseding itself.
- Why relational: SKUs and fitment need referential integrity and deterministic joins. Once the text is normalized, I never want a fuzzy answer to 'does this fit my stove'.
- Constraints: UNIQUE on model/part number/SKU, CHECK on confidence and status values, FK cascades.""")

# ---------------------------------------------------------------- Slide 3 (AI pipeline)
s = prs.slides.add_slide(BLANK)
title(s, "AI pipeline: messy text -> validated rows")
box(s, 0.5, 1.5, 5.4, 2.9)
text(s, 0.65, 1.55, 5.1, 0.5, "Raw forum post", size=20, color=NAVY, bold=True)
text(s, 0.65, 2.1, 5.1, 2.3,
     '"Had the plastic DG64-00473A knob crack on my Samsung NX58H5650WS range... Measured the valve '
     'stem at 6mm D-shaft and a metal aftermarket replacement fit right on."', size=18, color=GRAY)
arrow = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(6.05), Inches(2.6), Inches(1.2), Inches(0.9))
arrow.fill.solid(); arrow.fill.fore_color.rgb = ORANGE; arrow.line.fill.background()
text(s, 5.95, 3.55, 1.4, 0.4, "LLM + schema", size=13, color=ORANGE, bold=True, align=PP_ALIGN.CENTER)
box(s, 7.4, 1.5, 5.4, 2.9, line=ORANGE)
text(s, 7.55, 1.55, 5.1, 0.5, "part_compatibility row", size=20, color=NAVY, bold=True)
text(s, 7.55, 2.1, 5.1, 2.3, [
    "model_number: NX58H5650WS", "oem_part: DG64-00473A", "sku: APM-SS-473A",
    "confidence: 0.90", "status: AI_EXTRACTED", "evidence: \"...replacement fit right on\""],
    size=16, font="Consolas")
text(s, 0.5, 4.6, 12.3, 0.5, "Guardrails: why the AI can't pollute the database", size=22, color=NAVY, bold=True)
text(s, 0.5, 5.15, 12.3, 2.2, [
    "1. Structured output: JSON must match a fixed schema",
    "2. Grounding check: model, part number and evidence quote must appear verbatim in the source text, or the row is rejected",
    "3. CHECK + FK constraints in PostgreSQL; AI rows are always AI_EXTRACTED, never HUMAN_VERIFIED",
], size=18)
notes(s, """(~1 min)
- AI in the product: ingest.py sends raw text to an LLM with a JSON schema, gets back rows, validates them, and inserts them into PostgreSQL.
- Biggest risk is hallucination. So the model must return an exact quote, and I check in code that the model number, part number, and quote really appear in the source text; otherwise the row is rejected. (I tested this: a made-up model number is rejected.)
- Everything lands as AI_EXTRACTED with a confidence score. Only a person can promote it to HUMAN_VERIFIED, and the lookup ranks verified rows first.
- AI in development: I used AI assistants to draft the schema and constraints, write the recursive view, generate edge-case test data, and write the ingestion script. I reviewed and tested each piece. [Adjust to what is true for you.]""")

# ---------------------------------------------------------------- Slide 4 (demo video)
s = prs.slides.add_slide(BLANK)
title(s, "Demo: the working app (recorded Dec 1)")
s.shapes.add_movie("demo_recording.mp4", Inches(0.5), Inches(1.4), Inches(8.2), Inches(4.61),
                   poster_frame_image="demo_poster.jpg", mime_type="video/mp4")
text(s, 9.0, 1.4, 3.9, 4.8, [
    "What you're seeing (~1.5 min):",
    "1. Customer search: an unsupported model (NX58) returns a clear 'no data' message, and the miss is logged.",
    "2. Exact model NX58H5600SS resolves to APM-SS-473A ($18.99).",
    "3. The badge says UNVERIFIED on purpose. Nobody has physically checked this fit yet.",
    "4. Fitment review queue: AI-extracted rows wait for a human.",
    "5. Pilot metrics: searches, match rate, review backlog, and the no-match list.",
], size=16, color=NAVY)
text(s, 0.5, 6.25, 12.3, 0.9, [
    "All fitment rows are sample data. Verified status comes only after a physical measurement.",
], size=16, color=ORANGE, bold=True)
notes(s, """(Play the recording; narrate over it. Timeline is approximate.)
- 0:00-0:08  Customer search page. "This is the customer lookup: type a model number from the appliance sticker."
- 0:08-0:24  Type NX58, a partial model. "A partial number isn't a match. We don't guess fits. The miss is logged so we know what to add next."
- 0:24-0:34  Type the full model NX58H5600SS. "This resolves to our stainless SKU, APM-SS-473A, at $18.99."
- 0:34       Point at the badge. "It says UNVERIFIED on purpose. The fit is based on sample evidence. Nobody has measured it yet. That is the correct state until someone checks a physical part."
- 0:40-0:56  Review queue. Log in. "Only a person can approve a row. The AI extraction waits here."
- 0:56-1:20  Three pending rows with their evidence excerpts. "Each row shows its source. Approving means someone checked the fit."
- 1:20-1:27  Pilot metrics. "The numbers I'm watching: how often searches match, how many rows are waiting for review, and the models people search for that we don't carry. The last one decides what we machine and verify next.""")

# ---------------------------------------------------------------- Slide 5 (next + questions)
s = prs.slides.add_slide(BLANK)
title(s, "Next (before Dec 10) + feedback")
text(s, 0.5, 1.4, 6.2, 0.5, "Remaining work", size=26, color=NAVY, bold=True)
text(s, 0.5, 2.0, 6.0, 5, [
    "- Done: lookup web app with UNVERIFIED / VERIFIED badges",
    "- Done: human review queue (verify / reject)",
    "- Done: search log and pilot metrics",
    "- Next: ingest more models/sources (Samsung, then LG ranges)",
    "- Next: physical verification of the first fitment rows",
    "- Next: index benchmarks (EXPLAIN ANALYZE), README, final report",
], size=22)
text(s, 6.9, 1.4, 6, 0.5, "Questions for you", size=26, color=ORANGE, bold=True)
text(s, 6.9, 2.0, 6.0, 5, [
    "1. How would you model physical tolerances (shaft diameter, depth, bezel clearance) so a part 'fits' only if all pass?",
    "2. What breaks with long or branching superseded chains (A -> B and A -> C)?",
    "3. Should confidence live on the junction row, or per source with many sources per row?",
], size=22)
notes(s, """(~45 sec)
- Between now and Dec 10: ingest more sources, add a verify/reject workflow, benchmark with indexes, add a simple UI, finish report.
- I'd like feedback on the three questions. Thank you!
(If a classmate asks about branching chains: today superseded_by_id allows only one successor per part; supporting splits would need a separate supersession table.)""")

prs.save("AppliancePartMatch.pptx")
print("saved AppliancePartMatch.pptx")
