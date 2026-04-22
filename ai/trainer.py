"""
trainer.py -- Background model retraining manager.

Features:
 - Retrain on demand (triggered from dashboard or on new student enroll)
 - Status tracking (idle / training / done / error)
 - Thread-safe — runs in background without blocking Flask
"""

import os
import sys
import threading
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Training state (module-level singleton) ────────────────────────────────────
_state = {
    "status":     "idle",      # idle | training | done | error
    "message":    "No training started yet.",
    "last_train": None,        # ISO string of last successful training
    "progress":   0,           # 0-100
}
_lock      = threading.Lock()
_train_thr = None


def get_status() -> dict:
    with _lock:
        return dict(_state)


def _set_state(**kwargs):
    with _lock:
        _state.update(kwargs)


def _run_training():
    """Execute the training pipeline in background thread."""
    _set_state(status="training", message="Loading student photos...", progress=10)
    try:
        # Try DeepFace first (better accuracy)
        from ai.face_recognition.encode_faces_deepface import encode_all_students_deepface
        _set_state(progress=30, message="Generating DeepFace embeddings (may take 1-2 min)...")
        ok = encode_all_students_deepface(verbose=False)

        if ok:
            _set_state(
                status="done",
                message=f"DeepFace model trained successfully!",
                last_train=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                progress=100,
            )
            # Reload the recognizer in the running AttendanceManagers
            try:
                from attendance.attendance_manager import reload_recognizer
                reload_recognizer()
                _set_state(message="DeepFace model trained & reloaded live!")
            except Exception:
                pass
        else:
            raise RuntimeError("encode_all_students_deepface() returned False")

    except Exception as e:
        # Fallback to FisherFaces if DeepFace fails
        try:
            _set_state(progress=50, message="DeepFace failed, falling back to FisherFaces...")
            from ai.face_recognition.encode_faces import encode_all_students
            encode_all_students(verbose=False)
            # Reload
            try:
                from attendance.attendance_manager import reload_recognizer
                reload_recognizer()
            except Exception:
                pass
            _set_state(
                status="done",
                message="FisherFaces model trained (DeepFace unavailable).",
                last_train=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                progress=100,
            )
        except Exception as fe:
            _set_state(
                status="error",
                message=f"Training failed: {fe}",
                progress=0,
            )


def start_training() -> bool:
    """
    Start a background retraining job.
    Returns False if training is already in progress.
    """
    global _train_thr
    with _lock:
        if _state["status"] == "training":
            return False
    _train_thr = threading.Thread(target=_run_training, daemon=True)
    _train_thr.start()
    return True


def trigger_retrain_after_enroll():
    """
    Called automatically after a new student is enrolled.
    Waits 3 seconds (so the photos are fully saved) then retrains.
    """
    def _delayed():
        time.sleep(3)
        start_training()

    t = threading.Thread(target=_delayed, daemon=True)
    t.start()
