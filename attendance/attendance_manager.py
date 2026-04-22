"""
attendance_manager.py -- Core attendance orchestrator (v3 — Pro Upgrade).
Pipeline: MediaPipe Detection → FisherFaces+CLAHE → QR → Liveness → Rules → DB → SocketIO

Upgrades in this version:
  Step 2: Anti-Spam — per-face 30s cooldown + max 4 snapshots/day/unknown
  Step 3: Liveness  — require face visible in N consecutive AI frames before marking
  Step 4: Confidence tiers forwarded to SocketIO (uncertain faces are flagged)
"""

import cv2
import os
import sys
import time
import hashlib
import numpy as np
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import (
    SKIP_FRAMES, QR_ENABLED, SNAPSHOTS_DIR, FACE_TOLERANCE
)
from config.constants import STATUS_UNKNOWN
from ai.detection.mediapipe_detector import FaceDetector
from ai.qr_verification.qr_reader    import QRReader

# ── Recognizer selection (DeepFace preferred, FisherFaces as fallback) ────────
try:
    from ai.face_recognition.recognize_deepface import DeepFaceRecognizer as _RecogCls, _df_available as _DF_OK
    if not _DF_OK:
        raise ImportError("deepface library not available")
    _USING_DEEPFACE = True
except Exception:
    from ai.face_recognition.recognize import FaceRecognizer as _RecogCls
    _USING_DEEPFACE = False
from attendance.rules                 import determine_status, verify_identity, should_mark_attendance
from database.queries                 import (
    get_student_by_name, get_student_by_qr,
    already_marked_today, mark_attendance, log_unknown
)

# ── Anti-spam settings ────────────────────────────────────────────────────────
UNKNOWN_COOLDOWN       = 30    # seconds between unknown alerts for same face area
KNOWN_COOLDOWN         = 5     # seconds between marking same known person again
UNKNOWN_MAX_IMAGES_DAY = 50    # max snapshot saves per day (increased; configurable via Settings page)

# ── Liveness settings ─────────────────────────────────────────────────────────
LIVENESS_FRAMES_NEEDED = 3     # face must appear in N consecutive AI frames before marking

# SocketIO instance injected at runtime to avoid circular imports
_socketio = None

# Registry of all active AttendanceManager instances (for live reloading)
_all_managers: list = []


def set_socketio(sio):
    global _socketio
    _socketio = sio


def reload_recognizer():
    """Reload face encodings in all running AttendanceManager instances."""
    for mgr in _all_managers:
        try:
            mgr.recognizer.reload_encodings()
            print(f"[Trainer] Live reload → Camera {mgr.camera_id} recognizer updated.")
        except Exception as e:
            print(f"[Trainer] Reload error: {e}")

def _emit(event: str, data: dict):
    """Thread-safe SocketIO emit (no-op if SocketIO not set)."""
    if _socketio:
        try:
            _socketio.emit(event, data, namespace="/")
        except Exception:
            pass


def _face_region_key(x1: int, y1: int, x2: int, y2: int) -> str:
    """
    Create a short hash key for a face region.
    Groups unknown faces by approximate screen position (anti-spam per-face zone).
    Buckets: 32px grid to account for slight movement.
    """
    bx = (x1 + x2) // 2 // 32
    by = (y1 + y2) // 2 // 32
    return f"uk_{bx}_{by}"


def _count_unknown_snapshots_today(camera_id: int) -> int:
    """Count how many unknown snapshots were saved today for this camera."""
    from database.db_init import get_connection
    from datetime import date
    today = date.today().isoformat()
    conn  = get_connection()
    count = conn.execute(
        "SELECT COUNT(*) FROM unknown_persons WHERE date=? AND camera_id=? AND snapshot IS NOT NULL",
        (today, camera_id)
    ).fetchone()[0]
    conn.close()
    return count


class AttendanceManager:
    """
    Full pipeline per frame:
        Frame → MediaPipe (faces) → FisherFaces+CLAHE (who) → Liveness → QR → Rules → DB → SocketIO
    """

    def __init__(self, camera_id: int = 0):
        self.camera_id      = camera_id
        self.detector       = FaceDetector(min_confidence=0.6)
        self.recognizer     = _RecogCls()
        self.qr_reader      = QRReader()
        self._frame_index   = 0
        self._last_results  = []
        self._last_faces    = []

        # Rate-limit: name → last_marked_timestamp
        self._recent_marked: dict[str, float]  = {}
        # Anti-spam: face_region_key → last_alert_timestamp (30s cooldown)
        self._unknown_times: dict[str, float]  = {}
        # Liveness: name/key → consecutive_frame_count
        self._liveness_frames: dict[str, int]  = {}

        # Register this instance for live reload
        _all_managers.append(self)
        engine = "DeepFace" if _USING_DEEPFACE else "FisherFaces"
        print(f"[Attendance] Camera {camera_id} — using {engine} recognizer.")

    def reload_faces(self):
        self.recognizer.reload_encodings()

    def set_thresholds(self, known: float = None, uncertain: float = None):
        """Admin-controlled threshold adjustment (called from /api/settings)."""
        self.recognizer.set_thresholds(known=known, uncertain=uncertain)

    def process_frame(self, frame: np.ndarray) -> dict:
        self._frame_index += 1
        annotated = frame.copy()

        # ── Frame skip: draw cached boxes on non-AI frames ──────────────────
        if self._frame_index % SKIP_FRAMES != 0:
            self.detector.draw_detections(annotated, self._last_faces)
            self.recognizer.draw_results(annotated, self._last_results)
            self._overlay_stats(annotated, len(self._last_faces), len(self._last_results), [])
            return {"persons": self._last_faces, "faces": self._last_results,
                    "qr_codes": [], "events": [], "annotated": annotated}

        # ── 1. MediaPipe face detection ──────────────────────────────────────
        faces = self.detector.detect_faces(frame)
        self.detector.draw_detections(annotated, faces)
        self._last_faces = faces

        # ── 2. FisherFaces+CLAHE recognition ────────────────────────────────
        recog_results = self.recognizer.recognize_faces(frame, faces)
        self.recognizer.draw_results(annotated, recog_results)
        self._last_results = recog_results

        # ── 3. QR scanning ───────────────────────────────────────────────────
        qr_codes = []
        if QR_ENABLED:
            try:
                qr_codes = self.qr_reader.scan(frame)
                self.qr_reader.draw_qr_boxes(annotated, qr_codes)
            except Exception:
                pass

        # ── 4. Attendance logic ───────────────────────────────────────────────
        events = []
        for face_result in recog_results:
            event = self._process_face_event(face_result, qr_codes, frame)
            if event:
                events.append(event)

        # ── 5. Stats overlay ─────────────────────────────────────────────────
        self._overlay_stats(annotated, len(faces), len(recog_results), events)

        return {"persons": faces, "faces": recog_results,
                "qr_codes": qr_codes, "events": events, "annotated": annotated}

    # ── Private helpers ───────────────────────────────────────────────────────

    def _process_face_event(self, face: dict, qr_codes: list, frame: np.ndarray) -> dict | None:
        face_name  = face.get("name", "Unknown")
        confidence = face.get("confidence", 0.0)
        tier       = face.get("tier", "unknown")
        now_ts     = time.time()

        # ── UNKNOWN person handling ──────────────────────────────────────────
        if tier == "unknown":
            region_key = _face_region_key(face["x1"], face["y1"], face["x2"], face["y2"])

            # Anti-spam: 30-second cooldown per face region
            last_alert = self._unknown_times.get(region_key, 0)
            if now_ts - last_alert < UNKNOWN_COOLDOWN:
                return None
            self._unknown_times[region_key] = now_ts

            # Anti-disk-fill: max 4 images per day per camera
            snapshot = None
            if _count_unknown_snapshots_today(self.camera_id) < UNKNOWN_MAX_IMAGES_DAY:
                snapshot = self._save_snapshot(frame, "unknown")

            log_unknown(camera_id=self.camera_id, snapshot=snapshot, confidence=confidence)

            # ── Telegram Async Notification ──
            def _send_tg():
                from database.db_init import get_connection
                import requests
                try:
                    conn = get_connection()
                    token = conn.execute("SELECT value FROM settings WHERE key='telegram_token'").fetchone()
                    chat = conn.execute("SELECT value FROM settings WHERE key='telegram_chat'").fetchone()
                    conn.close()
                    if token and chat and token[0] and chat[0]:
                        msg = f"🚨 *Security Alert*\n\nUnknown person detected!\n📷 Camera: {self.camera_id}\n🎯 Confidence: {confidence:.0%}\n⏰ Time: {datetime.now().strftime('%H:%M:%S')}"
                        url = f"https://api.telegram.org/bot{token[0].strip()}/sendPhoto"
                        
                        kwargs = {"data": {"chat_id": chat[0].strip(), "caption": msg, "parse_mode": "Markdown"}}
                        if snapshot and os.path.exists(snapshot):
                            with open(snapshot, 'rb') as f:
                                # We must read the file completely before the context manager closes
                                files = {"photo": f}
                                requests.post(url, files=files, data=kwargs["data"], timeout=5)
                        else:
                            requests.post(f"https://api.telegram.org/bot{token[0].strip()}/sendMessage", 
                                          json={"chat_id": chat[0].strip(), "text": msg, "parse_mode": "Markdown"}, timeout=5)
                except Exception as e:
                    print(f"[Telegram] Failed to send alert: {e}")

            import threading
            threading.Thread(target=_send_tg, daemon=True).start()

            # 🔴 Real-time alert
            _emit("alert_unknown", {
                "time":       datetime.now().strftime("%H:%M:%S"),
                "camera_id":  self.camera_id,
                "snapshot":   os.path.basename(snapshot) if snapshot else None,
                "confidence": round(confidence, 2),
            })
            print(f"[Alert] UNKNOWN on cam {self.camera_id} (conf={confidence:.0%})")
            return {"name": "Unknown", "status": STATUS_UNKNOWN, "action": "logged"}

        # ── UNCERTAIN: flag but don't mark attendance ────────────────────────
        if tier == "uncertain":
            # Emit a softer alert for uncertain matches
            _emit("alert_uncertain", {
                "name":       face_name,
                "confidence": round(confidence, 2),
                "camera_id":  self.camera_id,
                "time":       datetime.now().strftime("%H:%M:%S"),
            })
            return {"name": face_name, "status": "UNCERTAIN", "action": "flagged"}

        # ── KNOWN person: liveness check before marking ──────────────────────
        # Liveness: require face visible in LIVENESS_FRAMES_NEEDED consecutive frames
        liveness_key = face_name
        self._liveness_frames[liveness_key] = self._liveness_frames.get(liveness_key, 0) + 1
        if self._liveness_frames[liveness_key] < LIVENESS_FRAMES_NEEDED:
            return None  # Not enough consecutive frames yet

        # Rate-limit: don't re-mark same person within KNOWN_COOLDOWN seconds
        if now_ts - self._recent_marked.get(face_name, 0) < KNOWN_COOLDOWN:
            return None

        student = get_student_by_name(face_name)
        if not student:
            return None

        # QR cross-check (optional)
        if QR_ENABLED and qr_codes:
            qr_payload = qr_codes[0]["data"]
            qr_student = get_student_by_qr(qr_payload)
            qr_name    = qr_student["name"] if qr_student else None
            ok, reason = verify_identity(face_name, qr_name)
            if not ok:
                return {"name": face_name, "status": "QR_MISMATCH",
                        "action": "rejected", "reason": reason}

        # Duplicate check
        should, _ = should_mark_attendance(already_marked_today(student["id"]))
        if not should:
            # Reset liveness counter — they were already marked
            self._liveness_frames[liveness_key] = 0
            return {"name": face_name, "status": "DUPLICATE", "action": "skipped"}

        # ── Mark attendance ──────────────────────────────────────────────────
        status   = determine_status()
        snapshot = self._save_snapshot(frame, face_name)
        rec_id   = mark_attendance(
            student["id"], face_name, status,
            camera_id=self.camera_id, snapshot=snapshot
        )
        self._recent_marked[face_name]    = now_ts
        self._liveness_frames[liveness_key] = 0   # reset after marking
        print(f"[Attendance] ✓ {face_name} — {status} (conf={confidence:.0%}, cam {self.camera_id})")

        # 🟢 Real-time attendance update
        _emit("attendance_update", {
            "name":       face_name,
            "status":     status,
            "time":       datetime.now().strftime("%H:%M:%S"),
            "camera_id":  self.camera_id,
            "confidence": round(confidence, 2),
            "student_id": student["id"],
        })
        return {"name": face_name, "status": status, "action": "marked", "id": rec_id}

    def _save_snapshot(self, frame: np.ndarray, name: str) -> str | None:
        try:
            os.makedirs(SNAPSHOTS_DIR, exist_ok=True)
            ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{name}_{ts}.jpg"
            path     = os.path.join(SNAPSHOTS_DIR, filename)
            cv2.imwrite(path, frame)
            return path
        except Exception as e:
            print(f"[Snapshot] Error: {e}")
            return None

    def _overlay_stats(self, frame, n_faces, n_recog, events):
        lines = [
            f"Faces:  {n_faces}",
            f"Recog:  {n_recog}",
            f"Events: {len(events)}",
        ]
        for i, text in enumerate(lines):
            cv2.putText(frame, text, (10, 25 + i * 22),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 200), 2)
