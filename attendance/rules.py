"""
rules.py -- Attendance business rules.
Determines the status (Present / Late) based on current time.
"""

from datetime import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import LATE_THRESHOLD_HOUR, LATE_THRESHOLD_MINUTE
from config.constants import STATUS_PRESENT, STATUS_LATE


def determine_status(dt: datetime = None) -> str:
    """
    Determine attendance status based on the given datetime.

    Args:
        dt: datetime to evaluate (defaults to now)

    Returns:
        STATUS_PRESENT or STATUS_LATE
    """
    if dt is None:
        dt = datetime.now()

    threshold_minutes = LATE_THRESHOLD_HOUR * 60 + LATE_THRESHOLD_MINUTE
    current_minutes   = dt.hour * 60 + dt.minute

    return STATUS_LATE if current_minutes > threshold_minutes else STATUS_PRESENT


def verify_identity(face_name: str, qr_student_name: str) -> tuple[bool, str]:
    """
    Cross-check face recognition result against QR code student name.

    Args:
        face_name:       Name returned by face recognizer
        qr_student_name: Name from QR code lookup (via student DB)

    Returns:
        (is_match, reason_message)
    """
    if not face_name or face_name == "Unknown":
        return False, "Face not recognized"
    if not qr_student_name:
        return False, "QR code not matched to any student"
    if face_name.lower().strip() != qr_student_name.lower().strip():
        return False, f"Identity mismatch: face='{face_name}', QR='{qr_student_name}'"
    return True, "Identity verified"


def should_mark_attendance(already_marked: bool) -> tuple[bool, str]:
    """
    Check whether attendance should be marked.

    Args:
        already_marked: Whether the student already has a record for today

    Returns:
        (should_mark, reason)
    """
    if already_marked:
        return False, "Attendance already marked for today"
    return True, "OK"

