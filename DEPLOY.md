# Deploying AppliancePartMatch (free tier)

`psycopg2-binary`, `streamlit`, and `pandas` are already in `requirements.txt`.

## 1. Free Postgres on Neon
1. Sign up at https://neon.tech, create a project.
2. Copy the connection string (it ends in `?sslmode=require`).

## 2. Load schema and seed data
```bash
export DATABASE_URL='postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require'
psql "$DATABASE_URL" -f schema.sql        # WARNING: drops and recreates tables
psql "$DATABASE_URL" -f seed_research.sql # research-backed DG64-00473A data
```
(No `psql`? Paste the files into Neon's SQL Editor.)

## 3. Push to GitHub
```bash
git init && git add . && git commit -m "AppliancePartMatch"
git remote add origin https://github.com/YOU/AppliancePartMatch.git
git push -u origin main
```
`.gitignore` excludes `.streamlit/secrets.toml` and `.env`. Check `git status` before pushing. If the repo is public, consider removing the large `.mp4`/`.pptx`.

## 4. Streamlit Community Cloud
1. https://share.streamlit.io -> New app -> select the repo, branch `main`, main file `app.py`.
2. Advanced settings -> Secrets, paste:
   ```toml
   DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"
   ADMIN_PASSWORD = "a-long-random-string"
   ```
3. Deploy. `core.py` reads `DATABASE_URL` from the env first, then Streamlit secrets. Top-level secrets are also exposed as env vars, which is how `app.py` sees `ADMIN_PASSWORD`.

## Local run
```bash
pip install -r requirements.txt
export DATABASE_URL=postgresql://localhost/appliancepartmatch
streamlit run app.py
```
