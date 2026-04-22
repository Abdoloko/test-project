"""
constants.py -- System-wide constants for Smart Attendance System
"""

# ─── Attendance Status Values ─────────────────────────────────────────────
STATUS_PRESENT = "Present"
STATUS_LATE    = "Late"
STATUS_ABSENT  = "Absent"
STATUS_UNKNOWN = "Unknown"

# ─── YOLO Class Labels ────────────────────────────────────────────────────
YOLO_PERSON_CLASS = 0   # class index for "person" in COCO dataset

# ─── API Response Keys ────────────────────────────────────────────────────
API_SUCCESS = "success"
API_ERROR   = "error"
API_DATA    = "data"

# ─── Colors (for OpenCV drawing) ─────────────────────────────────────────
COLOR_GREEN  = (0, 255, 0)
COLOR_RED    = (0, 0, 255)
COLOR_YELLOW = (0, 255, 255)
COLOR_WHITE  = (255, 255, 255)
COLOR_BLUE   = (255, 128, 0)

# ─── Frame processing ─────────────────────────────────────────────────────
FONT_SCALE   = 0.7
FONT_THICKNESS = 2

