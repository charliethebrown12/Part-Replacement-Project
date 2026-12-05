"""Persist paid Stripe Checkout sessions and adjust stock. Used by the app return
path (pilot) and by scripts/stripe_webhook.py (reliable production path).
"""
from __future__ import annotations

from contextlib import closing

import psycopg2

import core


def record_paid_session(session: dict) -> bool:
    """Insert an order and decrement stock once. Returns True if a new order row was written."""
    sku = (session.get("metadata") or {}).get("sku") or session.get("client_reference_id")
    if not sku:
        raise ValueError("Checkout session has no sku metadata.")
    quantity = int((session.get("metadata") or {}).get("quantity") or 1)
    session_id = session["id"]
    with closing(core.connect()) as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO orders (stripe_session_id, stripe_payment_intent, sku, quantity, "
            "amount_total_cents, currency, customer_email, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'paid') "
            "ON CONFLICT (stripe_session_id) DO NOTHING",
            (
                session_id,
                session.get("payment_intent"),
                sku,
                quantity,
                session.get("amount_total"),
                session.get("currency"),
                (session.get("customer_details") or {}).get("email"),
            ),
        )
        inserted = cur.rowcount == 1
        if inserted:
            cur.execute(
                "UPDATE aftermarket_parts SET stock_qty = GREATEST(stock_qty - %s, 0) "
                "WHERE sku = %s",
                (quantity, sku),
            )
        conn.commit()
    return inserted


def confirm_checkout_session(session_id: str) -> dict:
    """Retrieve a Checkout Session from Stripe and record it if paid. Returns a small status dict."""
    import stripe
    import stripe_checkout

    secret = stripe_checkout._secret("STRIPE_SECRET_KEY")
    if not secret:
        raise ValueError("STRIPE_SECRET_KEY missing.")
    stripe.api_key = secret
    session = stripe.checkout.Session.retrieve(session_id)
    data = session.to_dict() if hasattr(session, "to_dict") else dict(session)
    paid = data.get("payment_status") == "paid" or data.get("status") == "complete"
    recorded = False
    if paid:
        recorded = record_paid_session(data)
    return {
        "paid": paid,
        "recorded": recorded,
        "sku": (data.get("metadata") or {}).get("sku") or data.get("client_reference_id"),
        "email": (data.get("customer_details") or {}).get("email"),
        "amount_total": data.get("amount_total"),
        "currency": data.get("currency"),
    }
