-- 006_stripe_orders: Stripe Price IDs, stock, and paid orders from Checkout.
-- Idempotent; safe to re-run. No data is dropped.
ALTER TABLE aftermarket_parts
    ADD COLUMN IF NOT EXISTS stripe_price_id TEXT,
    ADD COLUMN IF NOT EXISTS stock_qty INT NOT NULL DEFAULT 0 CHECK (stock_qty >= 0);

CREATE TABLE IF NOT EXISTS orders (
    order_id              SERIAL PRIMARY KEY,
    stripe_session_id     TEXT NOT NULL UNIQUE,
    stripe_payment_intent TEXT,
    sku                   TEXT NOT NULL,
    quantity              INT  NOT NULL DEFAULT 1 CHECK (quantity > 0),
    amount_total_cents    INT,
    currency              TEXT,
    customer_email        TEXT,
    status                TEXT NOT NULL DEFAULT 'paid'
        CHECK (status IN ('paid', 'fulfilled', 'refunded', 'cancelled')),
    created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orders_sku ON orders (sku);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders (created_at DESC);
