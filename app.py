"""AppliancePartMatch web app.   Run:  streamlit run app.py

Pages
  Find a part   - customer search by model or OEM part number (logged)
  Review queue - admin only: verify or reject AI-extracted fitment rows
  Pilot metrics - search volume, no-match demand, review backlog

Review queue: individual logins from [REVIEWERS] in secrets, or ADMIN_PASSWORD as a shared fallback.
Run on localhost only until real authentication is added.
"""
import os

import pandas as pd
import streamlit as st

import auth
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


def render_review_queue():
    st.header("Fitment review queue")
    reviewers_configured = "REVIEWERS" in st.secrets
    admin_pw = os.getenv("ADMIN_PASSWORD") or st.secrets.get("ADMIN_PASSWORD")
    if not reviewers_configured and not admin_pw:
        st.error("Add a [REVIEWERS] table or ADMIN_PASSWORD to your secrets to use this page.")
        return
    if not st.session_state.get("reviewer"):
        _sign_in_form(admin_pw)
        return

    reviewer = st.session_state["reviewer"]
    top_l, top_r = st.columns([4, 1])
    top_l.caption(f"Signed in as **{reviewer}**")
    if top_r.button("Sign out"):
        st.session_state.pop("reviewer", None)
        st.rerun()
    if reviewer == "shared-admin":
        st.warning("Shared password in use. Add [REVIEWERS] to secrets for individual logins.")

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
