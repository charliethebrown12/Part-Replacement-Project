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
from http.server import BaseHTTPRequestHandler, HTTPServer

import stripe

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import stripe_orders  # noqa: E402

PORT = int(os.getenv("STRIPE_WEBHOOK_PORT", "4242"))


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
                    stripe_orders.record_paid_session(session)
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
