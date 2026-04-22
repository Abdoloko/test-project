"""
recognize.py -- Real-time recognition using OpenCV FisherFaces (upgraded).
Improvements:
  - CLAHE preprocessing (much better than equalizeHist for varied lighting)
  - 3-tier confidence system: Known (>0.85) / Uncertain (0.70-0.85) / Unknown (<0.70)
  - Configurable threshold from settings (runtime admin control ready)
  - Per-face confidence scores displayed on frame
"""

import os
import sys
import pickle
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from config.settings import FACE_ENCODINGS_PATH
from config.constants import COLOR_GREEN, COLOR_RED, FONT_SCALE, FONT_THICKNESS

# ── Paths ──────────────────────────────────────────────────────────────────────
FISHER_MODEL_PATH = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "fisher_model.yml")
LBPH_MODEL_PATH   = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "lbph_model.yml")
LABEL_MAP_PATH    = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "fisher_labels.pkl")
FACE_SIZE         = (100, 100)

# ── Confidence tiers (can be overridden by admin at runtime) ───────────────────
TIER_KNOWN      = 0.82    # score > this  → Known (green)
TIER_UNCERTAIN  = 0.60    # score > this  → Uncertain (orange) — could be known
FISHER_THRESHOLD = 1800.0 # distance above this → Unknown
LBPH_THRESHOLD  = 80.0

# ── CLAHE for lighting-robust preprocessing ────────────────────────────────────
_clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)


def _preprocess(gray_crop: np.ndarray) -> np.ndarray:
    """
    CLAHE preprocessing — handles bright/dark rooms much better than equalizeHist.
    Step 1: resize to fixed size
    Step 2: CLAHE (contrast-limited adaptive histogram equalization)
    Step 3: Gaussian blur to reduce noise from compression artifacts
    """
    resized = cv2.resize(gray_crop, FACE_SIZE)
    enhanced = _clahe.apply(resized)
    blurred = cv2.GaussianBlur(enhanced, (3, 3), 0)
    return blurred


class FaceRecognizer:
    def __init__(self, tolerance: float = None):
        self.recognizer    = None
        self.use_lbph      = False
        self.labels_map    = {}
        self._loaded       = False
        self.threshold     = FISHER_THRESHOLD
        # Runtime-adjustable tiers (can be set by admin via /api/settings)
        self.tier_known     = TIER_KNOWN
        self.tier_uncertain = TIER_UNCERTAIN

    def set_thresholds(self, known: float = None, uncertain: float = None):
        """Allow admin to adjust recognition sensitivity at runtime."""
        if known is not None:
            self.tier_known = max(0.0, min(1.0, known))
        if uncertain is not None:
            self.tier_uncertain = max(0.0, min(1.0, uncertain))
        print(f"[FaceRecognize] Thresholds updated — Known>{self.tier_known:.2f} Uncertain>{self.tier_uncertain:.2f}")

    def reload_encodings(self):
        if not os.path.exists(LABEL_MAP_PATH):
            print("[FaceRecognize] No trained model found. Run train_faces.py first.")
            self._loaded = True
            return

        with open(LABEL_MAP_PATH, "rb") as f:
            self.labels_map = pickle.load(f)

        use_lbph_fallback = os.path.exists(FISHER_MODEL_PATH + ".skip")

        if not use_lbph_fallback and os.path.exists(FISHER_MODEL_PATH):
            self.recognizer = cv2.face.FisherFaceRecognizer_create()
            self.recognizer.read(FISHER_MODEL_PATH)
            self.use_lbph  = False
            self.threshold = FISHER_THRESHOLD
        elif os.path.exists(LBPH_MODEL_PATH):
            self.recognizer = cv2.face.LBPHFaceRecognizer_create()
            self.recognizer.read(LBPH_MODEL_PATH)
            self.use_lbph  = True
            self.threshold = LBPH_THRESHOLD
        else:
            print("[FaceRecognize] No model file found.")
            self._loaded = True
            return

        self._loaded = True
        mode = "LBPH" if self.use_lbph else "FisherFaces+CLAHE"
        print(f"[FaceRecognize] Loaded {mode} model ({len(self.labels_map)} student(s)).")

    def _ensure_loaded(self):
        if not self._loaded:
            self.reload_encodings()

    def _classify(self, label_id: int, dist: float) -> tuple[str, float, str]:
        """
        Convert Fisher/LBPH distance to (name, confidence_score, tier).
        Returns: ("Alice", 0.91, "known") | ("Alice", 0.74, "uncertain") | ("Unknown", 0.0, "unknown")
        """
        if dist < self.threshold:
            name  = self.labels_map.get(label_id, "Unknown")
            score = round(max(1.0 - dist / self.threshold, 0.0), 2)
            if score >= self.tier_known:
                return name, score, "known"
            elif score >= self.tier_uncertain:
                # Uncertain — possibly known but low confidence
                return name, score, "uncertain"
            else:
                return "Unknown", score, "unknown"
        return "Unknown", 0.0, "unknown"

    def recognize_faces(self, frame: np.ndarray, person_boxes: list = None) -> list:
        """
        Recognize faces. Returns list of dicts with:
          name, confidence, tier (known/uncertain/unknown), x1/y1/x2/y2
        """
        self._ensure_loaded()
        if self.recognizer is None:
            return []

        gray    = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        results = []

        if person_boxes:
            for b in person_boxes:
                x1, y1, x2, y2 = b["x1"], b["y1"], b["x2"], b["y2"]
                crop = gray[y1:y2, x1:x2]
                if crop.size == 0 or (x2 - x1) < 24 or (y2 - y1) < 24:
                    continue
                try:
                    face_roi       = _preprocess(crop)
                    label_id, dist = self.recognizer.predict(face_roi)
                    name, score, tier = self._classify(label_id, dist)
                    results.append({"name": name, "confidence": score, "tier": tier,
                                    "x1": x1, "y1": y1, "x2": x2, "y2": y2})
                except Exception:
                    pass
        else:
            faces = face_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
            )
            for (x, y, w, h) in faces:
                crop = gray[y:y+h, x:x+w]
                try:
                    face_roi       = _preprocess(crop)
                    label_id, dist = self.recognizer.predict(face_roi)
                    name, score, tier = self._classify(label_id, dist)
                    results.append({"name": name, "confidence": score, "tier": tier,
                                    "x1": x, "y1": y, "x2": x+w, "y2": y+h})
                except Exception:
                    pass

        return results

    def draw_results(self, frame: np.ndarray, results: list) -> np.ndarray:
        """Draw colored bounding boxes with name + confidence %."""
        COLOR_UNCERTAIN = (0, 165, 255)  # orange
        for r in results:
            tier  = r.get("tier", "unknown")
            color = COLOR_GREEN if tier == "known" else (COLOR_UNCERTAIN if tier == "uncertain" else COLOR_RED)
            cv2.rectangle(frame, (r["x1"], r["y1"]), (r["x2"], r["y2"]), color, FONT_THICKNESS)

            if tier == "known":
                label = f"{r['name']} {r['confidence']:.0%}"
            elif tier == "uncertain":
                label = f"~{r['name']}? {r['confidence']:.0%}"
            else:
                label = f"Unknown {r['confidence']:.0%}" if r["confidence"] > 0 else "Unknown"

            cv2.putText(frame, label, (r["x1"], r["y1"] - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, FONT_SCALE, color, FONT_THICKNESS)
        return frame
