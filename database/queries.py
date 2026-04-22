"""
queries.py -- Centralized SQL query functions for Smart Attendance System.
All database interactions go through this module.
"""

import sqlite3
import pickle
import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database.db_init import get_connection


# ══════════════════════════════════════════════════════════════════════════════
# STUDENT QUERIES
# ══════════════════════════════════════════════════════════════════════════════

def add_student(name: str, qr_code: str = None, photo_path: str = None) -> int:
    """Insert a new student and return their ID (works even if already exists)."""
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        "INSERT OR IGNORE INTO students (name, qr_code, photo_path) VALUES (?, ?, ?)",
        (name, qr_code, photo_path),
    )
    conn.commit()
    student_id = cur.lastrowid
    # INSERT OR IGNORE returns lastrowid=0 when row already existed
    if not student_id:
        row = conn.execute("SELECT id FROM students WHERE name = ?", (name,)).fetchone()
        student_id = row["id"] if row else 0
    conn.close()
    return student_id


def update_face_encoding(student_id: int, encoding) -> None:
    """Serialize and store a face encoding for a student."""
    blob = pickle.dumps(encoding)
    conn = get_connection()
    conn.execute(
        "UPDATE students SET face_encoding = ? WHERE id = ?",
        (blob, student_id),
    )
    conn.commit()
    conn.close()


def get_all_students() -> list:
    """Return all students as a list of dicts."""
    conn = get_connection()
    rows = conn.execute("SELECT * FROM students").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_student_by_name(name: str) -> dict | None:
    conn = get_connection()
    row  = conn.execute(
        "SELECT * FROM students WHERE name = ?", (name,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_student_by_qr(qr_code: str) -> dict | None:
    conn = get_connection()
    row  = conn.execute(
        "SELECT * FROM students WHERE qr_code = ?", (qr_code,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_face_encodings() -> list[tuple]:
    """Return [(name, numpy_encoding), ...] for all students who have encodings."""
    conn  = get_connection()
    rows  = conn.execute(
        "SELECT name, face_encoding FROM students WHERE face_encoding IS NOT NULL"
    ).fetchall()
    conn.close()
    result = []
    for row in rows:
        enc = pickle.loads(row["face_encoding"])
        result.append((row["name"], enc))
    return result


# ══════════════════════════════════════════════════════════════════════════════
# ATTENDANCE QUERIES
# ══════════════════════════════════════════════════════════════════════════════

def already_marked_today(student_id: int) -> bool:
    """Return True if student already has an attendance record for today."""
    today = date.today().isoformat()
    conn  = get_connection()
    row   = conn.execute(
        "SELECT id FROM attendance WHERE student_id = ? AND date = ?",
        (student_id, today),
    ).fetchone()
    conn.close()
    return row is not None


def mark_attendance(student_id: int, name: str, status: str,
                    camera_id: int = 0, snapshot: str = None) -> int:
    """Insert an attendance record and return its ID."""
    now  = datetime.now()
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """INSERT INTO attendance
           (student_id, name, date, time, status, camera_id, snapshot)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (student_id, name, now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"),
         status, camera_id, snapshot),
    )
    conn.commit()
    record_id = cur.lastrowid
    conn.close()
    return record_id


def get_attendance(date_filter: str = None, name_filter: str = None) -> list:
    """Fetch attendance records, optionally filtered by date and/or name."""
    conn  = get_connection()
    query = "SELECT * FROM attendance WHERE 1=1"
    params = []
    if date_filter:
        query  += " AND date = ?"
        params.append(date_filter)
    if name_filter:
        query  += " AND name LIKE ?"
        params.append(f"%{name_filter}%")
    query += " ORDER BY date DESC, time DESC"
    rows   = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_today_stats() -> dict:
    """Return counts of Present, Late, and Unknown for today."""
    today = date.today().isoformat()
    conn  = get_connection()
    cur   = conn.cursor()

    present = cur.execute(
        "SELECT COUNT(*) FROM attendance WHERE date = ? AND status = 'Present'", (today,)
    ).fetchone()[0]
    late = cur.execute(
        "SELECT COUNT(*) FROM attendance WHERE date = ? AND status = 'Late'", (today,)
    ).fetchone()[0]
    unknown = cur.execute(
        "SELECT COUNT(*) FROM attendance WHERE date = ? AND status = 'Unknown'", (today,)
    ).fetchone()[0]
    total_students = cur.execute("SELECT COUNT(*) FROM students").fetchone()[0]

    conn.close()
    absent = max(0, total_students - present - late)
    return {
        "present": present,
        "late":    late,
        "unknown": unknown,
        "absent":  absent,
        "total":   total_students,
    }


def log_unknown(camera_id: int = 0, snapshot: str = None, confidence: float = 0.0) -> None:
    """Log an unknown person detection with confidence score."""
    now  = datetime.now()
    conn = get_connection()
    conn.execute(
        "INSERT INTO unknown_persons (date, time, camera_id, snapshot, confidence) VALUES (?, ?, ?, ?, ?)",
        (now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"), camera_id, snapshot, round(confidence, 3)),
    )
    conn.commit()
    conn.close()


def get_weekly_stats() -> dict:
    """Return attendance counts for last 7 days for the chart."""
    from datetime import timedelta
    conn   = get_connection()
    today  = date.today()
    labels, present_list, late_list, absent_list = [], [], [], []
    total_students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]

    for i in range(6, -1, -1):
        d     = (today - timedelta(days=i)).isoformat()
        short = (today - timedelta(days=i)).strftime("%a")  # Mon, Tue...
        labels.append(short)
        p = conn.execute("SELECT COUNT(*) FROM attendance WHERE date=? AND status='Present'", (d,)).fetchone()[0]
        l = conn.execute("SELECT COUNT(*) FROM attendance WHERE date=? AND status='Late'",    (d,)).fetchone()[0]
        present_list.append(p)
        late_list.append(l)
        absent_list.append(max(0, total_students - p - l))

    conn.close()
    return {"labels": labels, "present": present_list, "late": late_list, "absent": absent_list}


def get_alerts_history(limit: int = 50) -> list:
    """Return recent unknown person detections."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM unknown_persons ORDER BY date DESC, time DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ══════════════════════════════════════════════════════════════════════════════
# ALERT STATUS MANAGEMENT  (Point A)
# ══════════════════════════════════════════════════════════════════════════════

def update_alert_status(alert_id: int, status: str) -> bool:
    """Update the status of an unknown_persons alert (new | resolved | false_positive)."""
    if status not in {"new", "resolved", "false_positive"}:
        return False
    conn = get_connection()
    conn.execute(
        "UPDATE unknown_persons SET status = ? WHERE id = ?", (status, alert_id)
    )
    conn.commit()
    conn.close()
    return True


# ══════════════════════════════════════════════════════════════════════════════
# SETTINGS (AI thresholds, attendance rules)  (Point F)
# ══════════════════════════════════════════════════════════════════════════════

def get_setting(key: str, default: str = None) -> str | None:
    """Retrieve a setting value from the settings table."""
    conn = get_connection()
    row  = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    """Insert or update a setting value."""
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value)
    )
    conn.commit()
    conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# USER / AUTH QUERIES
# ══════════════════════════════════════════════════════════════════════════════

def get_user_by_username(username: str) -> dict | None:
    conn = get_connection()
    row  = conn.execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None

