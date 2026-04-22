"""
routes.py -- All Flask routes: login, dashboard, attendance table, export, and REST API.
"""

import os
import sys
import threading
from datetime import date
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, jsonify, send_file, session
)
from flask_login import login_user, logout_user, login_required, current_user

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.models  import User
from app.utils   import check_password, sanitize_string, paginate
from database.queries import (
    get_attendance, get_today_stats, get_all_students,
    add_student, mark_attendance, get_student_by_name,
    get_weekly_stats, get_alerts_history,
    update_alert_status, get_setting, set_setting
)
from attendance.exporter import export_to_excel
from attendance.rules    import determine_status
from functools           import wraps

main_bp = Blueprint("main", __name__)

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash("Administrator privileges required.", "danger")
            return redirect(url_for('main.dashboard'))
        return f(*args, **kwargs)
    return decorated_function



# ══════════════════════════════════════════════════════════════════════════════
# AUTH
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        username = sanitize_string(request.form.get("username", ""))
        password = request.form.get("password", "")

        user = User.get_by_username(username)
        if user and check_password(password, user.password_hash):
            login_user(user, remember=True)
            flash("Welcome back!", "success")
            return redirect(url_for("main.dashboard"))
        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@main_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.login"))


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/")
@main_bp.route("/dashboard")
@login_required
def dashboard():
    stats    = get_today_stats()
    today    = date.today().isoformat()
    recent   = get_attendance(date_filter=today)[:10]   # latest 10 for live feed
    return render_template("dashboard.html", stats=stats, recent=recent, today=today)


# ══════════════════════════════════════════════════════════════════════════════
# ATTENDANCE TABLE
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/attendance")
@login_required
def attendance():
    name_q   = sanitize_string(request.args.get("name", ""))
    date_q   = sanitize_string(request.args.get("date", ""))
    page     = max(1, int(request.args.get("page", 1)))

    records  = get_attendance(
        date_filter=date_q or None,
        name_filter=name_q or None,
    )
    paged    = paginate(records, page=page, per_page=25)
    return render_template("table.html", **paged,
                           name_q=name_q, date_q=date_q)


# ══════════════════════════════════════════════════════════════════════════════
# EXPORT
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/export")
@login_required
def export():
    name_q = sanitize_string(request.args.get("name", ""))
    date_q = sanitize_string(request.args.get("date", ""))

    path = export_to_excel(
        date_filter=date_q or None,
        name_filter=name_q or None,
    )
    if path and os.path.exists(path):
        return send_file(path, as_attachment=True,
                         download_name=os.path.basename(path))
    flash("No records found to export.", "warning")
    return redirect(url_for("main.attendance"))


# ══════════════════════════════════════════════════════════════════════════════
# REST API  --  used by camera nodes / AJAX
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/api/stats")
@login_required
def api_stats():
    """Return today's attendance stats as JSON."""
    return jsonify(get_today_stats())


@main_bp.route("/api/attendance")
@login_required
def api_attendance():
    """Return attendance records as JSON (with optional filters)."""
    name_q  = request.args.get("name", "")
    date_q  = request.args.get("date", date.today().isoformat())
    records = get_attendance(date_filter=date_q, name_filter=name_q)
    return jsonify(records)


@main_bp.route("/api/students")
@login_required
def api_students():
    """Return all students as JSON."""
    students = get_all_students()
    # Strip binary face_encoding from response
    for s in students:
        s.pop("face_encoding", None)
    return jsonify(students)


@main_bp.route("/api/mark", methods=["POST"])
@login_required
def api_mark():
    """
    Manually mark attendance via POST JSON.
    Expected body: { "name": "...", "camera_id": 0 }
    """
    data       = request.get_json(force=True) or {}
    name       = sanitize_string(data.get("name", ""))
    camera_id  = int(data.get("camera_id", 0))

    if not name:
        return jsonify({"error": "name is required"}), 400

    student = get_student_by_name(name)
    if not student:
        return jsonify({"error": f"Student '{name}' not found"}), 404

    from database.queries import already_marked_today
    if already_marked_today(student["id"]):
        return jsonify({"error": "Attendance already marked today"}), 409

    status = determine_status()
    rec_id = mark_attendance(student["id"], name, status, camera_id=camera_id)
    return jsonify({"success": True, "id": rec_id, "status": status}), 201


# ==============================================================================
# STUDENTS MANAGEMENT
# ==============================================================================

@main_bp.route("/students")
@login_required
def students():
    """Student roster page."""
    all_students = get_all_students()
    # Mask binary encoding field for template
    for s in all_students:
        s["face_encoding"] = bool(s.get("face_encoding"))
    return render_template("students.html", students=all_students)


@main_bp.route("/students/add", methods=["POST"])
@login_required
@admin_required
def add_student_form():
    """Handle the add-student form submission."""
    name        = sanitize_string(request.form.get("name", ""))
    qr_code     = sanitize_string(request.form.get("qr_code", ""))
    department  = sanitize_string(request.form.get("department", ""))
    class_level = sanitize_string(request.form.get("class_level", ""))
    year        = request.form.get("year", "")

    if not name:
        flash("Student name is required.", "danger")
        return redirect(url_for("main.students"))

    existing = get_student_by_name(name)
    if existing:
        flash(f"Student '{name}' already exists.", "warning")
        return redirect(url_for("main.students"))

    sid = add_student(name, qr_code=qr_code or None)

    # Save department / class / year
    if sid and (department or class_level or year):
        from database.db_init import get_connection
        conn = get_connection()
        conn.execute(
            "UPDATE students SET department=?, class_level=?, year=? WHERE id=?",
            (department or None, class_level or None, int(year) if year.isdigit() else None, sid)
        )
        conn.commit()
        conn.close()

    flash(f"✅ Student '{name}' added (ID: {sid}). AI model retraining started automatically!", "success")

    # ── Auto-trigger retraining in background ────────────────────────────────
    from ai.trainer import trigger_retrain_after_enroll
    trigger_retrain_after_enroll()

    return redirect(url_for("main.students"))


@main_bp.route("/students/delete/<int:student_id>", methods=["POST"])
@login_required
@admin_required
def delete_student(student_id):
    """Delete a student by ID."""
    from database.db_init import get_connection
    conn = get_connection()
    conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()
    flash("Student deleted.", "info")
    return redirect(url_for("main.students"))


# ==============================================================================
# LIVE CAMERA FEED
# ==============================================================================

# Global camera manager (shared across requests)
_camera_manager = None


def _get_camera_manager():
    """Lazy-initialize the multi-camera manager."""
    global _camera_manager
    if _camera_manager is None:
        from camera.multi_camera import MultiCameraManager
        _camera_manager = MultiCameraManager()
    return _camera_manager


@main_bp.route("/live")
@login_required
def live_feed_page():
    """Live camera feed HTML page."""
    try:
        mgr = _get_camera_manager()
        available_cameras = mgr.camera_ids()
    except Exception:
        available_cameras = []
        
    iot_url = get_setting("iot_camera_url", "").strip()
    if iot_url and 1 not in available_cameras:
        available_cameras.append(1)
        
    return render_template("live_feed.html", available_cameras=available_cameras)


@main_bp.route("/video_feed")
@login_required
def video_feed():
    """
    MJPEG video stream endpoint.
    Streams annotated frames from the camera as multipart JPEG.
    """
    import cv2
    from flask import Response
    from attendance.attendance_manager import AttendanceManager

    try:
        camera_id = int(request.args.get("camera_id", 0))
    except ValueError:
        camera_id = 0

    source = camera_id
    if camera_id == 1:
        iot_url = get_setting("iot_camera_url", "").strip()
        if iot_url:
            source = iot_url

    def generate_frames():
        try:
            from camera.camera_stream import CameraStream
            cam     = CameraStream(camera_id=source).start()
            manager = AttendanceManager(camera_id=camera_id)
            import time
            time.sleep(0.5)         # let camera warm up

            while True:
                frame = cam.read()
                if frame is None:
                    time.sleep(0.03)
                    continue

                result   = manager.process_frame(frame)
                annotated = result["annotated"]

                _, buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + buf.tobytes()
                    + b"\r\n"
                )
        except Exception as e:
            # Yield a minimal grey placeholder if camera fails
            import numpy as np
            placeholder = np.zeros((480, 640, 3), dtype="uint8")
            cv2.putText(placeholder, f"Camera {camera_id} unavailable", (60, 240),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (80, 80, 80), 2)
            _, buf = cv2.imencode(".jpg", placeholder)
            yield (
                b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
                + buf.tobytes()
                + b"\r\n"
            )

    try:
        return Response(
            generate_frames(),
            mimetype="multipart/x-mixed-replace; boundary=frame",
        )
    except ImportError:
        return jsonify({"error": "opencv-python not installed"}), 503


# ==============================================================================
# API: camera status
# ==============================================================================

@main_bp.route("/api/cameras")
@login_required
def api_cameras():
    """Return status of connected cameras."""
    try:
        mgr = _get_camera_manager()
        return jsonify(mgr.status())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ==============================================================================
# API: Alerts — unknown persons
# ==============================================================================

@main_bp.route("/api/alert")
@login_required
def api_alert():
    """Return recent unknown person detections."""
    return jsonify(get_alerts_history(20))


@main_bp.route("/api/weekly_stats")
@login_required
def api_weekly_stats():
    """Return last 7 days of attendance counts for the chart."""
    return jsonify(get_weekly_stats())


@main_bp.route("/alerts")
@login_required
def alerts_page():
    """Security alerts history page with filter support."""
    filter_status = request.args.get("filter", "all")
    all_alerts    = get_alerts_history(100)
    if filter_status != "all":
        all_alerts = [a for a in all_alerts if (a.get("status") or "new") == filter_status]
    # Inject student list for the "Assign" dropdown
    students = get_all_students()
    for s in students:
        s.pop("face_encoding", None)
    return render_template("alerts.html", alerts=all_alerts,
                           filter=filter_status, students=students)


# ── Alert action routes ────────────────────────────────────────────────────────

def _update_alert_status(alert_id: int, status: str):
    from database.db_init import get_connection
    conn = get_connection()
    conn.execute("UPDATE unknown_persons SET status=? WHERE id=?", (status, alert_id))
    conn.commit()
    conn.close()


@main_bp.route("/alerts/<int:alert_id>/resolve", methods=["POST"])
@login_required
def alert_resolve(alert_id):
    _update_alert_status(alert_id, "resolved")
    return jsonify({"ok": True})


@main_bp.route("/alerts/<int:alert_id>/false_positive", methods=["POST"])
@login_required
def alert_false_positive(alert_id):
    _update_alert_status(alert_id, "false_positive")
    return jsonify({"ok": True})


@main_bp.route("/alerts/<int:alert_id>/assign", methods=["POST"])
@login_required
@admin_required
def alert_assign(alert_id):
    """
    Self-learning: assign an unknown alert snapshot to a known student.
    Copies snapshot to student's training folder then triggers re-train.
    """
    import shutil
    from database.db_init import get_connection
    from config.settings import STUDENTS_DIR, SNAPSHOTS_DIR

    data         = request.get_json(force=True) or {}
    student_name = sanitize_string(data.get("student_name", ""))

    if not student_name:
        return jsonify({"error": "student_name required"}), 400

    student = get_student_by_name(student_name)
    if not student:
        return jsonify({"error": f"Student '{student_name}' not found"}), 404

    # Get snapshot path
    conn = get_connection()
    row  = conn.execute("SELECT snapshot FROM unknown_persons WHERE id=?", (alert_id,)).fetchone()
    conn.close()

    if row and row["snapshot"]:
        src_path  = row["snapshot"]
        safe_name = os.path.basename(src_path.replace("\\", "/"))
        full_src  = os.path.join(SNAPSHOTS_DIR, safe_name)

        if os.path.isfile(full_src):
            dst_dir = os.path.join(STUDENTS_DIR, student_name)
            os.makedirs(dst_dir, exist_ok=True)
            dst_path = os.path.join(dst_dir, f"assigned_{alert_id}_{safe_name}")
            shutil.copy2(full_src, dst_path)

    # Mark as resolved + assigned
    conn = get_connection()
    conn.execute("UPDATE unknown_persons SET status='resolved', assigned_to=? WHERE id=?",
                 (student_name, alert_id))
    conn.commit()
    conn.close()

    # Trigger async retrain via trainer module
    from ai.trainer import trigger_retrain_after_enroll
    trigger_retrain_after_enroll()

    return jsonify({"ok": True, "message": f"Assigned to {student_name}, retraining started"})


# ══════════════════════════════════════════════════════════════════════════════
# HELPER FUNCTIONS: settings DB + alert status
# ══════════════════════════════════════════════════════════════════════════════

def get_setting(key: str, default: str = "") -> str:
    """Read one setting from the DB settings table."""
    from database.db_init import get_connection
    try:
        conn = get_connection()
        row  = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        conn.close()
        return row["value"] if row else default
    except Exception:
        return default


def set_setting(key: str, value: str) -> None:
    """Write one setting to the DB settings table."""
    from database.db_init import get_connection
    conn = get_connection()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()


def update_alert_status(alert_id: int, status: str) -> bool:
    """Update alert status. Returns True if status is valid, False otherwise."""
    if status not in {"new", "resolved", "false_positive"}:
        return False
    from database.db_init import get_connection
    conn = get_connection()
    conn.execute("UPDATE unknown_persons SET status=? WHERE id=?", (status, alert_id))
    conn.commit()
    conn.close()
    return True


# ══════════════════════════════════════════════════════════════════════════════
# UNKNOWN PERSONS GALLERY API
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/api/unknown_gallery")
@login_required
def api_unknown_gallery():
    """Paginated unknown-person snapshots that exist on disk."""
    from config.settings import SNAPSHOTS_DIR
    from database.db_init import get_connection

    page     = max(1, int(request.args.get("page", 1)))
    per_page = 12
    status   = request.args.get("status", "")

    conn = get_connection()
    if status:
        rows = conn.execute(
            "SELECT * FROM unknown_persons WHERE snapshot IS NOT NULL AND status=? ORDER BY date DESC, time DESC",
            (status,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM unknown_persons WHERE snapshot IS NOT NULL ORDER BY date DESC, time DESC"
        ).fetchall()
    conn.close()

    valid = []
    for r in rows:
        d     = dict(r)
        fname = os.path.basename((d.get("snapshot") or "").replace("\\", "/"))
        if fname and os.path.isfile(os.path.join(SNAPSHOTS_DIR, fname)):
            d["filename"] = fname
            valid.append(d)

    total = len(valid)
    paged = valid[(page-1)*per_page : page*per_page]
    return jsonify({"total": total, "page": page, "per_page": per_page, "items": paged})


@main_bp.route("/snapshots/<path:filename>")
@login_required
def serve_snapshot(filename):
    """Serve a snapshot image.
    The DB may store a full Windows path — we always extract only the basename.
    """
    import os as _os
    from flask import send_from_directory, abort
    from config.settings import SNAPSHOTS_DIR

    # Normalize separators then take just the final filename
    safe_name = _os.path.basename(filename.replace("\\", "/"))
    if not safe_name:
        abort(404)

    full_path = _os.path.join(SNAPSHOTS_DIR, safe_name)
    if not _os.path.isfile(full_path):
        # Try looking for the file with common extensions
        abort(404)

    return send_from_directory(SNAPSHOTS_DIR, safe_name)


# ==============================================================================
# FACE ENROLLMENT  (Point B) -- Upload photos + one-click AI training
# ==============================================================================

# Module-level training state (shared across requests via threading.Lock)
_training_status: dict = {"running": False, "message": "Idle", "success": None, "count": 0}
_training_lock = threading.Lock()


@main_bp.route("/enroll")
@login_required
@admin_required
def enroll_page():
    """Face enrollment page — upload photos and train AI from the web UI."""
    students = get_all_students()
    for s in students:
        s["face_encoding"] = bool(s.get("face_encoding"))
    return render_template("enroll.html", students=students)


@main_bp.route("/enroll/upload", methods=["POST"])
@login_required
@admin_required
def enroll_upload():
    """Receive uploaded face photos and save them to data/students/<name>/."""
    from config.settings import STUDENTS_DIR
    name  = sanitize_string(request.form.get("name", ""))
    files = request.files.getlist("photos")

    if not name:
        return jsonify({"error": "Student name is required"}), 400
    if not files or all(f.filename == "" for f in files):
        return jsonify({"error": "No photos uploaded"}), 400

    ALLOWED      = {".jpg", ".jpeg", ".png", ".bmp"}
    student_dir  = os.path.join(STUDENTS_DIR, name)
    os.makedirs(student_dir, exist_ok=True)

    saved = []
    for f in files:
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in ALLOWED:
            continue
        existing = len([x for x in os.listdir(student_dir)
                        if os.path.splitext(x)[1].lower() in ALLOWED])
        fname = f"photo_{existing + 1:03d}{ext}"
        f.save(os.path.join(student_dir, fname))
        saved.append(fname)

    if not saved:
        return jsonify({"error": "No valid image files (allowed: jpg, png, bmp)"}), 400

    # Ensure student record exists in DB
    if not get_student_by_name(name):
        add_student(name, photo_path=student_dir)

    return jsonify({"success": True, "saved": saved, "count": len(saved)})


@main_bp.route("/enroll/train", methods=["POST"])
@login_required
@admin_required
def enroll_train():
    """Trigger face-encoding training via the centralized trainer."""
    from ai.trainer import start_training
    started = start_training()
    if started:
        return jsonify({"success": True, "message": "Training started"})
    return jsonify({"error": "Training already in progress"}), 409


@main_bp.route("/enroll/train/status")
@login_required
@admin_required
def enroll_train_status():
    """Poll endpoint — returns current training state as JSON."""
    return jsonify(_training_status)


# ==============================================================================
# ALERT STATUS MANAGEMENT  (Point A)
# ==============================================================================

@main_bp.route("/api/alert/<int:alert_id>/status", methods=["POST"])
@login_required
def api_alert_status(alert_id):
    """Update a security alert's status: new | resolved | false_positive."""
    data   = request.get_json(force=True) or {}
    status = data.get("status", "")
    if update_alert_status(alert_id, status):
        return jsonify({"success": True, "id": alert_id, "status": status})
    return jsonify({"error": "Invalid status value"}), 400


# ==============================================================================
# AI + SYSTEM SETTINGS  (Point F)
# ==============================================================================

@main_bp.route("/settings", methods=["GET", "POST"])
@login_required
@admin_required
def settings_page():
    """Admin settings — AI tolerance slider + attendance time rules."""
    if request.method == "POST":
        raw_known     = float(request.form.get("face_tier_known",     0.82))
        late_hour     = int(request.form.get("late_hour",   9))
        late_minute   = int(request.form.get("late_minute", 0))

        # Compute uncertain tier automatically (20 pts below known, min 0.35)
        raw_uncertain = max(0.35, round(raw_known - 0.20, 2))

        # Clamp to sane ranges
        tier_known     = max(0.55, min(0.98, round(raw_known,     2)))
        tier_uncertain = max(0.35, min(tier_known - 0.05, raw_uncertain))
        late_hour      = max(6,  min(23, late_hour))
        late_minute    = max(0,  min(59, late_minute))

        set_setting("face_tier_known",     str(tier_known))
        set_setting("face_tier_uncertain", str(tier_uncertain))
        set_setting("late_hour",           str(late_hour))
        set_setting("late_minute",         str(late_minute))
        
        # Save Telegram settings
        set_setting("telegram_token", request.form.get("telegram_token", "").strip())
        set_setting("telegram_chat", request.form.get("telegram_chat", "").strip())
        
        # Save IoT camera URL
        set_setting("iot_camera_url", request.form.get("iot_camera_url", "").strip())

        # Apply attendance rules to running process immediately
        import attendance.rules as _rules
        _rules.LATE_THRESHOLD_HOUR   = late_hour
        _rules.LATE_THRESHOLD_MINUTE = late_minute

        flash("Settings saved successfully!", "success")
        return redirect(url_for("main.settings_page"))

    cfg = {
        "face_tier_known":     float(get_setting("face_tier_known",     "0.82")),
        "face_tier_uncertain": float(get_setting("face_tier_uncertain", "0.60")),
        "late_hour":           int(get_setting("late_hour",   "9")),
        "late_minute":         int(get_setting("late_minute", "0")),
        "telegram_token":      get_setting("telegram_token", ""),
        "telegram_chat":       get_setting("telegram_chat", ""),
        "iot_camera_url":      get_setting("iot_camera_url", ""),
    }
    return render_template("settings.html", cfg=cfg)


# ══════════════════════════════════════════════════════════════════════════════
# PHASE 2 — AI MODEL TRAINING ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/api/train", methods=["POST"])
@login_required
@admin_required
def api_train():
    """Trigger background model retraining."""
    from ai.trainer import start_training
    started = start_training()
    if started:
        return jsonify({"status": "started", "message": "Training launched in background."})
    return jsonify({"status": "busy", "message": "Training already in progress."}), 409


@main_bp.route("/api/train/status")
@login_required
def api_train_status():
    """Return current training status."""
    from ai.trainer import get_status
    return jsonify(get_status())


# ══════════════════════════════════════════════════════════════════════════════
# PHASE 3 — ATTENDANCE EXPORT (PDF / Excel / CSV)
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/attendance/export")
@login_required
def attendance_export():
    """Export attendance records in PDF, Excel or CSV format."""
    import io, csv
    from datetime import datetime as dt

    fmt      = request.args.get("format", "csv")
    date_q   = request.args.get("date", date.today().isoformat())
    records  = get_attendance(date_filter=date_q)
    filename = f"attendance_{date_q}"

    # ── CSV ──────────────────────────────────────────────────────────────────
    if fmt == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["ID", "Name", "Date", "Time", "Status", "Camera"])
        for r in records:
            writer.writerow([r["id"], r["name"], r["date"], r["time"], r["status"], r["camera_id"]])
        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode("utf-8-sig")),
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"{filename}.csv",
        )

    # ── Excel ─────────────────────────────────────────────────────────────────
    if fmt == "excel":
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
        except ImportError:
            return jsonify({"error": "openpyxl not installed"}), 500

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Attendance {date_q}"

        # Header row styling
        headers = ["ID", "Student Name", "Date", "Time", "Status", "Camera ID"]
        header_fill = PatternFill("solid", fgColor="1F3864")
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font      = Font(bold=True, color="FFFFFF")
            cell.fill      = header_fill
            cell.alignment = Alignment(horizontal="center")

        # Status color mapping
        status_colors = {"Present": "C6EFCE", "Late": "FFEB9C", "Absent": "FFC7CE"}

        for row_idx, r in enumerate(records, 2):
            ws.cell(row=row_idx, column=1, value=r["id"])
            ws.cell(row=row_idx, column=2, value=r["name"])
            ws.cell(row=row_idx, column=3, value=r["date"])
            ws.cell(row=row_idx, column=4, value=r["time"])
            status_cell = ws.cell(row=row_idx, column=5, value=r["status"])
            ws.cell(row=row_idx, column=6, value=r["camera_id"])
            color = status_colors.get(r["status"], "FFFFFF")
            status_cell.fill = PatternFill("solid", fgColor=color)

        # Auto column widths
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=0)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 30)

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"{filename}.xlsx",
        )

    # ── PDF ───────────────────────────────────────────────────────────────────
    if fmt == "pdf":
        try:
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.lib           import colors
            from reportlab.lib.styles    import getSampleStyleSheet
            from reportlab.platypus      import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
            from reportlab.lib.units     import cm
        except ImportError:
            return jsonify({"error": "reportlab not installed"}), 500

        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                                leftMargin=1*cm, rightMargin=1*cm,
                                topMargin=1.5*cm, bottomMargin=1.5*cm)
        styles  = getSampleStyleSheet()
        content = []

        # Title
        content.append(Paragraph(f"<b>Smart Attendance Report — {date_q}</b>", styles["Title"]))
        content.append(Spacer(1, 0.5*cm))

        # Stats summary
        present = sum(1 for r in records if r["status"] == "Present")
        late    = sum(1 for r in records if r["status"] == "Late")
        content.append(Paragraph(
            f"Total: <b>{len(records)}</b> &nbsp; Present: <b>{present}</b> &nbsp; Late: <b>{late}</b>",
            styles["Normal"]
        ))
        content.append(Spacer(1, 0.5*cm))

        # Table data
        table_data = [["#", "Student Name", "Date", "Time", "Status", "Camera"]]
        for r in records:
            table_data.append([
                str(r["id"]), r["name"], r["date"], r["time"],
                r["status"], str(r["camera_id"])
            ])

        col_widths = [1.2*cm, 6*cm, 3*cm, 3*cm, 3*cm, 2.5*cm]
        t = Table(table_data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND",  (0, 0), (-1, 0),  colors.HexColor("#1F3864")),
            ("TEXTCOLOR",   (0, 0), (-1, 0),  colors.white),
            ("FONTNAME",    (0, 0), (-1, 0),  "Helvetica-Bold"),
            ("FONTSIZE",    (0, 0), (-1, 0),  10),
            ("ALIGN",       (0, 0), (-1, -1), "CENTER"),
            ("VALIGN",      (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0F4FF")]),
            ("GRID",        (0, 0), (-1, -1),  0.5, colors.grey),
            ("FONTSIZE",    (0, 1), (-1, -1),  9),
        ]))
        # Color "Late" rows
        for i, r in enumerate(records, 1):
            if r["status"] == "Late":
                t.setStyle(TableStyle([("BACKGROUND", (4, i), (4, i), colors.HexColor("#FFF2CC"))]))
        content.append(t)

        doc.build(content)
        buf.seek(0)
        return send_file(buf, mimetype="application/pdf",
                         as_attachment=True, download_name=f"{filename}.pdf")

    return jsonify({"error": f"Unknown format '{fmt}'"}), 400


# ══════════════════════════════════════════════════════════════════════════════
# PHASE 4 — DEPARTMENT / CLASS API (for student organization)
# ══════════════════════════════════════════════════════════════════════════════

@main_bp.route("/api/departments")
@login_required
def api_departments():
    """Return distinct departments from the students table."""
    from database.db_init import get_connection
    conn  = get_connection()
    rows  = conn.execute("SELECT DISTINCT department FROM students WHERE department IS NOT NULL").fetchall()
    conn.close()
    return jsonify([r[0] for r in rows if r[0]])

