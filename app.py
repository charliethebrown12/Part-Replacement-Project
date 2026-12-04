"""AppliancePartMatch web app.   Run:  streamlit run app.py

Pages
  Find a part   - customer search by model or OEM part number (logged)
  Review queue - admin only: verify or reject AI-extracted fitment rows
  Pilot metrics - search volume, no-match demand, review backlog

Set ADMIN_PASSWORD in the environment to enable the review queue.
Run on localhost only until real authentication is added.
"""
import os

import pandas as pd
import streamlit as st

import core

st.set_page_config(page_title="AppliancePartMatch", page_icon=None, layout="wide")

st.sidebar.title("AppliancePartMatch")
PAGES = ["Find a part", "Review queue", "Pilot metrics"]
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
def render_review_queue():
    st.header("Fitment review queue")
    admin_pw = os.getenv("ADMIN_PASSWORD") or st.secrets.get("ADMIN_PASSWORD")
    if not admin_pw:
        st.error("Set the ADMIN_PASSWORD environment variable to use this page.")
        return
    if not st.session_state.get("is_admin"):
        with st.form("login"):
            pw = st.text_input("Admin password", type="password")
            submitted = st.form_submit_button("Log in")
        if submitted:
            if pw == admin_pw:
                st.session_state["is_admin"] = True
                st.rerun()
            else:
                st.error("Wrong password.")
        return

    rows = core.pending_rows()
    st.write(f"{len(rows)} AI-extracted row(s) waiting. Verify only after checking the source yourself "
             "(e.g. physical fit on a real appliance or the official service manual).")
    if not rows:
        st.success("Queue is empty.")
        return
    for r in rows:
        with st.container(border=True):
            st.write(f"**{r['model_number']}** -> OEM **{r['oem_part']}** -> our SKU **{r['sku']}**")
            st.caption(f"Confidence {r['confidence_score']} | Source: {r['source_type']}")
            st.text(r["source_excerpt"] or "(no excerpt)")
            cid = r["compatibility_id"]
            url = st.text_input("Source URL (https://, the page you checked)", key=f"url{cid}")
            checked = st.date_input("Date you checked it", key=f"date{cid}", value=None)
            st.caption("The source must be an https:// link. Use a Samsung-controlled page "
                       "(samsung.com, samsungparts.com), or a link to a measurement sheet or photo of a real part.")
            c1, c2, _ = st.columns([1, 1, 4])
            if c1.button("Verify", key=f"v{cid}"):
                try:
                    core.set_status(cid, "HUMAN_VERIFIED", source_url=url, date_checked=checked)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
            if c2.button("Reject", key=f"r{cid}"):
                core.set_status(cid, "REJECTED")
                st.rerun()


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
else:
    render_metrics()
