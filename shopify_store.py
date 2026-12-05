"""Shopify checkout hooks for the storefront.

Phase 1: open the product page / Buy Button URL stored in secrets.
No Shopify Admin API token is required for this path.

Secrets (Streamlit Cloud or .streamlit/secrets.toml):

    SHOPIFY_STORE_URL = "https://your-store.myshopify.com"

    [SHOPIFY_PRODUCTS]
    APM-SS-473A = "https://your-store.myshopify.com/products/stainless-steel-burner-knob"

Or a single beachhead URL:

    SHOPIFY_BUY_URL = "https://your-store.myshopify.com/products/..."
"""
from __future__ import annotations

import os


def _secrets_get(key: str, default=None):
    try:
        import streamlit as st
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.getenv(key, default)


def store_url() -> str | None:
    url = (_secrets_get("SHOPIFY_STORE_URL") or "").strip()
    return url or None


def buy_url_for_sku(sku: str) -> str | None:
    """Return the Shopify product/checkout URL for a SKU, or None if not configured."""
    if not sku:
        return None
    products = _secrets_get("SHOPIFY_PRODUCTS") or {}
    try:
        url = (products.get(sku) or "").strip()
    except AttributeError:
        url = ""
    if url:
        return url
    # Beachhead fallback used until a full product map exists
    fallback = (_secrets_get("SHOPIFY_BUY_URL") or "").strip()
    return fallback or None


def shopify_ready(sku: str) -> bool:
    return bool(buy_url_for_sku(sku))
