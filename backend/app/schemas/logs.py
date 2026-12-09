"""Pydantic schemas for recognition logs and runtime system settings."""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import UTCDatetime


class RecognitionLogOut(BaseModel):
    id: int
    timestamp: UTCDatetime
    subject_id: Optional[int] = None
    subject: Optional[str] = None
    teacher_id: Optional[str] = None
    teacher_name: Optional[str] = None
    matched_student_id: Optional[str] = None
    matched_student_name: Optional[str] = None
    is_unknown: bool
    similarity_score: float
    liveness_checked: bool
    liveness_passed: Optional[bool] = None
    processing_time_ms: float
    outcome: str
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class RecognitionLogListResponse(BaseModel):
    items: List[RecognitionLogOut]
    total: int


class PerformanceMetricsOut(BaseModel):
    detector_backend: str
    recognition_model: str
    embedding_dimension: int
    similarity_threshold: float
    liveness_enabled: bool
    total_recognitions_logged: int
    avg_processing_time_ms: float
    known_match_count: int
    unknown_detection_count: int
    enrolled_embeddings_count: int
    enrolled_students_count: int


class SystemSettingsUpdate(BaseModel):
    similarity_threshold: float = Field(..., ge=0.35, le=0.95)
    liveness_enabled: bool
    min_face_size_px: int = Field(..., ge=30, le=300)
    consecutive_frames_required: int = Field(3, ge=1, le=10)
