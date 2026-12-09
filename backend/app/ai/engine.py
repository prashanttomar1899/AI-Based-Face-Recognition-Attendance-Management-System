"""Unified Face Recognition Engine combining detection, FaceNet embeddings, matching, and liveness."""

import base64
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.ai.detector import DetectedFace, FaceDetector
from app.ai.embedder import FaceNetEmbedder, bytes_to_embedding, embedding_to_bytes
from app.ai.liveness import LivenessAnalyzer
from app.ai.pose import DIRECTION_PROMPTS, HeadPoseEstimator, VALID_DIRECTIONS


@dataclass
class EnrolledSampleItem:
    student_pk: int
    student_id: str
    full_name: str
    department: str
    embedding: np.ndarray
    section: str = "A"


@dataclass
class EnrollmentEvalResult:
    sample_index: int
    accepted: bool
    quality_score: float
    message: str
    pose_direction: Optional[str] = None
    embedding_bytes: Optional[bytes] = None
    aligned_crop_rgb: Optional[np.ndarray] = None


@dataclass
class PoseCheckOutput:
    faces_detected: int
    pose_matched: bool
    detected_direction: str
    target_direction: str
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    quality_score: float
    status: str  # "no_face", "multiple_faces", "low_quality", "wrong_pose", "ready"
    message: str


@dataclass
class FaceMatchOutput:
    bbox: Tuple[int, int, int, int]
    matched: bool
    student_pk: Optional[int]
    student_id: Optional[str]
    full_name: Optional[str]
    department: Optional[str]
    confidence: float
    distance: float
    status: str  # "Recognized", "Unknown", "Liveness Failed"
    liveness_checked: bool
    liveness_passed: Optional[bool]
    liveness_details: Optional[str]
    section: Optional[str] = None


@dataclass
class RecognitionOutput:
    faces: List[FaceMatchOutput]
    processing_time_ms: float
    detector_backend: str
    model_name: str
    frame_width: int
    frame_height: int


class FaceRecognitionEngine:
    """Thread-safe lazy singleton coordinating AI face detection, embedding, and matching."""

    def __init__(self):
        self._lock = threading.Lock()
        self._detector: Optional[FaceDetector] = None
        self._embedder: Optional[FaceNetEmbedder] = None
        self._liveness: Optional[LivenessAnalyzer] = None
        self._pose: Optional[HeadPoseEstimator] = None

    def _ensure_loaded(self) -> None:
        if (
            self._detector is not None
            and self._embedder is not None
            and self._pose is not None
        ):
            return
        with self._lock:
            if self._detector is None:
                self._detector = FaceDetector()
            if self._embedder is None:
                self._embedder = FaceNetEmbedder()
            if self._liveness is None:
                self._liveness = LivenessAnalyzer()
            if self._pose is None:
                self._pose = HeadPoseEstimator()

    @property
    def detector_backend(self) -> str:
        self._ensure_loaded()
        return self._detector.backend_name

    @property
    def model_name(self) -> str:
        self._ensure_loaded()
        return self._embedder.model_name

    @staticmethod
    def decode_base64_image(image_b64: str) -> np.ndarray:
        if not image_b64 or not isinstance(image_b64, str):
            raise ValueError("Empty image payload.")
        raw_b64 = image_b64.split(",", 1)[-1].strip()
        try:
            img_bytes = base64.b64decode(raw_b64, validate=True)
        except Exception as exc:
            raise ValueError("Invalid base64 image encoding.") from exc
        if len(img_bytes) == 0 or len(img_bytes) > 10 * 1024 * 1024:
            raise ValueError("Image size must be between 1 byte and 10 MB.")

        np_arr = np.frombuffer(img_bytes, dtype=np.uint8)
        frame_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if frame_bgr is None or frame_bgr.size == 0:
            raise ValueError("Could not decode image bytes into a valid frame.")
        return frame_bgr

    def check_registration_pose(
        self,
        image_base64: str,
        target_direction: str,
        min_face_size_px: int = 50,
    ) -> PoseCheckOutput:
        self._ensure_loaded()
        target = target_direction.strip().upper()
        if target not in VALID_DIRECTIONS:
            raise ValueError(
                f"Invalid direction '{target_direction}'. Expected one of {VALID_DIRECTIONS}."
            )

        frame_bgr = self.decode_base64_image(image_base64)
        faces = self._detector.detect(frame_bgr, min_face_size_px=min_face_size_px)

        if len(faces) == 0:
            return PoseCheckOutput(
                faces_detected=0,
                pose_matched=False,
                detected_direction="NONE",
                target_direction=target,
                yaw_deg=0.0,
                pitch_deg=0.0,
                roll_deg=0.0,
                quality_score=0.0,
                status="no_face",
                message=f"No face detected. {DIRECTION_PROMPTS[target]}",
            )

        if len(faces) > 1:
            return PoseCheckOutput(
                faces_detected=len(faces),
                pose_matched=False,
                detected_direction="MULTIPLE",
                target_direction=target,
                yaw_deg=0.0,
                pitch_deg=0.0,
                roll_deg=0.0,
                quality_score=0.0,
                status="multiple_faces",
                message=f"Detected {len(faces)} faces. Please remain alone in the camera frame.",
            )

        face = faces[0]
        if face.quality_score < 0.22:
            return PoseCheckOutput(
                faces_detected=1,
                pose_matched=False,
                detected_direction="LOW_QUALITY",
                target_direction=target,
                yaw_deg=0.0,
                pitch_deg=0.0,
                roll_deg=0.0,
                quality_score=face.quality_score,
                status="low_quality",
                message="Image is too blurry or dark. Improve lighting and hold steady.",
            )

        pose_res = self._pose.evaluate_pose(
            frame_bgr, target_direction=target, face_bbox=face.bbox
        )
        return PoseCheckOutput(
            faces_detected=1,
            pose_matched=pose_res.pose_matched,
            detected_direction=pose_res.detected_direction,
            target_direction=pose_res.target_direction,
            yaw_deg=pose_res.yaw_deg,
            pitch_deg=pose_res.pitch_deg,
            roll_deg=pose_res.roll_deg,
            quality_score=face.quality_score,
            status=pose_res.status,
            message=pose_res.message,
        )

    def evaluate_enrollment_samples(
        self,
        images_base64: List[str],
        min_face_size_px: int = 50,
        directions: Optional[List[str]] = None,
    ) -> List[EnrollmentEvalResult]:
        self._ensure_loaded()
        results: List[EnrollmentEvalResult] = []
        valid_crops: List[Tuple[int, DetectedFace]] = []
        accepted_grays: List[np.ndarray] = []

        if directions is not None and len(directions) != len(images_base64):
            raise ValueError("Number of directions must match number of face images.")

        for idx, b64 in enumerate(images_base64):
            target_dir = directions[idx].strip().upper() if directions is not None else None
            try:
                frame_bgr = self.decode_base64_image(b64)
            except ValueError as err:
                results.append(
                    EnrollmentEvalResult(
                        sample_index=idx,
                        accepted=False,
                        quality_score=0.0,
                        pose_direction=target_dir,
                        message=str(err),
                    )
                )
                continue

            faces = self._detector.detect(frame_bgr, min_face_size_px=min_face_size_px)
            if len(faces) == 0:
                results.append(
                    EnrollmentEvalResult(
                        sample_index=idx,
                        accepted=False,
                        quality_score=0.0,
                        pose_direction=target_dir,
                        message="No clear face detected. Ensure good lighting and face the camera.",
                    )
                )
                continue
            if len(faces) > 1:
                results.append(
                    EnrollmentEvalResult(
                        sample_index=idx,
                        accepted=False,
                        quality_score=0.0,
                        pose_direction=target_dir,
                        message=f"Detected {len(faces)} faces. Only one person may be visible during registration.",
                    )
                )
                continue

            face = faces[0]

            if target_dir is not None:
                if target_dir not in VALID_DIRECTIONS:
                    results.append(
                        EnrollmentEvalResult(
                            sample_index=idx,
                            accepted=False,
                            quality_score=face.quality_score,
                            pose_direction=target_dir,
                            message=f"Unsupported pose direction '{target_dir}'.",
                        )
                    )
                    continue

                pose_res = self._pose.evaluate_pose(
                    frame_bgr, target_direction=target_dir, face_bbox=face.bbox
                )
                if not pose_res.pose_matched:
                    results.append(
                        EnrollmentEvalResult(
                            sample_index=idx,
                            accepted=False,
                            quality_score=face.quality_score,
                            pose_direction=target_dir,
                            message=(
                                f"Pose mismatch for {target_dir}: detected {pose_res.detected_direction}. "
                                f"{pose_res.message}"
                            ),
                        )
                    )
                    continue

                # Prevent reusing identical static frames across multiple directions
                crop_gray = cv2.resize(
                    cv2.cvtColor(face.crop_rgb, cv2.COLOR_RGB2GRAY), (96, 96)
                )
                is_duplicate_frame = any(
                    float(np.mean(cv2.absdiff(crop_gray, prev_gray))) < 1.5
                    for prev_gray in accepted_grays
                )
                if is_duplicate_frame:
                    results.append(
                        EnrollmentEvalResult(
                            sample_index=idx,
                            accepted=False,
                            quality_score=face.quality_score,
                            pose_direction=target_dir,
                            message=f"Duplicate frame rejected for {target_dir}. Each direction must be a distinct capture.",
                        )
                    )
                    continue
                accepted_grays.append(crop_gray)

            valid_crops.append((idx, face))
            results.append(
                EnrollmentEvalResult(
                    sample_index=idx,
                    accepted=True,
                    quality_score=face.quality_score,
                    pose_direction=target_dir,
                    message=(
                        f"{target_dir} pose verified and embedded."
                        if target_dir
                        else "Face sample verified and embedded."
                    ),
                    aligned_crop_rgb=face.crop_rgb,
                )
            )

        if valid_crops:
            embeddings = self._embedder.embed_batch([f.crop_rgb for _, f in valid_crops])
            result_by_idx = {r.sample_index: r for r in results}
            for (idx, _face), vec in zip(valid_crops, embeddings):
                if vec.ndim != 1 or vec.shape[0] != self._embedder.EMBEDDING_DIM:
                    raise ValueError(
                        f"Unexpected embedding dimension {vec.shape}; expected ({self._embedder.EMBEDDING_DIM},)."
                    )
                result_by_idx[idx].embedding_bytes = embedding_to_bytes(vec)

        return results

    def recognize_frame(
        self,
        image_base64: str,
        enrolled_items: List[EnrolledSampleItem],
        similarity_threshold: float = 0.62,
        min_face_size_px: int = 50,
        require_liveness: bool = False,
        previous_image_base64: Optional[str] = None,
    ) -> RecognitionOutput:
        start = time.perf_counter()
        self._ensure_loaded()

        frame_bgr = self.decode_base64_image(image_base64)
        frame_h, frame_w = frame_bgr.shape[:2]

        prev_bgr: Optional[np.ndarray] = None
        if require_liveness and previous_image_base64:
            try:
                prev_bgr = self.decode_base64_image(previous_image_base64)
            except ValueError:
                prev_bgr = None

        faces = self._detector.detect(frame_bgr, min_face_size_px=min_face_size_px)
        if not faces:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return RecognitionOutput(
                faces=[],
                processing_time_ms=elapsed_ms,
                detector_backend=self._detector.backend_name,
                model_name=self._embedder.model_name,
                frame_width=frame_w,
                frame_height=frame_h,
            )

        query_embeddings = self._embedder.embed_batch([f.crop_rgb for f in faces])

        # Pre-stack database embeddings for vectorized cosine similarity
        if enrolled_items:
            db_matrix = np.stack([item.embedding for item in enrolled_items], axis=0)
        else:
            db_matrix = None

        outputs: List[FaceMatchOutput] = []
        for face, query_vec in zip(faces, query_embeddings):
            liveness_checked = False
            liveness_passed: Optional[bool] = None
            liveness_details: Optional[str] = None

            if require_liveness:
                liveness_res = self._liveness.verify(
                    current_bgr=frame_bgr,
                    face_bbox=face.bbox,
                    crop_rgb=face.crop_rgb,
                    previous_bgr=prev_bgr,
                )
                liveness_checked = liveness_res.checked
                liveness_passed = liveness_res.passed
                liveness_details = liveness_res.details

                if not liveness_res.passed:
                    outputs.append(
                        FaceMatchOutput(
                            bbox=face.bbox,
                            matched=False,
                            student_pk=None,
                            student_id=None,
                            full_name=None,
                            department=None,
                            confidence=0.0,
                            distance=1.0,
                            status="Liveness Failed",
                            liveness_checked=True,
                            liveness_passed=False,
                            liveness_details=liveness_details,
                        )
                    )
                    continue

            if db_matrix is None:
                outputs.append(
                    FaceMatchOutput(
                        bbox=face.bbox,
                        matched=False,
                        student_pk=None,
                        student_id=None,
                        full_name=None,
                        department=None,
                        confidence=0.0,
                        distance=1.0,
                        status="Unknown",
                        liveness_checked=liveness_checked,
                        liveness_passed=liveness_passed,
                        liveness_details=liveness_details,
                    )
                )
                continue

            # Cosine similarities across all stored embeddings
            sims = db_matrix @ query_vec

            # Aggregate max similarity per student
            per_student_best: Dict[int, Tuple[float, EnrolledSampleItem]] = {}
            for sim_val, item in zip(sims, enrolled_items):
                sim_f = float(max(0.0, min(1.0, sim_val)))
                prev = per_student_best.get(item.student_pk)
                if prev is None or sim_f > prev[0]:
                    per_student_best[item.student_pk] = (sim_f, item)

            best_sim, best_item = max(per_student_best.values(), key=lambda x: x[0])
            distance = round(float(1.0 - best_sim), 4)

            if best_sim >= similarity_threshold:
                outputs.append(
                    FaceMatchOutput(
                        bbox=face.bbox,
                        matched=True,
                        student_pk=best_item.student_pk,
                        student_id=best_item.student_id,
                        full_name=best_item.full_name,
                        department=best_item.department,
                        section=best_item.section,
                        confidence=round(best_sim, 4),
                        distance=distance,
                        status="Recognized",
                        liveness_checked=liveness_checked,
                        liveness_passed=liveness_passed,
                        liveness_details=liveness_details,
                    )
                )
            else:
                outputs.append(
                    FaceMatchOutput(
                        bbox=face.bbox,
                        matched=False,
                        student_pk=None,
                        student_id=None,
                        full_name=None,
                        department=None,
                        confidence=round(best_sim, 4),
                        distance=distance,
                        status="Unknown",
                        liveness_checked=liveness_checked,
                        liveness_passed=liveness_passed,
                        liveness_details=liveness_details,
                    )
                )

        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return RecognitionOutput(
            faces=outputs,
            processing_time_ms=elapsed_ms,
            detector_backend=self._detector.backend_name,
            model_name=self._embedder.model_name,
            frame_width=frame_w,
            frame_height=frame_h,
        )


_engine_instance: Optional[FaceRecognitionEngine] = None


def get_face_engine() -> FaceRecognitionEngine:
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = FaceRecognitionEngine()
    return _engine_instance
