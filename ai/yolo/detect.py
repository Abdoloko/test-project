"""
detect.py -- Person detection module.
Uses Ultralytics YOLOv8 if available, or gracefully falls back to OpenCV HOG detector mechanism 
if deep learning libraries are too heavy to download.
"""

import cv2
import numpy as np
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from config.settings import YOLO_MODEL_PATH, YOLO_CONFIDENCE
from config.constants import YOLO_PERSON_CLASS, COLOR_GREEN, FONT_SCALE, FONT_THICKNESS

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False
    print("[YOLO] ultralytics not installed. Falling back to OpenCV HOG Person Detector.")


class PersonDetector:
    def __init__(self, model_path: str = None, confidence: float = None):
        self.model_path  = model_path or YOLO_MODEL_PATH
        self.confidence  = confidence or YOLO_CONFIDENCE
        self._model      = None          
        self._hog        = None

    def _load_model(self):
        if YOLO_AVAILABLE:
            if self._model is None:
                if os.path.exists(self.model_path):
                    self._model = YOLO(self.model_path)
                else:
                    self._model = YOLO("yolov8n.pt") 
        else:
            if self._hog is None:
                self._hog = cv2.HOGDescriptor()
                self._hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def detect_persons(self, frame: np.ndarray) -> list[dict]:
        self._load_model()
        persons = []

        if YOLO_AVAILABLE and self._model is not None:
            small = cv2.resize(frame, (640, 480))
            results = self._model(small, conf=self.confidence, classes=[YOLO_PERSON_CLASS], verbose=False)[0]

            h_orig, w_orig = frame.shape[:2]
            h_small, w_small = small.shape[:2]
            x_scale = w_orig / w_small
            y_scale = h_orig / h_small

            for box in results.boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                persons.append({
                    "x1": int(x1 * x_scale), "y1": int(y1 * y_scale),
                    "x2": int(x2 * x_scale), "y2": int(y2 * y_scale),
                    "confidence": round(conf, 3),
                })
        elif self._hog is not None:
            # Fallback HOG detection
            small = cv2.resize(frame, (640, 480))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            boxes, weights = self._hog.detectMultiScale(gray, winStride=(8,8))
            
            h_orig, w_orig = frame.shape[:2]
            x_scale = w_orig / 640.0
            y_scale = h_orig / 480.0

            for i, (x, y, w, h) in enumerate(boxes):
                conf = weights[i] if type(weights[i]) in (float, np.float32, np.float64) else weights[i][0]
                if conf > 0.1: # lower confidence for HOG
                    persons.append({
                        "x1": int(x * x_scale), "y1": int(y * y_scale),
                        "x2": int((x + w) * x_scale), "y2": int((y + h) * y_scale),
                        "confidence": round(float(conf), 3),
                    })

        return persons

    def draw_detections(self, frame: np.ndarray, persons: list[dict]) -> np.ndarray:
        for p in persons:
            cv2.rectangle(frame, (p["x1"], p["y1"]), (p["x2"], p["y2"]), COLOR_GREEN, FONT_THICKNESS)
            label = f"Person"
            cv2.putText(frame, label, (p["x1"], p["y1"] - 8), cv2.FONT_HERSHEY_SIMPLEX, FONT_SCALE, COLOR_GREEN, FONT_THICKNESS)
        return frame
