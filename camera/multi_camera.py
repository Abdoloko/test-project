"""
multi_camera.py -- Manage multiple CameraStream instances simultaneously.
Each camera runs in its own background thread.
"""

import threading
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from camera.camera_stream import CameraStream
from config.settings import MAX_CAMERAS


class MultiCameraManager:
    """
    Manages a pool of CameraStream objects identified by camera_id.
    Cameras can be added/removed at runtime.
    """

    def __init__(self):
        self._cameras: dict[int, CameraStream] = {}
        self._lock = threading.Lock()

    def add_camera(self, camera_id: int, **kwargs) -> bool:
        """Open and register a new camera. Returns True on success."""
        if len(self._cameras) >= MAX_CAMERAS:
            print(f"[MultiCam] Max camera limit ({MAX_CAMERAS}) reached.")
            return False
        if camera_id in self._cameras:
            print(f"[MultiCam] Camera {camera_id} already registered.")
            return False
        try:
            cam = CameraStream(camera_id=camera_id, **kwargs).start()
            with self._lock:
                self._cameras[camera_id] = cam
            print(f"[MultiCam] Camera {camera_id} added.")
            return True
        except RuntimeError as e:
            print(f"[MultiCam] Failed to add camera {camera_id}: {e}")
            return False

    def remove_camera(self, camera_id: int):
        with self._lock:
            cam = self._cameras.pop(camera_id, None)
        if cam:
            cam.stop()
            print(f"[MultiCam] Camera {camera_id} removed.")

    def read(self, camera_id: int):
        """Read the latest frame from a specific camera."""
        cam = self._cameras.get(camera_id)
        return cam.read() if cam else None

    def read_all(self) -> dict:
        """Return {camera_id: frame} for all active cameras."""
        frames = {}
        with self._lock:
            for cid, cam in self._cameras.items():
                frames[cid] = cam.read()
        return frames

    def camera_ids(self) -> list[int]:
        return list(self._cameras.keys())

    def stop_all(self):
        with self._lock:
            cams = list(self._cameras.values())
            self._cameras.clear()
        for cam in cams:
            cam.stop()
        print("[MultiCam] All cameras stopped.")

    def status(self) -> list[dict]:
        """Return status info for each active camera."""
        result = []
        with self._lock:
            for cid, cam in self._cameras.items():
                result.append({
                    "camera_id": cid,
                    "fps":       cam.fps,
                    "running":   cam.is_running,
                })
        return result

