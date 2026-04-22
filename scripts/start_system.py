"""
start_system.py -- Launch the full Smart Attendance System.

Starts two threads in parallel:
  1. Flask web dashboard (main thread)
  2. CV pipeline (background thread) -- captures camera, runs AI, marks attendance

Usage:
    python scripts/start_system.py
    python scripts/start_system.py --no-camera   (web only)
"""

import sys
import os
import threading
import argparse
import time
import signal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import HOST, PORT, SKIP_FRAMES
from database.db_init import init_db


# ── CV Pipeline (runs in background thread) ───────────────────────────────────
def run_cv_pipeline(stop_event: threading.Event):
    """
    Continuously capture frames, run the attendance pipeline,
    and optionally display a preview window.
    """
    try:
        import cv2
    except ImportError:
        print("[CV] ✗ opencv-python not installed. Camera pipeline disabled.")
        return

    from camera.camera_stream         import CameraStream
    from attendance.attendance_manager import AttendanceManager

    print("[CV] Starting computer vision pipeline...")
    manager = AttendanceManager(camera_id=0)

    try:
        with CameraStream() as cam:
            time.sleep(1)  # let camera warm up
            print("[CV] Camera running -- press Ctrl+C to stop")

            while not stop_event.is_set():
                frame = cam.read()
                if frame is None:
                    time.sleep(0.02)
                    continue

                result = manager.process_frame(frame)

                # Show annotated preview (comment out on headless server)
                cv2.imshow("Smart Attendance -- Live", result["annotated"])
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    stop_event.set()
                    break

    except RuntimeError as e:
        print(f"[CV] [x] Camera error: {e}")
    finally:
        cv2.destroyAllWindows()
        print("[CV] Pipeline stopped.")


# ── Flask + SocketIO ───────────────────────────────────────────────────────────
def run_flask():
    from app import create_app
    from app.extensions import socketio
    flask_app = create_app()
    print(f"[Web] Dashboard -> http://localhost:{PORT}/dashboard")
    socketio.run(flask_app, host=HOST, port=PORT, debug=False,
                 use_reloader=False, allow_unsafe_werkzeug=True)


# ── Entry point ────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Smart Attendance System")
    parser.add_argument("--no-camera", action="store_true",
                        help="Start only the web dashboard (no CV pipeline)")
    args = parser.parse_args()

    print("=" * 55)
    print("  Smart Attendance System  -- Starting")
    print("=" * 55)

    # Initialize the database
    init_db()

    stop_event = threading.Event()

    # Handle Ctrl+C gracefully
    def _signal_handler(sig, frame):
        print("\n[Main] Shutting down...")
        stop_event.set()
        sys.exit(0)
    signal.signal(signal.SIGINT, _signal_handler)

    if not args.no_camera:
        cv_thread = threading.Thread(target=run_cv_pipeline,
                                     args=(stop_event,), daemon=True)
        cv_thread.start()
    else:
        print("[Main] CV pipeline disabled (--no-camera).")

    # Run Flask in the main thread (blocking)
    run_flask()


if __name__ == "__main__":
    main()

