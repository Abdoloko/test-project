"""
validate.py -- Quick validation script. Run from inside smart_attendance_system/.
Tests: imports, DB init, admin seeding, password check, and business rules.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

errors = []

# ── 1. Core config imports ───────────────────────────────────────────────────
try:
    from config.settings  import DATABASE_PATH, SECRET_KEY
    from config.constants import STATUS_PRESENT, STATUS_LATE, STATUS_UNKNOWN
    print("  [OK] config modules imported")
except Exception as e:
    errors.append(f"config import: {e}")

# ── 2. Database modules ──────────────────────────────────────────────────────
try:
    from database.db_init import init_db, get_connection
    from database.queries import (
        add_student, get_all_students, mark_attendance,
        get_today_stats, get_attendance,
        already_marked_today, get_user_by_username,
    )
    print("  [OK] database modules imported")
except Exception as e:
    errors.append(f"database import: {e}")

# ── 3. Attendance logic imports ──────────────────────────────────────────────
try:
    from attendance.rules    import determine_status, verify_identity, should_mark_attendance
    from attendance.exporter import export_to_excel
    print("  [OK] attendance modules imported")
except Exception as e:
    errors.append(f"attendance import: {e}")

# ── 4. App utilities ─────────────────────────────────────────────────────────
try:
    from app.utils import hash_password, check_password, paginate
    print("  [OK] app.utils imported")
except Exception as e:
    errors.append(f"app.utils import: {e}")

# ── 5. Initialize database ───────────────────────────────────────────────────
try:
    init_db()
    print("  [OK] Database initialized at:", DATABASE_PATH)
except Exception as e:
    errors.append(f"db init: {e}")

# ── 6. Verify admin user was seeded ─────────────────────────────────────────
try:
    user = get_user_by_username("admin")
    assert user is not None, "Admin user not found in DB"
    print("  [OK] Admin user seeded:", user["username"])
except Exception as e:
    errors.append(f"admin seed: {e}")

# ── 7. Password verification ─────────────────────────────────────────────────
try:
    ok = check_password("admin123", user["password_hash"])
    assert ok, "Password check failed -- bcrypt mismatch"
    print("  [OK] bcrypt password check passed")
except Exception as e:
    errors.append(f"password check: {e}")

# ── 8. Business rules ────────────────────────────────────────────────────────
try:
    from datetime import datetime
    s_present = determine_status(datetime(2025, 1, 1, 8, 30))
    assert s_present == "Present", f"Expected Present, got {s_present}"

    s_late = determine_status(datetime(2025, 1, 1, 9, 15))
    assert s_late == "Late", f"Expected Late, got {s_late}"

    ok_match, _ = verify_identity("Ahmed", "Ahmed")
    assert ok_match, "Identity match failed for same name"

    fail_match, reason = verify_identity("Ahmed", "Sara")
    assert not fail_match, "Identity should fail for different names"

    print("  [OK] Business rules work correctly")
except Exception as e:
    errors.append(f"rules: {e}")

# ── 9. Paginator ─────────────────────────────────────────────────────────────
try:
    result = paginate(list(range(50)), page=2, per_page=10)
    assert result["items"] == list(range(10, 20))
    assert result["pages"] == 5
    print("  [OK] Paginator works correctly")
except Exception as e:
    errors.append(f"paginator: {e}")

# ── Summary ──────────────────────────────────────────────────────────────────
print()
if errors:
    print("  FAILED -- issues found:")
    for err in errors:
        print("    [x]", err)
    sys.exit(1)
else:
    print("  [PASS] All checks passed -- system is ready to run!")
    print()
    print("  Next steps:")
    print("    1. python scripts/seed_demo.py      <- add demo data")
    print("    2. python run.py --no-camera        <- start the web dashboard")
    print("    3. Open http://localhost:5000/login")
    print("    4. Login with: admin / admin123")

