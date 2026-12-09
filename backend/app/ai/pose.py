"""Head-pose estimation for guided 5-direction face registration using MediaPipe FaceLandmarker."""

import math
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np

from app.ai.liveness import _ensure_landmarker_model

VALID_DIRECTIONS = ("FRONT", "UP", "DOWN", "LEFT", "RIGHT")

DIRECTION_PROMPTS = {
    "FRONT": "Look straight at the camera.",
    "UP": "Move your face slightly upward.",
    "DOWN": "Move your face slightly downward.",
    "LEFT": "Turn your face to your left.",
    "RIGHT": "Turn your face to your right.",
}


@dataclass
class PoseEstimationResult:
    pose_matched: bool
    detected_direction: str
    target_direction: str
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    status: str  # "ready", "wrong_pose", "no_landmarks"
    message: str


class HeadPoseEstimator:
    """Computes 3D head orientation (yaw, pitch, roll) from MediaPipe FaceLandmarker."""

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
                num_faces=2,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
                output_facial_transformation_matrixes=True,
            )
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
            self._mp_module = mp
        except Exception:
            self._landmarker = None

    @staticmethod
    def _angles_from_matrix(mat: np.ndarray) -> Tuple[float, float, float]:
        """Extract yaw, pitch, roll (degrees) from MediaPipe 4x4 facial transformation matrix."""
        r = mat[:3, :3]
        nx, ny, nz = float(r[0, 2]), float(r[1, 2]), float(r[2, 2])
        yaw_deg = math.degrees(math.atan2(nx, max(nz, 1e-6)))
        pitch_deg = math.degrees(math.atan2(ny, math.sqrt(nx * nx + nz * nz)))
        roll_deg = math.degrees(math.atan2(float(r[1, 0]), float(r[0, 0])))
        return round(yaw_deg, 2), round(pitch_deg, 2), round(roll_deg, 2)

    @staticmethod
    def _angles_from_landmarks_fallback(landmarks) -> Tuple[float, float, float]:
        """Geometric fallback if transformation matrix is unavailable."""
        eye_mid_x = (landmarks[33].x + landmarks[263].x) / 2.0
        eye_mid_y = (landmarks[33].y + landmarks[263].y) / 2.0
        face_w = max(abs(landmarks[454].x - landmarks[234].x), 1e-5)
        face_h = max(abs(landmarks[152].y - landmarks[10].y), 1e-5)

        yaw_ratio = (landmarks[1].x - eye_mid_x) / face_w
        pitch_ratio = (landmarks[1].y - eye_mid_y) / face_h - 0.225

        yaw_deg = yaw_ratio * 110.0
        pitch_deg = -pitch_ratio * 140.0
        dx = landmarks[263].x - landmarks[33].x
        dy = landmarks[263].y - landmarks[33].y
        roll_deg = math.degrees(math.atan2(dy, dx))
        return round(yaw_deg, 2), round(pitch_deg, 2), round(roll_deg, 2)

    @staticmethod
    def classify_direction(yaw_deg: float, pitch_deg: float) -> str:
        """Classify yaw/pitch into one of the 5 mutually-exclusive registration poses."""
        if abs(yaw_deg) <= 10.0 and -7.2 <= pitch_deg <= 6.5:
            return "FRONT"
        if yaw_deg >= 10.5 and abs(pitch_deg) <= 16.0:
            return "LEFT"
        if yaw_deg <= -10.5 and abs(pitch_deg) <= 16.0:
            return "RIGHT"
        if pitch_deg > 6.5 and abs(yaw_deg) <= 18.0:
            return "UP"
        if pitch_deg < -7.2 and abs(yaw_deg) <= 18.0:
            return "DOWN"
        return "OFF_AXIS"

    @staticmethod
    def _correction_message(target: str, yaw_deg: float, pitch_deg: float) -> str:
        if target == "FRONT":
            if yaw_deg > 10.0:
                return "Turn slightly right to look straight at the camera."
            if yaw_deg < -10.0:
                return "Turn slightly left to look straight at the camera."
            if pitch_deg > 6.5:
                return "Lower your chin slightly and look straight at the camera."
            if pitch_deg < -7.2:
                return "Raise your chin slightly and look straight at the camera."
            return "Look straight at the camera."

        if target == "UP":
            if abs(yaw_deg) > 18.0:
                return "Center your face horizontally, then tilt slightly upward."
            return "Move your face slightly upward."

        if target == "DOWN":
            if abs(yaw_deg) > 18.0:
                return "Center your face horizontally, then tilt slightly downward."
            return "Move your face slightly downward."

        if target == "LEFT":
            if yaw_deg <= 0:
                return "Wrong side — turn your face to your left."
            if abs(pitch_deg) > 16.0:
                return "Keep your head level and turn your face to your left."
            return "Turn your face a little more to your left."

        if target == "RIGHT":
            if yaw_deg >= 0:
                return "Wrong side — turn your face to your right."
            if abs(pitch_deg) > 16.0:
                return "Keep your head level and turn your face to your right."
            return "Turn your face a little more to your right."

        return DIRECTION_PROMPTS.get(target, "Align your face with the guide.")

    def evaluate_pose(
        self,
        image_bgr: np.ndarray,
        target_direction: str,
        face_bbox: Optional[Tuple[int, int, int, int]] = None,
    ) -> PoseEstimationResult:
        target = target_direction.strip().upper()
        if target not in VALID_DIRECTIONS:
            raise ValueError(f"Invalid target direction '{target_direction}'. Expected one of {VALID_DIRECTIONS}.")

        if self._landmarker is None:
            return PoseEstimationResult(
                pose_matched=False,
                detected_direction="UNKNOWN",
                target_direction=target,
                yaw_deg=0.0,
                pitch_deg=0.0,
                roll_deg=0.0,
                status="no_landmarks",
                message="Facial landmark model unavailable for pose estimation.",
            )

        h, w = image_bgr.shape[:2]
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        mp_img = self._mp_module.Image(
            image_format=self._mp_module.ImageFormat.SRGB, data=rgb
        )
        res = self._landmarker.detect(mp_img)
        if not res.face_landmarks:
            return PoseEstimationResult(
                pose_matched=False,
                detected_direction="UNKNOWN",
                target_direction=target,
                yaw_deg=0.0,
                pitch_deg=0.0,
                roll_deg=0.0,
                status="no_landmarks",
                message="Could not detect facial landmarks. Improve lighting and face the camera.",
            )

        best_idx = 0
        if face_bbox is not None and len(res.face_landmarks) > 1:
            x1, y1, x2, y2 = face_bbox
            cx = (x1 + x2) / 2.0 / max(w, 1)
            cy = (y1 + y2) / 2.0 / max(h, 1)
            best_dist = 1e9
            for idx, lms in enumerate(res.face_landmarks):
                nose = lms[1]
                dist = (nose.x - cx) ** 2 + (nose.y - cy) ** 2
                if dist < best_dist:
                    best_dist = dist
                    best_idx = idx

        lms = res.face_landmarks[best_idx]
        if (
            res.facial_transformation_matrixes
            and best_idx < len(res.facial_transformation_matrixes)
        ):
            mat = np.asarray(res.facial_transformation_matrixes[best_idx], dtype=np.float32)
            yaw_deg, pitch_deg, roll_deg = self._angles_from_matrix(mat)
        else:
            yaw_deg, pitch_deg, roll_deg = self._angles_from_landmarks_fallback(lms)

        detected = self.classify_direction(yaw_deg, pitch_deg)
        matched = detected == target

        if matched:
            msg = "Perfect! Hold steady — capturing your face..."
            status = "ready"
        else:
            msg = self._correction_message(target, yaw_deg, pitch_deg)
            status = "wrong_pose"

        return PoseEstimationResult(
            pose_matched=matched,
            detected_direction=detected,
            target_direction=target,
            yaw_deg=yaw_deg,
            pitch_deg=pitch_deg,
            roll_deg=roll_deg,
            status=status,
            message=msg,
        )
