"""
mediapipe_detector.py -- Fast face detection using MediaPipe.
Replaces HOG + Haar cascade. Much more accurate and lighting-robust.
Falls back gracefully to Haar cascade if MediaPipe not installed.
"""

import cv2
import numpy as np
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from config.constants import COLOR_GREEN, FONT_SCALE, FONT_THICKNESS

try:
    import mediapipe as mp
    # mediapipe 0.10+ moved solutions to a separate package
    try:
        _mp_face = mp.solutions.face_detection
        MEDIAPIPE_AVAILABLE = True
    except AttributeError:
        # Try the new mediapipe Tasks API or just disable
        MEDIAPIPE_AVAILABLE = False
        print("[Detector] MediaPipe solutions API not available (v0.10+). Using Haar cascade.")
except ImportError:
    MEDIAPIPE_AVAILABLE = False
    print("[Detector] MediaPipe not installed. Using Haar cascade fallback.")

_mp_face = None
if MEDIAPIPE_AVAILABLE:
    try:
        import mediapipe as mp
        _mp_face = mp.solutions.face_detection
    except Exception:
        MEDIAPIPE_AVAILABLE = False

_haar = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)


class FaceDetector:
    """
    Wraps MediaPipe Face Detection for fast, robust face bounding boxes.
    Returns the same dict format as PersonDetector so the pipeline is drop-in.
    """

    def __init__(self, min_confidence: float = 0.6):
        self.min_confidence = min_confidence
        self._detector = None

    def _load(self):
        if self._detector is None and MEDIAPIPE_AVAILABLE:
            self._detector = _mp_face.FaceDetection(
                model_selection=0,           # 0 = short range (<=2m), fast
                min_detection_confidence=self.min_confidence
            )

    def detect_faces(self, frame: np.ndarray) -> list[dict]:
        """
        Detect faces in a BGR frame.
        Returns list of dicts: [{x1, y1, x2, y2, confidence}]
        """
        self._load()
        h, w = frame.shape[:2]
        results = []

        if MEDIAPIPE_AVAILABLE and self._detector:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            det = self._detector.process(rgb)
            if det.detections:
                for d in det.detections:
                    box  = d.location_data.relative_bounding_box
                    conf = d.score[0]
                    x1 = max(0, int(box.xmin * w))
                    y1 = max(0, int(box.ymin * h))
                    x2 = min(w, int((box.xmin + box.width)  * w))
                    y2 = min(h, int((box.ymin + box.height) * h))
                    results.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2,
                                    "confidence": round(float(conf), 3)})
        else:
            # Haar fallback
            gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = _haar.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))
            for (x, y, fw, fh) in faces:
                results.append({"x1": x, "y1": y, "x2": x + fw, "y2": y + fh,
                                 "confidence": 1.0})
        return results

    def draw_detections(self, frame: np.ndarray, faces: list[dict]) -> np.ndarray:
        for f in faces:
            cv2.rectangle(frame, (f["x1"], f["y1"]), (f["x2"], f["y2"]),
                          COLOR_GREEN, FONT_THICKNESS)
        return frame
