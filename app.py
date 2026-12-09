"""AppliancePartMatch web app.   Run:  streamlit run app.py

Customer pages
  Shop         - product storefront + Stripe Checkout when configured
  Find a fit   - search by model or OEM part number (logged)

Staff pages (after login)
  Review queue, Dimensions, Pilot metrics

Secrets: DATABASE_URL, [REVIEWERS] or ADMIN_PASSWORD, optional SHOPIFY_BUY_URL / [SHOPIFY_PRODUCTS].
"""
import os
from datetime import date

import pandas as pd
import streamlit as st

import auth
import core
import stripe_checkout
import theme

st.set_page_config(page_title="AppliancePartMatch", page_icon=None, layout="wide")
theme.apply()

CUSTOMER_PAGES = ["Shop", "Find a fit"]
STAFF_PAGES = ["Review queue", "Dimensions", "Pilot metrics"]

# Area: customer storefront vs staff tools (staff pages stay behind login)
if "nav_area" not in st.session_state:
    st.session_state["nav_area"] = "customer"

with st.sidebar:
    st.markdown('<p class="apm-brand">AppliancePartMatch</p>', unsafe_allow_html=True)
    st.markdown('<p class="apm-brand-sub">Metal replacement parts that fit</p>', unsafe_allow_html=True)
    area = st.radio(
        "Area",
        ["Shop with us", "Staff tools"],
        index=0 if st.session_state["nav_area"] == "customer" else 1,
        label_visibility="collapsed",
    )
    st.session_state["nav_area"] = "customer" if area.startswith("Shop") else "staff"
    st.divider()
    if st.session_state["nav_area"] == "customer":
        forced = st.session_state.pop("force_page", None)
        if forced in CUSTOMER_PAGES:
            st.session_state["cust_nav"] = forced
        page = st.radio("Page", CUSTOMER_PAGES, key="cust_nav", label_visibility="collapsed")
    else:
        if st.session_state.get("reviewer"):
            page = st.radio("Page", STAFF_PAGES, key="staff_nav", label_visibility="collapsed")
        else:
            page = "Staff login"
            st.caption("Sign in to open the review queue, dimensions, and metrics.")


def _buy_controls(sku: str, availability: str, price_usd, *,
                   stripe_price_id: str | None = None, stock_qty: int | None = None,
                   key_prefix: str = "buy") -> None:
    """Stripe Checkout when the part is for sale and a Price ID is configured."""
    ready = (
        availability == "AVAILABLE"
        and price_usd is not None
        and stripe_price_id
        and stripe_checkout.configured()
        and (stock_qty is None or int(stock_qty) > 0)
    )
    if availability == "AVAILABLE" and price_usd is not None:
        st.markdown(
            f'<span class="apm-badge buy">In stock · ${float(price_usd):.2f}</span>',
            unsafe_allow_html=True)
        if stock_qty is not None:
            st.caption(f"{int(stock_qty)} left")
        if ready:
            if st.button("Buy with Stripe", type="primary", key=f"{key_prefix}_{sku}"):
                try:
                    url = stripe_checkout.create_checkout_session(
                        sku=sku, stripe_price_id=stripe_price_id, quantity=1)
                    st.session_state[f"checkout_url_{sku}"] = url
                except Exception as exc:
                    st.error("Could not start checkout. Try again in a moment.")
                    print("Stripe error:", exc)
            url = st.session_state.get(f"checkout_url_{sku}")
            if url:
                st.link_button("Continue to secure checkout", url, type="primary")
                st.caption("You will pay on Stripe's hosted page. We never see your card number.")
        elif not stripe_checkout.configured():
            st.caption("Payments are not connected yet (missing STRIPE_SECRET_KEY).")
        elif not stripe_price_id:
            st.caption("This SKU has no stripe_price_id in the database yet.")
        elif stock_qty is not None and int(stock_qty) <= 0:
            st.warning("Sold out.")
        else:
            st.caption("Checkout is not ready for this part yet.")
    else:
        st.markdown('<span class="apm-badge soon">Coming soon</span>', unsafe_allow_html=True)
        st.caption("Checkout opens here once the part is priced and marked available.")


def render_shop():
    import stripe_orders
    qp = st.query_params
    status = qp.get("checkout") or qp.get("payment")
    if status == "success":
        sid = qp.get("session_id")
        if sid:
            try:
                result = stripe_orders.confirm_checkout_session(sid)
                if result["paid"]:
                    msg = "Payment confirmed"
                    if result.get("sku"):
                        msg += f" for **{result['sku']}**"
                    if result.get("amount_total") is not None:
                        msg += f" (${result['amount_total']/100:.2f})"
                    if result["recorded"]:
                        msg += ". Order logged and stock updated."
                    else:
                        msg += ". Order was already recorded."
                    st.success(msg)
                else:
                    st.warning("Stripe has not marked this session paid yet. Refresh in a moment.")
            except Exception as exc:
                st.error("Could not confirm payment with Stripe. Check the Payments page in your Stripe Dashboard.")
                print("Checkout confirm error:", exc)
        else:
            st.success("Returned from Stripe Checkout. If you paid, the order will appear in Stripe and our orders table.")
    elif status == "cancelled":
        st.info("Checkout cancelled. No charge was made.")
    st.markdown(
        '<div class="apm-hero"><h1>Solid metal knobs<br>for ranges that still run.</h1>'
        '<p class="lead">Check your model number, see whether our part is listed to fit, '
        "then buy through Stripe Checkout when we open sales.</p></div>",
        unsafe_allow_html=True,
    )
    try:
        catalog = core.shop_catalog()
    except Exception as exc:
        st.error("The parts catalog is unavailable right now. Please try again later.")
        print("DB error:", exc)
        return
    if not catalog:
        st.warning("No parts in the catalog yet.")
        return

    for product in catalog:
        # Use Streamlit's bordered container — raw HTML wrappers leave an empty white bar.
        with st.container(border=True):
            left, right = st.columns([3, 2])
            with left:
                st.caption(product["sku"])
                st.subheader(product["title"])
                st.write(f"Material: **{product['material']}**")
                st.caption("Replace the OEM plastic knob with a machined metal part. "
                           "Confirm fit with Find a fit before you buy.")
                if st.button("Check whether it fits my range", key=f"goto_fit_{product['sku']}"):
                    st.session_state["nav_area"] = "customer"
                    st.session_state["force_page"] = "Find a fit"
                    st.rerun()
            with right:
                _buy_controls(product["sku"], product["availability"], product.get("price_usd"),
                              stripe_price_id=product.get("stripe_price_id"),
                              stock_qty=product.get("stock_qty"), key_prefix="shop")

    st.markdown(
        '<div class="apm-foot">Fitment claims marked unverified are research leads, not guarantees. '
        "Check the model sticker on your appliance. Payments are processed by Stripe when checkout is enabled.</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------- Find a part
def render_find_a_part():
    st.markdown('<div class="apm-hero"><h1>Find a fit</h1>'
                '<p class="lead">Enter the model number from your appliance sticker, or an OEM part number.</p></div>',
                unsafe_allow_html=True)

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
                _buy_controls(r["sku"], r.get("availability") or "COMING_SOON", r.get("price_usd"), stripe_price_id=r.get("stripe_price_id"), stock_qty=r.get("stock_qty"), key_prefix=f"fit_{r['compatibility_id']}")
                if r["verification_status"] == "HUMAN_VERIFIED":
                    st.markdown('<span class="apm-badge ok">Verified fit</span>', unsafe_allow_html=True)
                else:
                    st.markdown('<span class="apm-badge warn">Unverified</span>', unsafe_allow_html=True)
                    st.caption("Listed from public sources; not yet confirmed by our team.")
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



def render_staff_login():
    st.header("Staff tools")
    st.write("Reviewers sign in here. Customers should use **Shop with us** in the sidebar.")
    if _require_reviewer():
        st.success("Signed in. Pick Review queue, Dimensions, or Pilot metrics in the sidebar.")
        st.session_state["nav_area"] = "staff"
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


if page == "Shop":
    render_shop()
elif page == "Find a fit":
    render_find_a_part()
elif page == "Staff login":
    render_staff_login()
elif page == "Review queue":
    render_review_queue()
elif page == "Dimensions":
    render_dimensions()
elif page == "Pilot metrics":
    render_metrics()
else:
    render_shop()
