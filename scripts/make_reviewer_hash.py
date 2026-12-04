"""Print a secrets.toml line for one reviewer. Passwords are typed in privately, never stored.

Usage:  python3 scripts/make_reviewer_hash.py
Paste the printed line under [REVIEWERS] in .streamlit/secrets.toml (locally) and in
Streamlit Community Cloud > App settings > Secrets.
"""
import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import auth  # noqa: E402


def main() -> None:
    name = input("Reviewer name (letters, digits, underscore): ").strip()
    if not name.replace("_", "").isalnum():
        sys.exit("Use only letters, digits, and underscores.")
    pw = getpass.getpass("Password (at least 12 characters): ")
    if len(pw) < 12:
        sys.exit("Password too short.")
    if pw != getpass.getpass("Type it again: "):
        sys.exit("Passwords did not match.")
    print(f'\n{name} = "{auth.make_hash(pw)}"')


if __name__ == "__main__":
    main()
