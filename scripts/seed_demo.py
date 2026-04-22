"""
seed_demo.py -- Insert sample students and demo attendance records into the DB.
Useful for testing the dashboard without a real camera.

Usage:
    python scripts/seed_demo.py
"""

import sys
import os
import random
from datetime import date, timedelta, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db_init  import init_db, get_connection
from database.queries  import add_student


DEMO_STUDENTS = [
    {"name": "Ahmed Benali",  "qr_code": "STU001"},
    {"name": "Sara El Idrissi", "qr_code": "STU002"},
    {"name": "Youssef Amrani", "qr_code": "STU003"},
    {"name": "Fatima Zahra",  "qr_code": "STU004"},
    {"name": "Omar Tazi",     "qr_code": "STU005"},
    {"name": "Nadia Bensouda","qr_code": "STU006"},
]

STATUSES = ["Present", "Present", "Present", "Late", "Absent"]


def seed():
    init_db()
    conn = get_connection()
    cur  = conn.cursor()

    print("[Seed] Inserting demo students...")
    student_ids = {}
    for s in DEMO_STUDENTS:
        cur.execute(
            "INSERT OR IGNORE INTO students (name, qr_code) VALUES (?, ?)",
            (s["name"], s["qr_code"]),
        )
        cur.execute("SELECT id FROM students WHERE name = ?", (s["name"],))
        row = cur.fetchone()
        if row:
            student_ids[s["name"]] = row["id"]
        print(f"  [+] {s['name']}  (QR: {s['qr_code']})")

    conn.commit()

    print("\n[Seed] Generating demo attendance for the last 7 days...")
    today = date.today()
    count = 0
    for day_offset in range(7):
        day = today - timedelta(days=day_offset)
        day_str = day.isoformat()

        for name, sid in student_ids.items():
            # Skip weekends
            if day.weekday() >= 5:
                continue

            # Randomly decide if student attended
            status = random.choice(STATUSES)
            if status == "Absent":
                continue

            # Mark time: present ≈ 8:30–9:05, late ≈ 9:10–9:45
            if status == "Present":
                h, m = 8, random.randint(25, 59)
            else:
                h, m = 9, random.randint(5, 45)
            time_str = f"{h:02d}:{m:02d}:00"

            # Avoid duplicates
            exists = cur.execute(
                "SELECT id FROM attendance WHERE student_id=? AND date=?",
                (sid, day_str)
            ).fetchone()
            if exists:
                continue

            cur.execute(
                """INSERT INTO attendance (student_id, name, date, time, status, camera_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (sid, name, day_str, time_str, status, random.randint(0, 2)),
            )
            count += 1

    conn.commit()
    conn.close()

    print(f"[Seed] Done -- {len(DEMO_STUDENTS)} students, {count} attendance records inserted.")
    print("  Open http://localhost:5000/dashboard to see the data.")


if __name__ == "__main__":
    seed()

