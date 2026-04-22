"""
settings.py -- Central configuration file for Smart Attendance System
All paths, thresholds, and system settings are defined here.
"""

import os

# ─── Base Directories ───────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ─── Database ───────────────────────────────────────────────────────────────
DATABASE_PATH = os.path.join(BASE_DIR, "database", "db.sqlite3")

# ─── Data Paths ─────────────────────────────────────────────────────────────
STUDENTS_DIR       = os.path.join(BASE_DIR, "data", "students")
EXPORTS_DIR        = os.path.join(BASE_DIR, "data", "exports")
LOGS_DIR           = os.path.join(BASE_DIR, "data", "logs")
SNAPSHOTS_DIR      = os.path.join(BASE_DIR, "data", "snapshots")  # bonus: attendance snapshots

# ─── AI Model Paths ─────────────────────────────────────────────────────────
YOLO_MODEL_PATH    = os.path.join(BASE_DIR, "ai", "yolo", "yolov8n.pt")
FACE_ENCODINGS_PATH = os.path.join(BASE_DIR, "ai", "face_recognition", "encodings.pkl")

# ─── Camera Settings ────────────────────────────────────────────────────────
CAMERA_ID          = 0        # Default webcam (0 = primary)
FRAME_WIDTH        = 640
FRAME_HEIGHT       = 480
SKIP_FRAMES        = 2        # Process every Nth frame for performance
MAX_CAMERAS        = 4        # Max supported cameras

# ─── AI / Detection Settings ────────────────────────────────────────────────
YOLO_CONFIDENCE    = 0.5      # Minimum confidence for YOLO person detection
FACE_TOLERANCE     = 0.55     # Lower = stricter face match (0.0–1.0)
QR_ENABLED         = True     # Enable QR code verification

# ─── Attendance Rules ────────────────────────────────────────────────────────
LATE_THRESHOLD_HOUR   = 9     # Hour (24h format) after which student is "Late"
LATE_THRESHOLD_MINUTE = 0     # Minute after which student is "Late"
ATTENDANCE_WINDOW_DAYS = 1    # Mark attendance only once per N days

# ─── Flask / Web ─────────────────────────────────────────────────────────────
SECRET_KEY         = "change_this_in_production_please"
DEBUG              = True
HOST               = "0.0.0.0"
PORT               = 5000

# ─── Admin credentials (hashed at runtime via bcrypt) ────────────────────────
ADMIN_USERNAME     = "admin"
ADMIN_PASSWORD_PLAIN = "admin123"   # Only used first time to seed the DB

# ─── Logging ─────────────────────────────────────────────────────────────────
LOG_FILE = os.path.join(LOGS_DIR, "system.log")
LOG_LEVEL = "INFO"

# ─── Ensure required directories exist ───────────────────────────────────────
for _dir in [EXPORTS_DIR, LOGS_DIR, SNAPSHOTS_DIR, STUDENTS_DIR]:
    os.makedirs(_dir, exist_ok=True)

