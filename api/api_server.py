"""
api_server.py -- Standalone REST API for remote camera nodes.
Camera agents POST recognition results here; they don't need a browser.

Endpoints:
    POST /api/camera/mark    -- report a recognition event
    GET  /api/camera/status  -- health check
"""

import os
import sys
from flask import Flask, request, jsonify

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import SECRET_KEY
from database.queries import (
    get_student_by_name, already_marked_today, mark_attendance
)
from attendance.rules import determine_status

app = Flask(__name__)
app.secret_key = SECRET_KEY

# ── Simple API key auth for camera nodes ──────────────────────────────────────
API_KEY = os.environ.get("ATTENDANCE_API_KEY", "camera-secret-key")


def _require_api_key():
    key = request.headers.get("X-API-Key") or request.args.get("api_key")
    if key != API_KEY:
        return jsonify({"error": "Unauthorized"}), 401
    return None


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/api/camera/status", methods=["GET"])
def status():
    return jsonify({"status": "ok", "service": "Smart Attendance API"})


@app.route("/api/camera/mark", methods=["POST"])
def camera_mark():
    """
    Called by a camera node when it recognizes a face.
    Body (JSON): { "name": "...", "camera_id": 1, "qr_code": "..." (optional) }
    """
    auth_error = _require_api_key()
    if auth_error:
        return auth_error

    data      = request.get_json(force=True) or {}
    name      = (data.get("name") or "").strip()
    camera_id = int(data.get("camera_id", 0))

    if not name or name == "Unknown":
        return jsonify({"error": "Valid student name required"}), 400

    student = get_student_by_name(name)
    if not student:
        return jsonify({"error": f"Student '{name}' not in database"}), 404

    if already_marked_today(student["id"]):
        return jsonify({"message": "Already marked today", "status": "skipped"}), 200

    status = determine_status()
    rec_id = mark_attendance(student["id"], name, status, camera_id=camera_id)

    return jsonify({
        "success":   True,
        "student":   name,
        "status":    status,
        "record_id": rec_id,
    }), 201


if __name__ == "__main__":
    from config.settings import PORT
    print(f"[API Server] Running on port {PORT + 1}")
    app.run(host="0.0.0.0", port=PORT + 1, debug=False)

