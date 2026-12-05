"""AppliancePartMatch web app.   Run:  streamlit run app.py

Pages
  Find a part   - customer search by model or OEM part number (logged)
  Review queue - reviewers only: verify or reject AI-extracted fitment rows
  Dimensions   - reviewers only: record measurements of Samsung parts and our knobs
  Pilot metrics - search volume, no-match demand, review backlog

Review queue: individual logins from [REVIEWERS] in secrets, or ADMIN_PASSWORD as a shared fallback.
Run on localhost only until real authentication is added.
"""
import os
from datetime import date

import pandas as pd
import streamlit as st

import auth
import core

st.set_page_config(page_title="AppliancePartMatch", page_icon=None, layout="wide")

st.sidebar.title("AppliancePartMatch")
PAGES = ["Find a part", "Review queue", "Dimensions", "Pilot metrics"]
page = st.sidebar.radio("Page", PAGES)


# ---------------------------------------------------------------- Find a part
def render_find_a_part():
    st.header("Find a replacement part")
    st.write("Enter your appliance model number (from the sticker) or an OEM part number.")

    with st.form("search"):
        q = st.text_input("Appliance model or OEM part number", placeholder="e.g. NX58J7750SS or DG64-00347A")
        submitted = st.form_submit_button("Search")

    if not submitted or not q.strip():
        return

    try:
        rows = core.search(q)
        core.log_search(q, len(rows))
    except Exception as exc:  # show a friendly message, keep details in the console
        st.error("The parts database is unavailable right now. Please try again later.")
        print("DB error:", exc)
        return

    if not rows:
        st.warning(
            f"No fitment data for **{core.normalize(q)}** yet. "
            "We log these requests to decide which models to add next.")
        return

    for r in rows:
        with st.container(border=True):
            left, right = st.columns([3, 1])
            with left:
                st.subheader(f"{r['sku']}: {r['title']}")
                verb = "Fits" if r["verification_status"] == "HUMAN_VERIFIED" else "Listed to fit"
                st.write(f"{verb} **{r['brand']} {r['model_number']}**. "
                         f"Replaces OEM part **{r['canonical_oem']}**"
                         + (f" (you searched {r['matched_oem']})" if r["matched_oem"] != r["canonical_oem"] else "")
                         + ".")
                st.caption(f"Material: {r['material']}  |  Evidence source: {r['source_type']}")
            with right:
                if r.get("availability") == "AVAILABLE" and r.get("price_usd") is not None:
                    st.metric("Price", f"${r['price_usd']:.2f}")
                else:
                    st.markdown("**Coming soon**")
                if r["verification_status"] == "HUMAN_VERIFIED":
                    st.success("VERIFIED FIT")
                else:
                    st.warning("UNVERIFIED: fit not yet confirmed by our team")
    st.info("Check your model number on the appliance sticker before buying any part. "
            "Unverified matches are based on public sources and are not guaranteed.")


# ---------------------------------------------------------------- Review queue
def _sign_in_form(admin_pw_fallback: str | None) -> None:
    """Individual logins from [REVIEWERS] in secrets; falls back to the shared ADMIN_PASSWORD."""
    reviewers = dict(st.secrets.get("REVIEWERS", {})) if "REVIEWERS" in st.secrets else {}
    with st.form("login"):
        if reviewers:
            name = st.text_input("Reviewer name")
        pw = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in")
    if not submitted:
        return
    if reviewers:
        ok = name.strip() in reviewers and auth.check_password(pw, reviewers[name.strip()])
        who = name.strip()
    else:
        ok = bool(admin_pw_fallback) and pw == admin_pw_fallback
        who = "shared-admin"
    if ok:
        st.session_state["reviewer"] = who
        st.rerun()
    st.error("Wrong name or password.")


def _require_reviewer() -> str | None:
    """Sign-in gate shared by the gated pages. Returns the signed-in reviewer's name, or None."""
    reviewers_configured = "REVIEWERS" in st.secrets
    admin_pw = os.getenv("ADMIN_PASSWORD") or st.secrets.get("ADMIN_PASSWORD")
    if not reviewers_configured and not admin_pw:
        st.error("Add a [REVIEWERS] table or ADMIN_PASSWORD to your secrets to use this page.")
        return None
    if not st.session_state.get("reviewer"):
        _sign_in_form(admin_pw)
        return None
    reviewer = st.session_state["reviewer"]
    top_l, top_r = st.columns([4, 1])
    top_l.caption(f"Signed in as **{reviewer}**")
    if top_r.button("Sign out", key="signout"):
        st.session_state.pop("reviewer", None)
        st.rerun()
    if reviewer == "shared-admin":
        st.warning("Shared password in use. Add [REVIEWERS] to secrets for individual logins.")
    return reviewer


def render_review_queue():
    st.header("Fitment review queue")
    reviewer = _require_reviewer()
    if not reviewer:
        return

    rows = core.pending_rows()
    st.write(f"{len(rows)} AI-extracted row(s) waiting. Verify only after checking the source yourself.")
    if not rows:
        st.success("Queue is empty.")
        return
    for r in rows:
        with st.container(border=True):
            st.write(f"**{r['model_number']}** -> OEM **{r['oem_part']}** -> our SKU **{r['sku']}**")
            st.caption(f"Confidence {r['confidence_score']} | Source: {r['source_type']}")
            st.text(r["source_excerpt"] or "(no excerpt)")
            cid = r["compatibility_id"]
            url = st.text_input("Source URL (https://, the page or sheet you checked)", key=f"url{cid}")
            checked = st.date_input("Date you checked it", key=f"date{cid}", value=None)
            physical = False
            if url.strip() and url.strip().lower().startswith("https://") and not auth.is_samsung_source(url):
                st.warning("This is not samsung.com or samsungparts.com. Use it only for a physical "
                           "measurement of a real part, and tick the box below.")
                physical = st.checkbox("This shows a physical measurement of a real part", key=f"phys{cid}")
            c1, c2, _ = st.columns([1, 1, 4])
            if c1.button("Verify", key=f"v{cid}"):
                try:
                    core.set_status(cid, "HUMAN_VERIFIED", reviewed_by=reviewer, source_url=url,
                                    date_checked=checked, physical_measurement=physical)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
            if c2.button("Reject", key=f"r{cid}"):
                core.set_status(cid, "REJECTED", reviewed_by=reviewer)
                st.rerun()


# ---------------------------------------------------------------- Dimensions
def _reviewer_db_error(exc: Exception) -> None:
    """Friendly message for everyone; signed-in reviewers also see the error type, with secrets removed."""
    import re
    st.error("The parts database is unavailable right now.")
    text = str(exc).splitlines()[0] if str(exc) else ""
    text = re.sub(r"postgres(ql)?://\S+", "<url>", text)
    text = re.sub(r'"[^"]*"', '"<redacted>"', text)
    text = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", "<ip>", text)
    st.caption(f"Details for reviewers: {type(exc).__name__}: {text[:240]}")
    print("DB error:", exc)


def render_dimensions():
    st.header("Dimensions")
    reviewer = _require_reviewer()
    if not reviewer:
        return
    st.write("Record each measurement as its own reading. Enter the same measurement two or three times "
             "and the page averages them. Measure the real Samsung part first, then our knob.")
    st.info("CAD design values are targets, not proof of fit. Only readings measured on a real part count "
            "toward the comparison table. SolidWorks .slddrw files are stored as evidence only — "
            "export a PNG of the drawing sheet if you want to see the dimensions on this page.")

    try:
        parts = core.dimension_parts()
    except Exception as exc:
        _reviewer_db_error(exc)
        return
    if not parts["OEM"] or not parts["AFTERMARKET"]:
        st.warning("No parts in the database yet.")
        return

    # Part pickers shared by upload + readings
    c1, c2 = st.columns(2)
    kind_label = c1.selectbox("Which part?", ["Samsung (OEM) part", "Our knob (APM SKU)"])
    kind = "OEM" if kind_label.startswith("Samsung") else "AFTERMARKET"
    part = c2.selectbox("Part", parts[kind], format_func=lambda x: x["label"], key=f"part_{kind}")

    # ---- drawings / PNG upload
    st.subheader("Drawing or PNG")
    st.caption("Preferred: File → Save As → PNG (or PDF) of the SolidWorks drawing sheet with dimensions. "
               "You can also upload the .slddrw / .sldprt file, but it will not preview here.")
    up = st.file_uploader(
        "Upload drawing",
        type=["png", "jpg", "jpeg", "webp", "pdf", "slddrw", "sldprt", "sldasm"],
        key=f"upload_{kind}_{part['id']}")
    up_notes = st.text_input("Notes for this file (optional)", key=f"upnotes_{kind}_{part['id']}")
    if st.button("Save upload", key=f"saveup_{kind}_{part['id']}"):
        if not up:
            st.error("Choose a file first.")
        else:
            try:
                did = core.add_drawing(
                    kind, part["id"], filename=up.name, data=up.getvalue(),
                    mime_type=up.type, uploaded_by=reviewer, notes=up_notes)
                st.success(f"Saved drawing #{did}: {up.name}")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except Exception as exc:
                _reviewer_db_error(exc)
                return

    try:
        drawings = core.list_drawings(kind, part["id"])
    except Exception as exc:
        _reviewer_db_error(exc)
        return

    selected_drawing_id = None
    if drawings:
        labels = {d["drawing_id"]: f"#{d['drawing_id']} {d['filename']} "
                                   f"({d['byte_size'] // 1024} KB, {d['uploaded_by']})"
                  for d in drawings}
        pick = st.selectbox("Use this drawing with new readings",
                            ["(none)"] + list(labels.values()), key=f"dpick_{kind}_{part['id']}")
        if pick != "(none)":
            selected_drawing_id = next(i for i, lab in labels.items() if lab == pick)
            blob = core.get_drawing(selected_drawing_id)
            if blob and blob["mime_type"].startswith("image/"):
                st.image(bytes(blob["file_bytes"]), caption=blob["filename"], use_container_width=True)
            elif blob:
                st.download_button(
                    f"Download {blob['filename']}",
                    data=bytes(blob["file_bytes"]),
                    file_name=blob["filename"],
                    mime=blob["mime_type"],
                    key=f"dldraw_{selected_drawing_id}")
                st.caption("This file type does not preview in the browser. Open it in SolidWorks or a PDF viewer.")
            if blob and blob["uploaded_by"] == reviewer:
                if st.button("Delete this drawing", key=f"deldraw_{selected_drawing_id}"):
                    core.delete_drawing(selected_drawing_id, deleted_by=reviewer)
                    st.rerun()
    else:
        st.caption("No drawings uploaded for this part yet.")

    # ---- add a reading
    st.subheader("Add a reading")
    measurement = st.selectbox("What did you measure?", list(core.MEASUREMENTS),
                               format_func=core.MEASUREMENTS.get)
    with st.form("add_dimension", clear_on_submit=True):
        v1, v2, v3 = st.columns([2, 1, 2])
        value = v1.number_input("Value", min_value=0.0, step=0.01, format="%.3f")
        unit = v2.selectbox("Unit", ["mm", "in"])
        basis = v3.selectbox("This is", list(core.BASES), format_func=core.BASES.get)
        d1, d2 = st.columns(2)
        measured_on = d1.date_input("Date measured", value=date.today())
        url = d2.text_input("Link to photo or sheet (optional, https://)")
        notes = st.text_area("Notes (tool used, which part of the shaft, anything odd)", height=70)
        if selected_drawing_id:
            st.caption(f"Will attach drawing #{selected_drawing_id} to this reading.")
        saved = st.form_submit_button("Save reading")
    if saved:
        try:
            mm = core.add_dimension(kind, part["id"], measurement, value, unit, basis,
                                    measured_by=reviewer, date_measured=measured_on,
                                    source_url=url, notes=notes, drawing_id=selected_drawing_id)
            st.success(f"Saved {mm:.3f} mm for {part['label']}.")
        except ValueError as exc:
            st.error(str(exc))

    # ---- compare OEM vs ours
    st.subheader("Compare the Samsung part with our knob")
    p1, p2 = st.columns(2)
    oem = p1.selectbox("Samsung (OEM) part", parts["OEM"], format_func=lambda x: x["label"], key="cmp_oem")
    ours = p2.selectbox("Our knob", parts["AFTERMARKET"], format_func=lambda x: x["label"], key="cmp_ours")
    oem_rows = core.list_dimensions("OEM", oem["id"])
    our_rows = core.list_dimensions("AFTERMARKET", ours["id"])
    table = core.compare_dimensions(oem_rows, our_rows)
    if table:
        st.dataframe(pd.DataFrame(table), hide_index=True)
        st.caption("Difference = our average minus the Samsung average. A gap of a few hundredths of a mm "
                   "may matter for a press fit; decide the tolerance with your machinist.")
    else:
        st.write("No readings yet for these two parts.")

    # ---- all readings
    st.subheader("All readings")
    for label, kind_key, part_row, rows in (
            (f"Samsung part {oem['label']}", "OEM", oem, oem_rows),
            (f"Our knob {ours['label']}", "AFTERMARKET", ours, our_rows)):
        st.markdown(f"**{label}**")
        if not rows:
            st.caption("No readings.")
            continue
        for r in rows:
            cols = st.columns([3, 1, 2, 2, 1])
            drawing_note = f"  \n_drawing: {r['drawing_filename']}_" if r.get("drawing_filename") else ""
            cols[0].write(f"{core.MEASUREMENTS[r['measurement']]}"
                          + (f"  \n_{r['notes']}_" if r["notes"] else "")
                          + drawing_note)
            cols[1].write(f"{float(r['value_mm']):.3f} mm")
            cols[2].write(core.BASES[r["basis"]].split(" (")[0])
            cols[3].write(f"{r['measured_by']}, {r['date_measured']}")
            with cols[4]:
                if r["source_url"]:
                    st.link_button("Link", r["source_url"])
                if r.get("drawing_id"):
                    blob = core.get_drawing(r["drawing_id"])
                    if blob:
                        st.download_button(
                            "Drawing", data=bytes(blob["file_bytes"]),
                            file_name=blob["filename"], mime=blob["mime_type"],
                            key=f"dldim_{r['dimension_id']}")
                if r["measured_by"] == reviewer and st.button("Delete", key=f"del{r['dimension_id']}"):
                    core.delete_dimension(r["dimension_id"], deleted_by=reviewer)
                    st.rerun()
        df = pd.DataFrame(rows).drop(columns=["dimension_id", "created_at"], errors="ignore")
        st.download_button(f"Download {part_row['label']} readings (CSV)", df.to_csv(index=False),
                           file_name=f"dimensions_{part_row['label']}.csv", mime="text/csv",
                           key=f"dl_{kind_key}")


# ---------------------------------------------------------------- Metrics
def render_metrics():
    st.header("Pilot metrics")
    try:
        m = core.metrics()
    except Exception as exc:
        st.error("The parts database is unavailable right now.")
        print("DB error:", exc)
        return

    total = m["total_searches"]
    hit_rate = (m["searches_with_match"] / total * 100) if total else 0.0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Searches", total)
    c2.metric("Searches with a match", f"{hit_rate:.0f}%")
    c3.metric("Verified fitment rows", m["verified_rows"])
    c4.metric("Rows awaiting review", m["pending_rows"])

    st.subheader("Most-searched models/parts with no match")
    st.caption("Each of these is a candidate to add to the database next.")
    if m["no_match_queries"]:
        st.dataframe(pd.DataFrame(m["no_match_queries"]), hide_index=True)
    else:
        st.write("No unmatched searches yet.")


if page == "Find a part":
    render_find_a_part()
elif page == "Review queue":
    render_review_queue()
elif page == "Dimensions":
    render_dimensions()
else:
    render_metrics()
