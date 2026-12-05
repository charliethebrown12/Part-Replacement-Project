"""Record paid Stripe Checkout sessions and decrement stock.

Run separately from Streamlit (Streamlit Cloud cannot receive webhooks reliably):

    export DATABASE_URL=...
    export STRIPE_SECRET_KEY=sk_test_...
    export STRIPE_WEBHOOK_SECRET=whsec_...
    python3 scripts/stripe_webhook.py

Local test with Stripe CLI:
    stripe listen --forward-to localhost:4242/webhook
"""
from __future__ import annotations

import os
import sys
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer

import psycopg2
import stripe

PORT = int(os.getenv("STRIPE_WEBHOOK_PORT", "4242"))


def _db():
    url = os.environ["DATABASE_URL"]
    return psycopg2.connect(url)


def record_paid_session(session: dict) -> None:
    sku = (session.get("metadata") or {}).get("sku") or session.get("client_reference_id")
    if not sku:
        raise ValueError("Checkout session has no sku metadata.")
    quantity = int((session.get("metadata") or {}).get("quantity") or 1)
    session_id = session["id"]
    with closing(_db()) as conn, conn.cursor() as cur:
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
        if cur.rowcount == 1:
            cur.execute(
                "UPDATE aftermarket_parts SET stock_qty = GREATEST(stock_qty - %s, 0) "
                "WHERE sku = %s",
                (quantity, sku),
            )
        conn.commit()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path.rstrip("/") != "/webhook":
            self.send_response(404)
            self.end_headers()
            return
        payload = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        sig = self.headers.get("Stripe-Signature", "")
        secret = os.environ["STRIPE_WEBHOOK_SECRET"]
        try:
            event = stripe.Webhook.construct_event(payload, sig, secret)
        except Exception as exc:
            print("Webhook verify failed:", exc, file=sys.stderr)
            self.send_response(400)
            self.end_headers()
            return
        if event["type"] == "checkout.session.completed":
            session = event["data"]["object"]
            if session.get("payment_status") == "paid" or session.get("status") == "complete":
                try:
                    record_paid_session(session)
                    print("Recorded order for", session.get("id"), session.get("metadata"))
                except Exception as exc:
                    print("Order record failed:", exc, file=sys.stderr)
                    self.send_response(500)
                    self.end_headers()
                    return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, fmt, *args):
        print(args[0] if args else fmt)


def main() -> None:
    for key in ("DATABASE_URL", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
        if not os.getenv(key):
            sys.exit(f"Set {key} in the environment.")
    stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
    print(f"Listening on http://127.0.0.1:{PORT}/webhook")
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
