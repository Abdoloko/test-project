"""
camera_stream.py -- Video capture module for a single camera.
Supports webcam and Raspberry Pi camera stream.
"""

import cv2
import threading
import time
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import CAMERA_ID, FRAME_WIDTH, FRAME_HEIGHT, SKIP_FRAMES


class CameraStream:
    """
    Threaded camera capture with frame buffering.
    Using a background thread prevents the main loop from blocking on camera reads,
    ensuring real-time performance.
    """

    def __init__(self, camera_id: int = None,
                 width: int = FRAME_WIDTH, height: int = FRAME_HEIGHT):
        self.camera_id   = camera_id if camera_id is not None else CAMERA_ID
        self.width       = width
        self.height      = height
        self._cap        = None
        self._frame      = None
        self._lock       = threading.Lock()
        self._running    = False
        self._thread     = None
        self._fps        = 0.0
        self._frame_count = 0

    # ── Public API ────────────────────────────────────────────────────────────

    def start(self) -> "CameraStream":
        """Open camera and start background capture thread."""
        print(f"[Camera Debug] Initializing camera_id={self.camera_id} (type: {type(self.camera_id)})")
        
        if isinstance(self.camera_id, str) and self.camera_id.startswith("http"):
            # IoT Network stream (IP Webcam, etc.)
            # Force FFMPEG backend so OpenCV doesn't secretly grab Webcam 0 on Windows
            self._cap = cv2.VideoCapture(self.camera_id, cv2.CAP_FFMPEG)
        elif sys.platform == "win32":
            # Avoid MSMF lock/freeze errors on Windows for USB webcams
            self._cap = cv2.VideoCapture(self.camera_id, cv2.CAP_DSHOW)
        else:
            self._cap = cv2.VideoCapture(self.camera_id)
            
        if not self._cap.isOpened():
            # Only fallback if it's a typical local camera integer
            if isinstance(self.camera_id, int):
                self._cap = cv2.VideoCapture(self.camera_id)
            
            if not self._cap.isOpened():
                raise RuntimeError(f"[Camera] Cannot open camera ID {self.camera_id}")
                
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH,  self.width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)   # minimize latency

        self._running = True
        self._thread  = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        print(f"[Camera {self.camera_id}] Started -- {self.width}×{self.height}")
        return self

    def read(self):
        """Return the most recent frame (thread-safe). None if not ready."""
        with self._lock:
            return self._frame.copy() if self._frame is not None else None

    def stop(self):
        """Stop capture thread and release the camera."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._cap:
            self._cap.release()
        print(f"[Camera {self.camera_id}] Stopped.")

    @property
    def fps(self) -> float:
        return round(self._fps, 1)

    @property
    def is_running(self) -> bool:
        return self._running

    # ── Internal capture loop ─────────────────────────────────────────────────

    def _capture_loop(self):
        t0 = time.time()
        while self._running:
            ret, frame = self._cap.read()
            if not ret:
                time.sleep(0.05)
                continue
            self._frame_count += 1
            # Calculate FPS every 30 frames
            if self._frame_count % 30 == 0:
                elapsed = time.time() - t0
                self._fps = 30 / elapsed if elapsed > 0 else 0
                t0 = time.time()
                self._frame_count = 0

            with self._lock:
                self._frame = frame

    # ── Context manager support ───────────────────────────────────────────────
    def __enter__(self):
        return self.start()

    def __exit__(self, *args):
        self.stop()

