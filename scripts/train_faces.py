"""
train_faces.py -- Train the AI face recognition model.

This script now uses DeepFace (VGG-Face) for much higher accuracy (~96-99%).
Falls back to FisherFaces+CLAHE if DeepFace is unavailable.

Usage:
    python scripts/train_faces.py

Add photos first:
    data/students/<student_name>/photo1.jpg
    data/students/<student_name>/photo2.jpg  (more photos = better accuracy)
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db_init import init_db

if __name__ == "__main__":
    print("=" * 55)
    print("  Smart Attendance -- AI Face Training")
    print("=" * 55)

    init_db()

    # ── Try DeepFace first (much better accuracy) ──────────────────────────
    deepface_ok = False
    try:
        from ai.face_recognition.encode_faces_deepface import encode_all_students_deepface
        print("\n[Trainer] Using DeepFace / VGG-Face engine (recommended)")
        deepface_ok = encode_all_students_deepface(verbose=True)
    except Exception as e:
        print(f"\n[Trainer] DeepFace unavailable ({e}), using FisherFaces fallback.")

    # ── Fallback to FisherFaces ────────────────────────────────────────────
    if not deepface_ok:
        from ai.face_recognition.encode_faces import encode_all_students
        print("\n[Trainer] Using FisherFaces+CLAHE engine")
        encodings = encode_all_students(verbose=True)
        deepface_ok = bool(encodings)

    print("\n" + "=" * 55)
    if deepface_ok:
        print("  [+]  Training complete!")
        print("  Run 'python run.py' to start the system.")
    else:
        print("  [x]  No faces were encoded.")
        print("  Make sure you placed photos in data/students/<name>/")
    print("=" * 55)
