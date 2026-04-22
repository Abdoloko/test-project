"""
qr_reader.py -- QR code scanning and verification module.
Uses pyzbar for fast QR reading. Falls back to OpenCV QRCodeDetector.
"""

import cv2
import numpy as np
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from config.constants import COLOR_YELLOW, FONT_SCALE, FONT_THICKNESS

try:
    from pyzbar import pyzbar
    PYZBAR_AVAILABLE = True
except ImportError:
    PYZBAR_AVAILABLE = False
    print("[QR] pyzbar not installed, using OpenCV fallback.")


class QRReader:
    """
    Reads QR codes from BGR frames.
    Returns the decoded text payload (expected: student ID / QR code value).
    """

    def __init__(self):
        self._cv_detector = cv2.QRCodeDetector()

    def scan(self, frame: np.ndarray) -> list[dict]:
        """
        Scan frame for QR codes.

        Returns:
            List of dicts: [{data, x1, y1, x2, y2}]
        """
        if PYZBAR_AVAILABLE:
            return self._scan_pyzbar(frame)
        return self._scan_opencv(frame)

    def _scan_pyzbar(self, frame: np.ndarray) -> list[dict]:
        # ONLY scan QR codes. Prevents PDF417 assertion crash on Windows!
        codes = pyzbar.decode(frame, symbols=[pyzbar.ZBarSymbol.QRCODE])
        results = []
        for code in codes:
            data   = code.data.decode("utf-8").strip()
            points = code.polygon
            if points:
                xs = [p.x for p in points]
                ys = [p.y for p in points]
                results.append({
                    "data": data,
                    "x1":   min(xs), "y1": min(ys),
                    "x2":   max(xs), "y2": max(ys),
                })
        return results

    def _scan_opencv(self, frame: np.ndarray) -> list[dict]:
        data, bbox, _ = self._cv_detector.detectAndDecode(frame)
        if data and bbox is not None:
            pts = bbox[0].astype(int)
            xs  = pts[:, 0]
            ys  = pts[:, 1]
            return [{
                "data": data.strip(),
                "x1": int(min(xs)), "y1": int(min(ys)),
                "x2": int(max(xs)), "y2": int(max(ys)),
            }]
        return []

    def get_first_code(self, frame: np.ndarray) -> str | None:
        """Convenience method -- return the first QR code data string found."""
        results = self.scan(frame)
        if results:
            return results[0]["data"]
        return None

    def draw_qr_boxes(self, frame: np.ndarray, results: list[dict]) -> np.ndarray:
        """Draw yellow rectangles around detected QR codes."""
        for r in results:
            cv2.rectangle(frame, (r["x1"], r["y1"]), (r["x2"], r["y2"]),
                          COLOR_YELLOW, FONT_THICKNESS)
            cv2.putText(frame, f"QR: {r['data'][:20]}", (r["x1"], r["y1"] - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, FONT_SCALE, COLOR_YELLOW, FONT_THICKNESS)
        return frame

