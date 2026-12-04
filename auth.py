"""Reviewer passwords and source checks. No Streamlit imports, so it can be tested on its own.

Reviewers are stored as PBKDF2-SHA256 hashes in Streamlit secrets:

    [REVIEWERS]
    charles = "pbkdf2_sha256$390000$<salt>$<hash>"

Create a hash with:  python3 scripts/make_reviewer_hash.py
"""
import hashlib
import hmac
import secrets
from urllib.parse import urlparse

ITERATIONS = 390_000
SAMSUNG_DOMAINS = ("samsung.com", "samsungparts.com")


def make_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, expected = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations))
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, AttributeError):
        return False


def is_samsung_source(url: str | None) -> bool:
    """True only for https links on samsung.com or samsungparts.com (including subdomains)."""
    if not url:
        return False
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and any(
        host == d or host.endswith("." + d) for d in SAMSUNG_DOMAINS)
