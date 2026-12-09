"""Pydantic schemas for attendance, live recognition, and dashboard statistics."""

from datetime import date
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import UTCDatetime


class LiveRecognizeRequest(BaseModel):
    image_base64: str = Field(..., min_length=20)
    subject: Optional[str] = Field(None, min_length=1, max_length=120)
    subject_id: Optional[int] = None
    teacher_id: Optional[str] = None
    auto_mark: bool = True
    require_liveness: Optional[bool] = None
    session_id: Optional[str] = Field(
        None,
        max_length=64,
        description="Active camera session ID for multi-frame consecutive recognition confirmation.",
    )
    confirm_frames: Optional[int] = Field(
        None,
        ge=1,
        le=10,
        description="Override required consecutive matching frames before marking attendance.",
    )
    previous_image_base64: Optional[str] = Field(
        None,
        description="Optional earlier frame (~250-600ms prior) used for multi-frame motion/blink liveness checks.",
    )


class DetectedFaceResult(BaseModel):
    bbox: List[int]  # [x1, y1, x2, y2]
    matched: bool
    student_pk: Optional[int] = None
    student_id: Optional[str] = None
    full_name: Optional[str] = None
    department: Optional[str] = None
    section: Optional[str] = None
    confidence: float = Field(..., ge=0.0, le=1.0)
    distance: float = 1.0
    status: str  # "Recognized", "Verifying", "Already Marked", "Unknown", "Liveness Failed"
    attendance_marked: bool = False
    attendance_status: Optional[str] = None  # "Marked", "Already Marked", "Verifying (x/y)", "Skipped"
    consecutive_hits: int = 1
    required_frames: int = 1
    liveness_checked: bool = False
    liveness_passed: Optional[bool] = None
    liveness_details: Optional[str] = None


class LiveRecognizeResponse(BaseModel):
    subject: str
    attendance_date: date
    faces_detected: int
    recognized_count: int
    unknown_count: int
    newly_marked_count: int
    required_consecutive_frames: int = 1
    active_session_marked_count: int = 0
    processing_time_ms: float
    detector_backend: str
    model_name: str
    similarity_threshold: float
    frame_width: int
    frame_height: int
    faces: List[DetectedFaceResult]


class AttendanceRecordOut(BaseModel):
    id: int
    student_pk: int
    student_id: str
    full_name: str
    department: str
    course: str
    semester: str
    section: str = "A"
    teacher_pk: Optional[int] = None
    teacher_id: Optional[str] = None
    teacher_name: Optional[str] = None
    subject_id: Optional[int] = None
    subject: str
    session_id: Optional[str] = None
    attendance_date: date
    attendance_time: UTCDatetime
    status: str
    confidence_score: float
    liveness_verified: bool
    marked_by: str


class AttendanceUpdate(BaseModel):
    status: Optional[str] = Field(None, min_length=2, max_length=32)
    semester: Optional[str] = Field(None, min_length=1, max_length=32)
    section: Optional[str] = Field(None, min_length=1, max_length=32)
    subject_id: Optional[int] = None
    subject: Optional[str] = Field(None, min_length=2, max_length=120)


class AttendanceListResponse(BaseModel):
    items: List[AttendanceRecordOut]
    total: int


class StudentAttendanceSummary(BaseModel):
    student_id: str
    full_name: str
    department: str
    course: str
    semester: str
    section: str = "A"
    days_present: int
    total_tracked_days: int
    attendance_percentage: float


class DepartmentStat(BaseModel):
    department: str
    total_students: int
    present_today: int
    attendance_rate: float


class DailyAttendancePoint(BaseModel):
    date: str
    present_count: int
    absent_count: int
    rate: float


class TeacherAttendanceStat(BaseModel):
    teacher_pk: int
    teacher_id: str
    teacher_name: str
    subject_id: Optional[int] = None
    subject_name: str
    subject_names: List[str] = []
    assigned_subjects_count: int = 0
    is_active: bool
    total_students: int
    present_today: int
    total_records: int
    attendance_rate: float


class SubjectAttendanceStat(BaseModel):
    subject_id: int
    subject_name: str
    subject_code: Optional[str] = None
    teacher_name: Optional[str] = None
    total_students: int
    present_today: int
    absent_today: int = 0
    total_records: int
    attendance_rate: float
    semesters: List[str] = []
    sections: List[str] = []


class SemesterAttendanceStat(BaseModel):
    semester: str
    total_students: int
    present_today: int
    attendance_rate: float


class SectionAttendanceStat(BaseModel):
    section: str
    total_students: int
    present_today: int
    attendance_rate: float


class AIStatsSummary(BaseModel):
    total_logs: int = 0
    known_matches: int = 0
    unknown_detections: int = 0
    liveness_failures: int = 0
    avg_latency_ms: float = 0.0


class DashboardSummaryResponse(BaseModel):
    total_students: int
    enrolled_students: int
    total_embeddings: int = 0
    total_attendance_all_time: int = 0
    total_attendance_today: int
    present_students_today: int
    absent_students_today: int
    attendance_percentage_today: float
    unknown_detections_today: int
    recent_activity: List[AttendanceRecordOut]
    department_stats: List[DepartmentStat]
    daily_trend: List[DailyAttendancePoint]
    total_teachers: int = 0
    active_teachers: int = 0
    total_subjects: int = 0
    total_sections: int = 0
    ai_recognition_stats: Optional[AIStatsSummary] = None
    teacher_wise_attendance: List[TeacherAttendanceStat] = []
    subject_wise_attendance: List[SubjectAttendanceStat] = []
    semester_wise_attendance: List[SemesterAttendanceStat] = []
    section_wise_attendance: List[SectionAttendanceStat] = []


class TeacherDashboardResponse(BaseModel):
    teacher_id: str
    full_name: str
    email: str
    assigned_subject_id: Optional[int] = None
    assigned_subject_name: str = ""
    assigned_subject_code: Optional[str] = None
    total_assigned_subjects: int = 0
    assigned_subjects: List[SubjectAttendanceStat] = []
    total_assigned_students: int
    enrolled_assigned_students: int
    total_embeddings: int = 0
    present_students_today: int
    absent_students_today: int
    attendance_percentage_today: float
    total_sessions_held: int
    total_attendance_records: int
    recent_attendance_records: List[AttendanceRecordOut]
    daily_trend: List[DailyAttendancePoint]


class SessionStartRequest(BaseModel):
    session_id: str = Field(..., min_length=4, max_length=64)
    subject: Optional[str] = Field(None, min_length=2, max_length=120)
    subject_id: Optional[int] = None
    teacher_id: Optional[str] = None


class SessionFinishRequest(BaseModel):
    session_id: str = Field(..., min_length=4, max_length=64)
    subject: Optional[str] = Field(None, min_length=2, max_length=120)
    subject_id: Optional[int] = None
    teacher_id: Optional[str] = None
    students_recognized: int = Field(0, ge=0)
    unknown_count: int = Field(0, ge=0)
    duration_seconds: Optional[int] = Field(None, ge=0)


class AttendanceSessionOut(BaseModel):
    id: int
    session_id: str
    subject: str
    attendance_date: date
    started_at: UTCDatetime
    ended_at: Optional[UTCDatetime] = None
    duration_seconds: int
    total_registered_students: int
    students_recognized: int
    present_count: int
    absent_count: int
    unknown_count: int
    status: str
    created_by: str

    model_config = {"from_attributes": True}
