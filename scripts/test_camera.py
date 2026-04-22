"""
test_camera.py -- Test webcam capture and display a live preview window.
Press 'q' to quit.

Usage:
    python scripts/test_camera.py [camera_id]
"""

import sys
import os
import cv2
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import CAMERA_ID, FRAME_WIDTH, FRAME_HEIGHT


def test_camera(cam_id: int = None):
    cam_id = cam_id if cam_id is not None else CAMERA_ID
    print(f"[TestCamera] Opening camera {cam_id} -- press 'q' to quit")

    cap = cv2.VideoCapture(cam_id)
    if not cap.isOpened():
        print(f"[TestCamera] [x]  Cannot open camera {cam_id}")
        return False

    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)

    fps_counter = 0
    fps_display = 0.0
    t0 = time.time()

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[TestCamera] Frame read failed.")
            break

        fps_counter += 1
        elapsed = time.time() - t0
        if elapsed >= 1.0:
            fps_display = fps_counter / elapsed
            fps_counter = 0
            t0 = time.time()

        # Overlay info
        cv2.putText(frame, f"Camera {cam_id}  |  {fps_display:.1f} FPS",
                    (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 180), 2)
        cv2.putText(frame, f"{FRAME_WIDTH}x{FRAME_HEIGHT}  |  Press Q to quit",
                    (10, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (180, 180, 180), 1)

        cv2.imshow(f"Smart Attendance -- Camera {cam_id}", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    print("[TestCamera] Camera test complete.")
    return True


if __name__ == "__main__":
    cam = int(sys.argv[1]) if len(sys.argv) > 1 else None
    test_camera(cam)

