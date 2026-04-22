"""
encode_faces_deepface.py -- Build DeepFace embedding database from student photos.

Usage:
    python scripts/train_faces.py          (auto-detects which engine to use)
    python ai/face_recognition/encode_faces_deepface.py  (direct)

Output:
    ai/face_recognition/deepface_embeddings.pkl  -- {name: [embedding, ...]}
"""

import os
import sys
import pickle
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from config.settings import STUDENTS_DIR, FACE_ENCODINGS_PATH
from database.queries import add_student, update_face_encoding, get_student_by_name

EMBEDDINGS_PATH = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "deepface_embeddings.pkl")
SUPPORTED_EXTS  = {".jpg", ".jpeg", ".png", ".bmp"}
MODEL_NAME      = "VGG-Face"

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)


def _blur_score(gray: np.ndarray) -> float:
    return cv2.Laplacian(gray, cv2.CV_64F).var()


def _get_embedding(face_bgr: np.ndarray, DeepFace) -> np.ndarray | None:
    """Get a VGG-Face embedding for a BGR face crop."""
    try:
        resized = cv2.resize(face_bgr, (224, 224))
        result  = DeepFace.represent(
            img_path          = resized,
            model_name        = MODEL_NAME,
            enforce_detection = False,
        )
        if result:
            return np.array(result[0]["embedding"])
    except Exception as e:
        print(f"  [x] Embedding error: {e}")
    return None


def encode_all_students_deepface(verbose: bool = True) -> bool:
    """
    Scan STUDENTS_DIR, generate DeepFace embeddings per student,
    save to deepface_embeddings.pkl.
    Returns True on success.
    """
    print("\n[DeepFace Trainer] Loading DeepFace model (first run downloads ~500MB)...")
    try:
        from deepface import DeepFace
    except ImportError:
        print("[DeepFace Trainer] deepface not installed! Run: pip install deepface")
        return False

    if not os.path.isdir(STUDENTS_DIR):
        print(f"[DeepFace Trainer] Students directory not found: {STUDENTS_DIR}")
        return False

    all_embeddings: dict[str, list[np.ndarray]] = {}

    for student_name in sorted(os.listdir(STUDENTS_DIR)):
        student_dir = os.path.join(STUDENTS_DIR, student_name)
        if not os.path.isdir(student_dir):
            continue

        emb_list = []
        for filename in os.listdir(student_dir):
            if os.path.splitext(filename)[1].lower() not in SUPPORTED_EXTS:
                continue
            img_path = os.path.join(student_dir, filename)
            img = cv2.imread(img_path)
            if img is None:
                continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            # Detect face in photo
            faces = face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))
            if len(faces) == 0:
                # No face detected — use whole image (for close-up photos)
                face_bgr = img
            else:
                x, y, w, h = faces[0]
                # Add 20% padding around detected face
                pad = int(max(w, h) * 0.2)
                x1 = max(0, x - pad); y1 = max(0, y - pad)
                x2 = min(img.shape[1], x + w + pad); y2 = min(img.shape[0], y + h + pad)
                face_bgr = img[y1:y2, x1:x2]

            blur = _blur_score(gray)
            if blur < 10:
                if verbose:
                    print(f"  [!] {student_name}/{filename} too blurry (score={blur:.1f}), skipping.")
                continue

            emb = _get_embedding(face_bgr, DeepFace)
            if emb is not None:
                emb_list.append(emb)
                if verbose:
                    print(f"  [+] {student_name}/{filename} encoded (blur={blur:.1f})")
            else:
                if verbose:
                    print(f"  [-] {student_name}/{filename} no embedding returned.")

        if not emb_list:
            print(f"[DeepFace Trainer] No valid embeddings for '{student_name}', skipping.")
            continue

        all_embeddings[student_name] = emb_list

        # Keep DB in sync
        existing = get_student_by_name(student_name)
        dummy_enc = np.zeros(128)
        if existing:
            update_face_encoding(existing["id"], dummy_enc)
        else:
            sid = add_student(student_name, photo_path=student_dir)
            update_face_encoding(sid, dummy_enc)

    if not all_embeddings:
        print("[DeepFace Trainer] No students trained!")
        return False

    os.makedirs(os.path.dirname(EMBEDDINGS_PATH), exist_ok=True)
    with open(EMBEDDINGS_PATH, "wb") as f:
        pickle.dump(all_embeddings, f)

    print(f"\n[DeepFace Trainer] Done! {len(all_embeddings)} student(s) trained.")
    print(f"  Saved to: {EMBEDDINGS_PATH}")
    return True


if __name__ == "__main__":
    encode_all_students_deepface()
