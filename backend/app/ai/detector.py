"""Face detection and quality assessment using MediaPipe Tasks with MTCNN/OpenCV fallback."""

import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from app.config.settings import DEFAULT_DATA_DIR

# Ensure Matplotlib (imported transitively by MediaPipe) always has a writable config dir
_MPL_DIR = DEFAULT_DATA_DIR / ".mplconfig"
_MPL_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_MPL_DIR))

import cv2
import numpy as np

MODEL_DIR = DEFAULT_DATA_DIR / "models"
BLAZEFACE_MODEL_PATH = MODEL_DIR / "blaze_face_short_range.tflite"
BLAZEFACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_detector/"
    "blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
)


@dataclass
class DetectedFace:
    bbox: Tuple[int, int, int, int]  # (x1, y1, x2, y2)
    confidence: float
    crop_rgb: np.ndarray
    quality_score: float


def _ensure_blazeface_model() -> Optional[Path]:
    if BLAZEFACE_MODEL_PATH.exists() and BLAZEFACE_MODEL_PATH.stat().st_size > 10_000:
        return BLAZEFACE_MODEL_PATH
    try:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(BLAZEFACE_MODEL_URL, str(BLAZEFACE_MODEL_PATH))
        if BLAZEFACE_MODEL_PATH.exists() and BLAZEFACE_MODEL_PATH.stat().st_size > 10_000:
            return BLAZEFACE_MODEL_PATH
    except Exception:
        return None
    return None


def _compute_quality_score(crop_bgr: np.ndarray, det_conf: float) -> float:
    h, w = crop_bgr.shape[:2]
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    sharpness_norm = min(sharpness / 150.0, 1.0)
    size_norm = min(min(w, h) / 160.0, 1.0)
    score = 0.45 * min(det_conf, 1.0) + 0.35 * sharpness_norm + 0.20 * size_norm
    return round(float(max(0.0, min(1.0, score))), 4)


def _crop_with_margin(
    image_bgr: np.ndarray, x1: int, y1: int, x2: int, y2: int, margin_ratio: float = 0.18
) -> Tuple[Tuple[int, int, int, int], np.ndarray]:
    img_h, img_w = image_bgr.shape[:2]
    box_w = max(x2 - x1, 1)
    box_h = max(y2 - y1, 1)
    pad_w = int(box_w * margin_ratio)
    pad_h = int(box_h * margin_ratio)

    cx1 = max(0, x1 - pad_w)
    cy1 = max(0, y1 - pad_h)
    cx2 = min(img_w, x2 + pad_w)
    cy2 = min(img_h, y2 + pad_h)

    crop_bgr = image_bgr[cy1:cy2, cx1:cx2]
    crop_rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
    return (max(0, x1), max(0, y1), min(img_w, x2), min(img_h, y2)), crop_rgb


class FaceDetector:
    """Multi-face detector backed by MediaPipe FaceDetector, with MTCNN & Haar fallbacks."""

    def __init__(self, min_confidence: float = 0.55):
        self.min_confidence = min_confidence
        self.backend_name = "mediapipe_blazeface"
        self._mp_detector = None
        self._mtcnn = None
        self._haar = None
        self._init_detector()

    def _init_detector(self) -> None:
        model_path = _ensure_blazeface_model()
        if model_path is not None:
            try:
                import mediapipe as mp
                from mediapipe.tasks.python import BaseOptions, vision

                options = vision.FaceDetectorOptions(
                    base_options=BaseOptions(model_asset_path=str(model_path)),
                    min_detection_confidence=self.min_confidence,
                )
                self._mp_detector = vision.FaceDetector.create_from_options(options)
                self._mp_module = mp
                self.backend_name = "mediapipe_blazeface"
                return
            except Exception:
                self._mp_detector = None

        try:
            from facenet_pytorch import MTCNN

            self._mtcnn = MTCNN(keep_all=True, device="cpu", min_face_size=40)
            self.backend_name = "facenet_mtcnn"
            return
        except Exception:
            self._mtcnn = None

        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        self._haar = cv2.CascadeClassifier(cascade_path)
        self.backend_name = "opencv_haar"

    def detect(self, image_bgr: np.ndarray, min_face_size_px: int = 50) -> List[DetectedFace]:
        if image_bgr is None or image_bgr.size == 0:
            return []

        raw_boxes: List[Tuple[int, int, int, int, float]] = []

        if self._mp_detector is not None:
            image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            mp_image = self._mp_module.Image(
                image_format=self._mp_module.ImageFormat.SRGB, data=image_rgb
            )
            result = self._mp_detector.detect(mp_image)
            for det in result.detections or []:
                bbox = det.bounding_box
                x1 = int(bbox.origin_x)
                y1 = int(bbox.origin_y)
                x2 = int(bbox.origin_x + bbox.width)
                y2 = int(bbox.origin_y + bbox.height)
                conf = float(det.categories[0].score) if det.categories else 0.75
                raw_boxes.append((x1, y1, x2, y2, conf))
        elif self._mtcnn is not None:
            from PIL import Image

            image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            boxes, probs = self._mtcnn.detect(Image.fromarray(image_rgb))
            if boxes is not None:
                for box, prob in zip(boxes, probs):
                    if prob is None or prob < self.min_confidence:
                        continue
                    x1, y1, x2, y2 = [int(v) for v in box]
                    raw_boxes.append((x1, y1, x2, y2, float(prob)))
        elif self._haar is not None:
            gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
            rects = self._haar.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(min_face_size_px, min_face_size_px),
            )
            for x, y, w, h in rects:
                raw_boxes.append((int(x), int(y), int(x + w), int(y + h), 0.80))

        detected: List[DetectedFace] = []
        for x1, y1, x2, y2, conf in raw_boxes:
            if (x2 - x1) < min_face_size_px or (y2 - y1) < min_face_size_px:
                continue
            clamped_box, crop_rgb = _crop_with_margin(image_bgr, x1, y1, x2, y2)
            if crop_rgb.size == 0 or crop_rgb.shape[0] < 20 or crop_rgb.shape[1] < 20:
                continue
            crop_bgr = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2BGR)
            quality = _compute_quality_score(crop_bgr, conf)
            detected.append(
                DetectedFace(
                    bbox=clamped_box,
                    confidence=round(conf, 4),
                    crop_rgb=crop_rgb,
                    quality_score=quality,
                )
            )

        detected.sort(key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]), reverse=True)
        return detected
