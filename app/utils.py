"""
utils.py -- Shared helper utilities for the Flask application.
"""

import bcrypt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def hash_password(plain: str) -> str:
    """Return a bcrypt-hashed version of a plaintext password."""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def check_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def sanitize_string(value: str, max_len: int = 100) -> str:
    """Strip whitespace and truncate a string to max_len."""
    return (value or "").strip()[:max_len]


def paginate(items: list, page: int, per_page: int = 25) -> dict:
    """Simple in-memory pagination helper."""
    total   = len(items)
    start   = (page - 1) * per_page
    end     = start + per_page
    return {
        "items":      items[start:end],
        "total":      total,
        "page":       page,
        "per_page":   per_page,
        "pages":      max(1, (total + per_page - 1) // per_page),
    }

