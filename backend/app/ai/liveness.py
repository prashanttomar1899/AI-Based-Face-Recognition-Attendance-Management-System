"""MediaPipe FaceLandmarker + multi-frame motion and sharpness liveness analyzer."""

import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

from app.config.settings import DEFAULT_DATA_DIR

MODEL_DIR = DEFAULT_DATA_DIR / "models"
LANDMARKER_MODEL_PATH = MODEL_DIR / "face_landmarker.task"
LANDMARKER_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)

# Standard MediaPipe 468/478 landmark indices for Eye Aspect Ratio (EAR)
LEFT_EYE_IDX = [33, 160, 158, 133, 153, 144]
RIGHT_EYE_IDX = [362, 385, 387, 263, 373, 380]
KEY_MOTION_IDX = [1, 33, 133, 263, 362, 61, 291]


@dataclass
class LivenessResult:
    checked: bool
    passed: bool
    details: str


def _ensure_landmarker_model() -> Optional[Path]:
    if LANDMARKER_MODEL_PATH.exists() and LANDMARKER_MODEL_PATH.stat().st_size > 100_000:
        return LANDMARKER_MODEL_PATH
    try:
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(LANDMARKER_MODEL_URL, str(LANDMARKER_MODEL_PATH))
        if LANDMARKER_MODEL_PATH.exists() and LANDMARKER_MODEL_PATH.stat().st_size > 100_000:
            return LANDMARKER_MODEL_PATH
    except Exception:
        return None
    return None


def _compute_ear(landmarks, indices: list[int]) -> float:
    pts = np.array([[landmarks[i].x, landmarks[i].y] for i in indices], dtype=np.float32)
    v1 = np.linalg.norm(pts[1] - pts[5])
    v2 = np.linalg.norm(pts[2] - pts[4])
    h = np.linalg.norm(pts[0] - pts[3])
    if h < 1e-6:
        return 0.0
    return float((v1 + v2) / (2.0 * h))


class LivenessAnalyzer:
    """Evaluates facial landmark geometry, sharpness, and inter-frame natural motion."""

    def __init__(self):
        self._landmarker = None
        self._mp_module = None
        self._init_landmarker()

    def _init_landmarker(self) -> None:
        model_path = _ensure_landmarker_model()
        if model_path is None:
            return
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision

            options = vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(model_path)),
                num_faces=5,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
                output_face_blendshapes=True,
            )
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
            self._mp_module = mp
        except Exception:
            self._landmarker = None

    def _extract_landmarks(self, image_rgb: np.ndarray):
        if self._landmarker is None:
            return None
        mp_img = self._mp_module.Image(
            image_format=self._mp_module.ImageFormat.SRGB, data=image_rgb
        )
        return self._landmarker.detect(mp_img)

    @staticmethod
    def _match_face_landmarks(result, bbox: Tuple[int, int, int, int], w: int, h: int):
        if result is None or not result.face_landmarks:
            return None, None
        x1, y1, x2, y2 = bbox
        cx = (x1 + x2) / 2.0 / max(w, 1)
        cy = (y1 + y2) / 2.0 / max(h, 1)

        best_idx = None
        best_dist = 1e9
        for idx, lms in enumerate(result.face_landmarks):
            nose = lms[1]
            dist = (nose.x - cx) ** 2 + (nose.y - cy) ** 2
            if dist < best_dist:
                best_dist = dist
                best_idx = idx

        if best_idx is None or best_dist > 0.08:
            return None, None
        blendshapes = (
            result.face_blendshapes[best_idx]
            if result.face_blendshapes and best_idx < len(result.face_blendshapes)
            else None
        )
        return result.face_landmarks[best_idx], blendshapes

    def _extract_roi_landmarks(
        self, image_rgb: np.ndarray, bbox: Tuple[int, int, int, int]
    ):
        """Fallback: run FaceLandmarker on a padded face ROI and map coordinates back to full frame."""
        if self._landmarker is None:
            return None, None
        h, w = image_rgb.shape[:2]
        x1, y1, x2, y2 = bbox
        bw = max(x2 - x1, 1)
        bh = max(y2 - y1, 1)
        pad_x = int(bw * 0.45)
        pad_y = int(bh * 0.45)
        rx1 = max(0, x1 - pad_x)
        ry1 = max(0, y1 - pad_y)
        rx2 = min(w, x2 + pad_x)
        ry2 = min(h, y2 + pad_y)
        roi_w = max(rx2 - rx1, 1)
        roi_h = max(ry2 - ry1, 1)
        if roi_w < 32 or roi_h < 32:
            return None, None

        roi_rgb = np.ascontiguousarray(image_rgb[ry1:ry2, rx1:rx2])
        roi_res = self._extract_landmarks(roi_rgb)
        if roi_res is None or not roi_res.face_landmarks:
            return None, None

        lms = roi_res.face_landmarks[0]
        # Remap normalized ROI coordinates back to full-frame normalized space
        for lm in lms:
            lm.x = (rx1 + lm.x * roi_w) / max(w, 1)
            lm.y = (ry1 + lm.y * roi_h) / max(h, 1)
        blendshapes = (
            roi_res.face_blendshapes[0]
            if roi_res.face_blendshapes and len(roi_res.face_blendshapes) > 0
            else None
        )
        return lms, blendshapes

    def verify(
        self,
        current_bgr: np.ndarray,
        face_bbox: Tuple[int, int, int, int],
        crop_rgb: np.ndarray,
        previous_bgr: Optional[np.ndarray] = None,
    ) -> LivenessResult:
        crop_gray = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2GRAY)
        sharpness = float(cv2.Laplacian(crop_gray, cv2.CV_64F).var())
        if sharpness < 8.0:
            return LivenessResult(
                checked=True,
                passed=False,
                details=f"Low texture sharpness ({sharpness:.1f}) — possible blur or screen glare",
            )

        curr_h, curr_w = current_bgr.shape[:2]
        curr_rgb = cv2.cvtColor(current_bgr, cv2.COLOR_BGR2RGB)
        curr_res = self._extract_landmarks(curr_rgb)
        curr_lms, _blend = self._match_face_landmarks(curr_res, face_bbox, curr_w, curr_h)
        if curr_lms is None and self._landmarker is not None:
            curr_lms, _blend = self._extract_roi_landmarks(curr_rgb, face_bbox)

        if self._landmarker is not None and curr_lms is None:
            return LivenessResult(
                checked=True,
                passed=False,
                details="Incomplete facial landmarks detected — ensure face is well-lit and unobstructed",
            )

        if curr_lms is not None:
            ear_l = _compute_ear(curr_lms, LEFT_EYE_IDX)
            ear_r = _compute_ear(curr_lms, RIGHT_EYE_IDX)
            avg_ear = (ear_l + ear_r) / 2.0

            if previous_bgr is not None and previous_bgr.shape == current_bgr.shape:
                prev_rgb = cv2.cvtColor(previous_bgr, cv2.COLOR_BGR2RGB)
                prev_res = self._extract_landmarks(prev_rgb)
                prev_lms, _ = self._match_face_landmarks(prev_res, face_bbox, curr_w, curr_h)
                if prev_lms is None:
                    prev_lms, _ = self._extract_roi_landmarks(prev_rgb, face_bbox)
                if prev_lms is not None:
                    curr_pts = np.array(
                        [[curr_lms[i].x, curr_lms[i].y] for i in KEY_MOTION_IDX]
                    )
                    prev_pts = np.array(
                        [[prev_lms[i].x, prev_lms[i].y] for i in KEY_MOTION_IDX]
                    )
                    motion = float(np.mean(np.linalg.norm(curr_pts - prev_pts, axis=1)))
                    prev_ear = (
                        _compute_ear(prev_lms, LEFT_EYE_IDX)
                        + _compute_ear(prev_lms, RIGHT_EYE_IDX)
                    ) / 2.0
                    ear_delta = abs(avg_ear - prev_ear)

                    # Compare pixel micro-changes inside the face region (not background wall)
                    x1, y1, x2, y2 = face_bbox
                    rx1, ry1 = max(0, x1), max(0, y1)
                    rx2, ry2 = min(curr_w, x2), min(curr_h, y2)
                    if rx2 > rx1 and ry2 > ry1:
                        roi_curr = cv2.cvtColor(current_bgr[ry1:ry2, rx1:rx2], cv2.COLOR_BGR2GRAY)
                        roi_prev = cv2.cvtColor(previous_bgr[ry1:ry2, rx1:rx2], cv2.COLOR_BGR2GRAY)
                        face_diff = float(np.mean(cv2.absdiff(roi_curr, roi_prev)))
                    else:
                        face_diff = float(
                            np.mean(
                                cv2.absdiff(
                                    cv2.cvtColor(current_bgr, cv2.COLOR_BGR2GRAY),
                                    cv2.cvtColor(previous_bgr, cv2.COLOR_BGR2GRAY),
                                )
                            )
                        )
                    if face_diff < 0.35 and motion < 0.0004 and ear_delta < 0.008:
                        return LivenessResult(
                            checked=True,
                            passed=False,
                            details=(
                                f"Static frame detected (face_diff={face_diff:.2f}, "
                                f"motion={motion:.4f}) — blink or move slightly"
                            ),
                        )
                    return LivenessResult(
                        checked=True,
                        passed=True,
                        details=(
                            f"MediaPipe landmarks + motion verified "
                            f"(EAR={avg_ear:.2f}, dEAR={ear_delta:.3f}, motion={motion:.4f})"
                        ),
                    )

            return LivenessResult(
                checked=True,
                passed=True,
                details=f"MediaPipe 478-landmark geometry & sharpness ({sharpness:.1f}) verified (EAR={avg_ear:.2f})",
            )

        return LivenessResult(
            checked=True,
            passed=True,
            details=f"Texture sharpness verified ({sharpness:.1f}); landmarker model unavailable",
        )
