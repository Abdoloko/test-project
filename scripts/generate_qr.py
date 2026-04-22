"""
generate_qr.py -- Generate QR code images for all students in the database.

Each student gets a QR code image saved to:
    data/students/<name>/qr_<name>.png

The QR payload is the student's qr_code field (or their name if not set).

Usage:
    python scripts/generate_qr.py
    python scripts/generate_qr.py --name ahmed   (single student)

Requires:
    pip install qrcode[pil]
"""

import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import STUDENTS_DIR
from database.db_init import init_db
from database.queries import get_all_students, get_student_by_name
from database.db_init import get_connection

try:
    import qrcode
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False
    print("[QRGen] 'qrcode' not installed. Run: pip install qrcode[pil]")


def generate_qr_for_student(student: dict, output_dir: str = None) -> str | None:
    """
    Generate a QR code PNG for a single student dict.

    Returns:
        Path to the saved PNG, or None on failure.
    """
    if not QR_AVAILABLE:
        return None

    name     = student["name"]
    payload  = student.get("qr_code") or name   # fallback: use name as QR payload

    save_dir = output_dir or os.path.join(STUDENTS_DIR, name)
    os.makedirs(save_dir, exist_ok=True)

    filename = f"qr_{name.replace(' ', '_')}.png"
    filepath = os.path.join(save_dir, filename)

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    img.save(filepath)
    print(f"  [[+]] {name} -> {filepath}  (payload: '{payload}')")
    return filepath


def generate_all_qr_codes(name_filter: str = None) -> int:
    """Generate QR codes for all (or one) student(s). Returns count generated."""
    if not QR_AVAILABLE:
        return 0

    if name_filter:
        student = get_student_by_name(name_filter)
        if not student:
            print(f"[QRGen] Student '{name_filter}' not found in database.")
            return 0
        students = [student]
    else:
        students = get_all_students()

    if not students:
        print("[QRGen] No students found. Add students first via train_faces.py.")
        return 0

    count = 0
    for s in students:
        # Auto-assign qr_code value if missing
        if not s.get("qr_code"):
            _set_qr_code(s["id"], s["name"])
            s["qr_code"] = s["name"]

        result = generate_qr_for_student(s)
        if result:
            count += 1

    return count


def _set_qr_code(student_id: int, value: str):
    """Set qr_code field for a student who doesn't have one yet."""
    conn = get_connection()
    conn.execute(
        "UPDATE students SET qr_code = ? WHERE id = ? AND qr_code IS NULL",
        (value, student_id),
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate QR codes for students")
    parser.add_argument("--name", type=str, default=None,
                        help="Generate QR for a specific student only")
    args = parser.parse_args()

    print("=" * 55)
    print("  Smart Attendance -- QR Code Generator")
    print("=" * 55)

    init_db()
    n = generate_all_qr_codes(name_filter=args.name)

    print()
    if n:
        print(f"  [+]  {n} QR code(s) generated in data/students/<name>/")
        print("  Print and distribute to students for verification.")
    else:
        print("  [x]  No QR codes generated.")
    print("=" * 55)

