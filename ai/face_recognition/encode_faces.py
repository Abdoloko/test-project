"""
encode_faces.py -- Encode student faces using OpenCV FisherFaces.
FisherFaces (Linear Discriminant Analysis) maximizes class separation,
giving significantly better accuracy than LBPH when multiple people exist.
"""

import os
import sys
import pickle
import numpy as np
import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from config.settings import STUDENTS_DIR, FACE_ENCODINGS_PATH
from database.queries import add_student, update_face_encoding, get_student_by_name

FISHER_MODEL_PATH  = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "fisher_model.yml")
LABEL_MAP_PATH     = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "fisher_labels.pkl")
# Also keep LBPH path name for backward compat
LBPH_MODEL_PATH    = os.path.join(os.path.dirname(FACE_ENCODINGS_PATH), "lbph_model.yml")

FACE_SIZE          = (100, 100)   # all faces resized to this before training
SUPPORTED_EXTS     = {".jpg", ".jpeg", ".png", ".bmp"}

# MUST match recognize.py CLAHE settings — identical preprocessing = better accuracy
_clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

def _preprocess(gray_crop) -> np.ndarray:
    """CLAHE preprocessing — must be identical to recognize.py for correct matching."""
    resized  = cv2.resize(gray_crop, FACE_SIZE)
    enhanced = _clahe.apply(resized)
    blurred  = cv2.GaussianBlur(enhanced, (3, 3), 0)
    return blurred




def encode_all_students(verbose: bool = True) -> dict:
    all_encodings: dict[str, list] = {}

    if not os.path.isdir(STUDENTS_DIR):
        print(f"[FaceEncode] Students directory not found: {STUDENTS_DIR}")
        return {}

    faces_list = []
    ids_list   = []
    label_dict = {}   # int_id -> student_name
    current_id = 0

    for student_name in sorted(os.listdir(STUDENTS_DIR)):
        student_dir = os.path.join(STUDENTS_DIR, student_name)
        if not os.path.isdir(student_dir):
            continue

        valid_photos = 0
        for filename in os.listdir(student_dir):
            if os.path.splitext(filename)[1].lower() not in SUPPORTED_EXTS:
                continue
            img_path = os.path.join(student_dir, filename)
            try:
                img  = cv2.imread(img_path)
                if img is None:
                    continue
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))
                for (x, y, w, h) in faces:
                    face_roi = _preprocess(gray[y:y+h, x:x+w])
                    faces_list.append(face_roi)
                    ids_list.append(current_id)
                    valid_photos += 1
                    if verbose:
                        print(f"  [[+]] {student_name}/{filename} encoded.")
                    break   # 1 face per photo
            except Exception as e:
                print(f"  [[x]] Error: {img_path}: {e}")

        if valid_photos == 0:
            if verbose:
                print(f"[FaceEncode] No valid face for '{student_name}', skipping.")
            continue

        label_dict[current_id] = student_name
        current_id += 1

        # DB record
        dummy_enc = np.zeros(128)
        existing  = get_student_by_name(student_name)
        if existing:
            update_face_encoding(existing["id"], dummy_enc)
        else:
            sid = add_student(student_name, photo_path=student_dir)
            update_face_encoding(sid, dummy_enc)

        all_encodings[student_name] = dummy_enc

    if len(label_dict) < 2:
        print("\n[FaceEncode] ⚠  Need at least 2 students for FisherFaces. Using LBPH instead.")
        # Fallback to LBPH when only 1 student
        recognizer = cv2.face.LBPHFaceRecognizer_create()
        if faces_list:
            recognizer.train(faces_list, np.array(ids_list))
            recognizer.save(LBPH_MODEL_PATH)
            # write empty fisher model marker
            with open(FISHER_MODEL_PATH + ".skip", "w") as f:
                f.write("lbph_fallback")
    elif faces_list:
        # ── FisherFace training ──────────────────────────────────────────────
        recognizer = cv2.face.FisherFaceRecognizer_create()
        recognizer.train(faces_list, np.array(ids_list))
        os.makedirs(os.path.dirname(FISHER_MODEL_PATH), exist_ok=True)
        recognizer.save(FISHER_MODEL_PATH)
        # Remove fallback marker if it exists
        if os.path.exists(FISHER_MODEL_PATH + ".skip"):
            os.remove(FISHER_MODEL_PATH + ".skip")

    if faces_list:
        with open(LABEL_MAP_PATH, "wb") as f:
            pickle.dump(label_dict, f)
        with open(FACE_ENCODINGS_PATH, "wb") as ff:
            pickle.dump(all_encodings, ff)
        print(f"\n[FaceEncode] Done. {len(label_dict)} student(s) trained -> {FISHER_MODEL_PATH}")

    return all_encodings


if __name__ == "__main__":
    encode_all_students()
