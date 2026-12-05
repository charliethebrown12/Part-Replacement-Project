"""Consumer-facing look for AppliancePartMatch. Injected once per session."""
import streamlit as st

_CSS = """
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,600;0,9..40,700;1,9..40,400&family=Instrument+Serif:ital@0;1&display=swap');

:root {
  --apm-ink: #1a1c1e;
  --apm-steel: #5c6570;
  --apm-mist: #eef1f4;
  --apm-paper: #f7f5f1;
  --apm-accent: #b33a2b;
  --apm-accent-dark: #8c2d21;
  --apm-ok: #2f6b4f;
  --apm-warn: #8a6a1f;
}

html, body, [class*="css"] {
  font-family: "DM Sans", system-ui, sans-serif;
  color: var(--apm-ink);
}

.stApp {
  background:
    radial-gradient(1200px 500px at 10% -10%, #ebe4d8 0%, transparent 55%),
    radial-gradient(900px 400px at 100% 0%, #d9e2ea 0%, transparent 50%),
    var(--apm-paper);
}

/* Hide default Streamlit chrome noise on the storefront */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; }

section[data-testid="stSidebar"] {
  background: #1a1c1e;
}
section[data-testid="stSidebar"] * {
  color: #e8eaed !important;
}
section[data-testid="stSidebar"] .stRadio label {
  font-size: 0.95rem;
}

.apm-brand {
  font-family: "Instrument Serif", Georgia, serif;
  font-size: 1.65rem;
  letter-spacing: 0.01em;
  color: #f3f0ea;
  margin: 0 0 0.15rem 0;
}
.apm-brand-sub {
  color: #9aa3ad !important;
  font-size: 0.8rem;
  margin-bottom: 1.25rem;
}

.apm-hero {
  padding: 1.5rem 0 0.5rem 0;
}
.apm-hero h1 {
  font-family: "Instrument Serif", Georgia, serif;
  font-weight: 400;
  font-size: clamp(2.2rem, 5vw, 3.4rem);
  line-height: 1.05;
  margin: 0 0 0.75rem 0;
  color: var(--apm-ink);
}
.apm-hero p.lead {
  font-size: 1.1rem;
  color: var(--apm-steel);
  max-width: 36rem;
  margin: 0 0 1.5rem 0;
}

.apm-product {
  background: #fff;
  border: 1px solid #ddd6cb;
  border-radius: 4px;
  padding: 1.5rem 1.75rem;
  box-shadow: 0 12px 40px rgba(26, 28, 30, 0.06);
}
.apm-product .sku {
  font-size: 0.75rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--apm-steel);
}
.apm-product h2 {
  font-family: "Instrument Serif", Georgia, serif;
  font-weight: 400;
  font-size: 1.85rem;
  margin: 0.35rem 0 0.75rem 0;
}
.apm-badge {
  display: inline-block;
  padding: 0.2rem 0.55rem;
  border-radius: 2px;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.apm-badge.soon {
  background: #efe6d4;
  color: #6b5420;
}
.apm-badge.buy {
  background: #dceee4;
  color: var(--apm-ok);
}
.apm-badge.warn {
  background: #f3e7c7;
  color: var(--apm-warn);
}
.apm-badge.ok {
  background: #dceee4;
  color: var(--apm-ok);
}

.apm-cta a, .apm-cta button {
  border-radius: 2px !important;
}

.apm-foot {
  margin-top: 2.5rem;
  padding-top: 1rem;
  border-top: 1px solid #ddd6cb;
  color: var(--apm-steel);
  font-size: 0.85rem;
}

div[data-testid="stVerticalBlockBorderWrapper"] {
  background: #fff;
  border-color: #ddd6cb !important;
}
"""


def apply() -> None:
    st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)
