"""
models.py -- Flask-Login UserMixin wrapper for the DB user record.
"""

from flask_login import UserMixin
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.queries import get_user_by_username
from app.extensions import login_manager


class User(UserMixin):
    """Lightweight user model backed by the SQLite users table."""

    def __init__(self, user_record: dict):
        self.id            = str(user_record["id"])
        self.username      = user_record["username"]
        self.password_hash = user_record["password_hash"]
        self.role          = user_record.get("role", "admin")

    @staticmethod
    def get_by_username(username: str) -> "User | None":
        record = get_user_by_username(username)
        return User(record) if record else None


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    """Flask-Login callback to reload user from session ID."""
    from database.db_init import get_connection
    conn = get_connection()
    row  = conn.execute("SELECT * FROM users WHERE id = ?", (int(user_id),)).fetchone()
    conn.close()
    return User(dict(row)) if row else None

