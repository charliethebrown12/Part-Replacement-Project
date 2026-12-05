# Deploying AppliancePartMatch (free tier)

`psycopg2-binary`, `streamlit`, and `pandas` are already in `requirements.txt`.

## 1. Postgres on Neon (done)
The Neon project `AppliancePartMatch` already exists. Its connection strings are in
`.env.local` and `.streamlit/secrets.toml` (both gitignored). Never commit or paste them.

## 2. Schema and seed data (done: do NOT re-run `schema.sql` on Neon)
The Neon database already has the tables and the DG64-00473A research seed.

- `schema.sql` DROPS and recreates every table. Use it only on a new or scratch database.
- To change the live database, add a numbered file in `migrations/` (idempotent, no drops)
  and run it with the unpooled connection string:
  ```bash
  set -a; . ./.env.local; set +a
  psql "$DATABASE_URL_UNPOOLED" -v ON_ERROR_STOP=1 -f migrations/001_availability.sql
  ```
- `seed_research.sql` only adds or updates rows, so it is safe to re-run.

## 3. Push to GitHub
The local repo already exists on `main`. Create an empty **private** GitHub repo, then:
```bash
git remote add origin https://github.com/YOU/AppliancePartMatch.git
git push -u origin main
```
Check `git status` first: `.streamlit/secrets.toml`, `.env.local` and `.neon` must not appear.
The commit author email is visible if the repo is ever public. `AppliancePartMatch.pptx`
is tracked and still shows the old sample price from the class demo.

## 4. Streamlit Community Cloud
1. https://share.streamlit.io -> New app -> select the repo, branch `main`, main file `app.py`.
2. Advanced settings -> Secrets, paste the contents of your local `.streamlit/secrets.toml`
   (it holds `DATABASE_URL`) and add a real admin password:
   ```toml
   DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"
   ADMIN_PASSWORD = "a-long-random-string"
   ```
3. Deploy. `core.py` reads `DATABASE_URL` from the env first, then Streamlit secrets.
   `app.py` reads `ADMIN_PASSWORD` the same way.

Before sharing the public URL: the review queue only has a shared-password login, and the
fitment rows are unverified research data. Keep the "UNVERIFIED" badges and do not claim fit.

## Local run
```bash
pip install -r requirements.txt
# Uses Neon via .streamlit/secrets.toml. For the local Postgres instead:
# export DATABASE_URL=postgresql://localhost/appliancepartmatch
ADMIN_PASSWORD='your-password' streamlit run app.py --server.address localhost
```

## 5. Customer vs staff UI
The live app has two sidebar areas:
- **Shop with us** — customer storefront (`Shop`, `Find a fit`)
- **Staff tools** — Review queue, Dimensions, Pilot metrics (login required)

## 6. Stripe Checkout
1. Create a Stripe account and switch to **Test mode**.
2. Create a Product + Price; copy the Price ID (`price_...`).
3. Add to Streamlit secrets:
   ```toml
   STRIPE_SECRET_KEY = "sk_test_..."
   APP_BASE_URL = "https://YOUR-APP.streamlit.app"
   ```
4. Link the SKU in Neon:
   ```sql
   UPDATE aftermarket_parts
   SET stripe_price_id = 'price_...', price_usd = 29.99,
       availability = 'AVAILABLE', stock_qty = 5
   WHERE sku = 'APM-SS-473A';
   ```
5. Run the webhook receiver (separate from Streamlit) so paid orders decrement stock:
   `python3 scripts/stripe_webhook.py` with `DATABASE_URL`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`.
