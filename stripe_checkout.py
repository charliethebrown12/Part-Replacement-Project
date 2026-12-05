"""Stripe Checkout (hosted) for AppliancePartMatch.

Secrets:
    STRIPE_SECRET_KEY = "sk_test_..."
    APP_BASE_URL or APP_URL = "https://your-app.streamlit.app"  # no trailing slash
    STRIPE_AUTOMATIC_TAX = "true"   # after Tax is enabled in the Stripe Dashboard
    STRIPE_WEBHOOK_SECRET = "whsec_..."   # scripts/stripe_webhook.py only
"""
from __future__ import annotations

import os


def _secret(key: str, default: str | None = None) -> str | None:
    try:
        import streamlit as st
        if key in st.secrets:
            val = st.secrets[key]
            if val is not None and str(val).strip():
                return str(val).strip()
    except Exception:
        pass
    env = os.getenv(key, default)
    return env.strip() if env else None


def configured() -> bool:
    return bool(_secret("STRIPE_SECRET_KEY"))


def app_base_url() -> str:
    return (_secret("APP_BASE_URL") or _secret("APP_URL") or "http://localhost:8501").rstrip("/")


def create_checkout_session(*, sku: str, stripe_price_id: str, quantity: int = 1,
                            customer_email: str | None = None) -> str:
    """Create a Stripe Checkout Session and return the hosted URL to redirect to."""
    import stripe

    secret = _secret("STRIPE_SECRET_KEY")
    if not secret:
        raise ValueError("Add STRIPE_SECRET_KEY to Streamlit secrets.")
    if not stripe_price_id:
        raise ValueError(f"No stripe_price_id for SKU {sku}.")
    if quantity < 1:
        raise ValueError("Quantity must be at least 1.")

    stripe.api_key = secret
    base = app_base_url()
    params = {
        "mode": "payment",
        "line_items": [{"price": stripe_price_id, "quantity": quantity}],
        "success_url": f"{base}/?checkout=success&session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{base}/?checkout=cancelled",
        "client_reference_id": sku,
        "metadata": {"sku": sku, "quantity": str(quantity)},
        "shipping_address_collection": {"allowed_countries": ["US", "CA"]},
    }
    if customer_email:
        params["customer_email"] = customer_email
    # Default on once Tax is activated; set STRIPE_AUTOMATIC_TAX=false to force off.
    # Falls back without tax if Stripe Tax still needs a head-office address.
    tax_flag = (_secret("STRIPE_AUTOMATIC_TAX") or "true").lower()
    want_tax = tax_flag in ("1", "true", "yes")
    if want_tax:
        params["automatic_tax"] = {"enabled": True}
    try:
        session = stripe.checkout.Session.create(**params)
    except stripe.error.InvalidRequestError as exc:
        msg = str(exc)
        if want_tax and ("automatic tax" in msg.lower() or "head office" in msg.lower()):
            params.pop("automatic_tax", None)
            session = stripe.checkout.Session.create(**params)
            print("Stripe Tax skipped (configure head office address):", msg)
        else:
            raise
    if not session.url:
        raise RuntimeError("Stripe did not return a checkout URL.")
    return session.url
