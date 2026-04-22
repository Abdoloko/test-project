"""
recognize_deepface.py -- Face recognition using DeepFace (ArcFace/VGG-Face).
Replaces FisherFaces with a modern deep-learning based approach.

Accuracy comparison:
  FisherFaces (old) : ~60-70%  (2011 algorithm)
  VGG-Face (new)    : ~96-98%  (deep neural net)
  ArcFace  (new)    : ~99.5%   (production-grade)
"""

import os
import sys
import pickle
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from config.settings import FACE_ENCODINGS_PATH
from config.constants import COLOR_GREEN, COLOR_RED, FONT_SCALE, FONT_THICKNESS

# ── Model config ──────────────────────────────────────────────────────────────
MODEL_NAME   = "VGG-Face"   # Fallback - downloads once (~500MB). Change to "ArcFace" if preferred.
METRIC       = "cosine"
EMBEDDINGS_PATH = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "deepface_embeddings.pkl")

# ── Confidence tiers ──────────────────────────────────────────────────────────
TIER_KNOWN      = 0.55    # cosine similarity > this → Known (green)
TIER_UNCERTAIN  = 0.40    # cosine similarity > this → Uncertain (orange)

# ── CLAHE for extra preprocessing ─────────────────────────────────────────────
_clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

_df_available = False
try:
    from deepface import DeepFace
    _df_available = True
except ImportError:
    print("[DeepFace] DeepFace not installed - falling back to FisherFaces")


def _preprocess_face_bgr(bgr_crop: np.ndarray) -> np.ndarray:
    """Prepare a BGR face crop for embedding: denoise + ensure size."""
    # Sharpen slightly
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    sharpened = cv2.filter2D(bgr_crop, -1, kernel)
    # Resize to VGG-Face input
    resized = cv2.resize(sharpened, (224, 224))
    return resized


def _blur_score(gray: np.ndarray) -> float:
    """Laplacian blur detection — low score = blurry image."""
    return cv2.Laplacian(gray, cv2.CV_64F).var()


def get_embedding(face_bgr: np.ndarray) -> np.ndarray | None:
    """Run DeepFace to get a 4096-dim embedding vector (VGG-Face)."""
    if not _df_available:
        return None
    try:
        result = DeepFace.represent(
            img_path    = face_bgr,
            model_name  = MODEL_NAME,
            enforce_detection = False,
        )
        if result:
            return np.array(result[0]["embedding"])
    except Exception as e:
        print(f"[DeepFace] Embedding error: {e}")
    return None


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors (0-1, higher = more similar)."""
    denom = (np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


class DeepFaceRecognizer:
    """
    Drop-in replacement for FaceRecognizer using DeepFace embeddings.
    Maintains the same public API:  recognize_faces(), draw_results(), reload_encodings()
    """

    def __init__(self):
        self.embeddings: dict[str, list[np.ndarray]] = {}  # name -> list of embeddings
        self._loaded = False
        self.tier_known     = TIER_KNOWN
        self.tier_uncertain = TIER_UNCERTAIN

    def set_thresholds(self, known: float = None, uncertain: float = None):
        if known is not None:
            self.tier_known = max(0.0, min(1.0, known))
        if uncertain is not None:
            self.tier_uncertain = max(0.0, min(1.0, uncertain))

    def reload_encodings(self):
        """Load pre-computed DeepFace embeddings from disk."""
        if not os.path.exists(EMBEDDINGS_PATH):
            print("[DeepFace] No embeddings file found. Run scripts/train_faces.py first.")
            self._loaded = True
            return
        with open(EMBEDDINGS_PATH, "rb") as f:
            self.embeddings = pickle.load(f)
        self._loaded = True
        print(f"[DeepFace] Loaded embeddings for {len(self.embeddings)} student(s).")

    def _ensure_loaded(self):
        if not self._loaded:
            self.reload_encodings()

    def _match(self, query_emb: np.ndarray) -> tuple[str, float, str]:
        """Find best matching student via cosine similarity."""
        best_name  = "Unknown"
        best_score = 0.0

        for name, emb_list in self.embeddings.items():
            for stored_emb in emb_list:
                sim = cosine_similarity(query_emb, stored_emb)
                if sim > best_score:
                    best_score = sim
                    best_name  = name

        score = round(best_score, 3)
        if score >= self.tier_known:
            return best_name, score, "known"
        elif score >= self.tier_uncertain:
            return best_name, score, "uncertain"
        else:
            return "Unknown", score, "unknown"

    def recognize_faces(self, frame: np.ndarray, person_boxes: list = None) -> list:
        """Main recognition loop — same interface as FaceRecognizer."""
        self._ensure_loaded()
        if not _df_available or not self.embeddings:
            return []

        gray    = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        results = []

        boxes = person_boxes if person_boxes else []
        if not boxes:
            detections = face_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
            )
            for (x, y, w, h) in detections:
                boxes.append({"x1": x, "y1": y, "x2": x+w, "y2": y+h})

        for b in boxes:
            x1, y1, x2, y2 = b["x1"], b["y1"], b["x2"], b["y2"]
            if (x2 - x1) < 32 or (y2 - y1) < 32:
                continue

            face_bgr = frame[y1:y2, x1:x2]
            blur = _blur_score(gray[y1:y2, x1:x2])
            if blur < 15:
                # Image too blurry — skip to avoid false positives
                results.append({"name": "~blurry~", "confidence": 0.0,
                                "tier": "unknown", "x1": x1, "y1": y1, "x2": x2, "y2": y2})
                continue

            face_bgr = _preprocess_face_bgr(face_bgr)
            emb = get_embedding(face_bgr)
            if emb is None:
                continue

            name, score, tier = self._match(emb)
            results.append({"name": name, "confidence": score, "tier": tier,
                            "x1": x1, "y1": y1, "x2": x2, "y2": y2})

        return results

    def draw_results(self, frame: np.ndarray, results: list) -> np.ndarray:
        COLOR_UNCERTAIN = (0, 165, 255)
        for r in results:
            tier  = r.get("tier", "unknown")
            color = COLOR_GREEN if tier == "known" else (COLOR_UNCERTAIN if tier == "uncertain" else COLOR_RED)
            cv2.rectangle(frame, (r["x1"], r["y1"]), (r["x2"], r["y2"]), color, FONT_THICKNESS)

            name = r["name"]
            conf = r["confidence"]
            if tier == "known":
                label = f"{name} {conf:.0%}"
            elif tier == "uncertain":
                label = f"~{name}? {conf:.0%}"
            elif name == "~blurry~":
                label = "Blurry - move closer"
            else:
                label = f"Unknown {conf:.0%}" if conf > 0 else "Unknown"

            cv2.putText(frame, label, (r["x1"], r["y1"] - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, FONT_SCALE, color, FONT_THICKNESS)
        return frame
