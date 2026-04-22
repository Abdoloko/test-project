"""
db_init.py -- Initialize SQLite database and create all required tables.
Run this once before starting the system.
"""

import sqlite3
import os
import sys
import bcrypt

# Allow imports from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import DATABASE_PATH, ADMIN_USERNAME, ADMIN_PASSWORD_PLAIN


def get_connection():
    """Return a SQLite connection with row_factory for dict-like access."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # better concurrency
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they don't exist and seed admin user."""
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    conn = get_connection()
    cur  = conn.cursor()

    # ── Table: students ──────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT    NOT NULL UNIQUE,
            face_encoding BLOB,           -- pickled numpy array
            qr_code       TEXT    UNIQUE, -- unique QR payload / student ID
            photo_path    TEXT,           -- path to reference photo
            department    TEXT,           -- e.g. GI, SMI, SMA
            class_level   TEXT,           -- e.g. GI1, GI2, SMI3
            year          INTEGER,        -- academic year e.g. 2026
            created_at    TEXT    DEFAULT (datetime('now'))
        )
    """)
    # Migrate older DBs that lack department columns
    student_cols = {r[1] for r in cur.execute("PRAGMA table_info(students)").fetchall()}
    for col, definition in [
        ("department",  "TEXT"),
        ("class_level", "TEXT"),
        ("year",        "INTEGER"),
    ]:
        if col not in student_cols:
            cur.execute(f"ALTER TABLE students ADD COLUMN {col} {definition}")
            print(f"[DB] Migrated: added column students.{col}")

    # ── Table: attendance ────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            name       TEXT    NOT NULL,
            date       TEXT    NOT NULL,   -- YYYY-MM-DD
            time       TEXT    NOT NULL,   -- HH:MM:SS
            status     TEXT    NOT NULL,   -- Present | Late | Unknown
            camera_id  INTEGER DEFAULT 0,
            snapshot   TEXT,               -- path to snapshot image (bonus)
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
    """)

    # ── Table: users (admin login) ───────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT    NOT NULL UNIQUE,
            password_hash TEXT    NOT NULL,
            role          TEXT    DEFAULT 'admin',
            created_at    TEXT    DEFAULT (datetime('now'))
        )
    """)
    # Migrate older DBs that lack 'role' column
    user_cols = {r[1] for r in cur.execute("PRAGMA table_info(users)").fetchall()}
    if "role" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'admin'")
        print("[DB] Migrated: added column users.role")

    # ── Table: unknown_persons ────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS unknown_persons (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            date        TEXT    NOT NULL,
            time        TEXT    NOT NULL,
            camera_id   INTEGER DEFAULT 0,
            snapshot    TEXT,
            confidence  REAL    DEFAULT 0.0,
            status      TEXT    DEFAULT 'new',      -- new | resolved | false_positive
            assigned_to TEXT                        -- student name if assigned
        )
    """)
    # Migrate older DBs that lack new columns
    existing_cols = {r[1] for r in cur.execute("PRAGMA table_info(unknown_persons)").fetchall()}
    for col, definition in [
        ("confidence",  "REAL    DEFAULT 0.0"),
        ("status",      "TEXT    DEFAULT 'new'"),
        ("assigned_to", "TEXT"),
    ]:
        if col not in existing_cols:
            cur.execute(f"ALTER TABLE unknown_persons ADD COLUMN {col} {definition}")
            print(f"[DB] Migrated: added column unknown_persons.{col}")

    # ── Table: settings (AI & system configuration) ──────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    # Seed default values (INSERT OR IGNORE so existing values are preserved)
    _defaults = [
        ("face_tier_known",     "0.82"),
        ("face_tier_uncertain", "0.60"),
        ("late_hour",           "9"),
        ("late_minute",         "0"),
    ]
    for _k, _v in _defaults:
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (_k, _v))

    conn.commit()

    # ── Seed admin user if not present ───────────────────────────────────────
    existing = cur.execute(
        "SELECT id FROM users WHERE username = ?", (ADMIN_USERNAME,)
    ).fetchone()

    if not existing:
        hashed = bcrypt.hashpw(
            ADMIN_PASSWORD_PLAIN.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")
        cur.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (ADMIN_USERNAME, hashed, "admin"),
        )
        conn.commit()
        print(f"[DB] Admin user '{ADMIN_USERNAME}' created.")

    # ── Seed a demo security user if not present ─────────────────────────────
    existing_sec = cur.execute(
        "SELECT id FROM users WHERE username = ?", ("security",)
    ).fetchone()

    if not existing_sec:
        hashed_sec = bcrypt.hashpw(
            "security".encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")
        cur.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            ("security", hashed_sec, "security"),
        )
        conn.commit()
        print("[DB] Demo security user 'security' created with password 'security'.")

    conn.close()
    print(f"[DB] Database initialized at: {DATABASE_PATH}")


if __name__ == "__main__":
    init_db()

