"""Pydantic schemas for student CRUD and biometric enrollment."""

from datetime import date
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import UTCDatetime


class StudentBase(BaseModel):
    student_id: str = Field(..., min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    full_name: str = Field(..., min_length=2, max_length=150)
    department: str = Field(..., min_length=2, max_length=100)
    course: str = Field(..., min_length=2, max_length=100)
    semester: str = Field(..., min_length=1, max_length=32)
    section: str = Field(..., min_length=1, max_length=32)
    email: EmailStr
    registration_date: Optional[date] = None
    biometric_consent: bool = False

    @field_validator("section")
    @classmethod
    def validate_section_non_empty(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("Section (SEC) is required.")
        return clean


class StudentSubjectBadge(BaseModel):
    subject_id: int
    subject_name: str
    subject_code: Optional[str] = None
    semester: str = ""
    section: str = ""


class EnrollExistingStudentRequest(BaseModel):
    student_id: str = Field(..., min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    email: Optional[EmailStr] = None
    subject_id: Optional[int] = None
    semester: Optional[str] = Field(None, min_length=1, max_length=32)
    section: Optional[str] = Field(None, min_length=1, max_length=32)


class StudentCreate(StudentBase):
    course: Optional[str] = Field(None, min_length=2, max_length=100)
    subject_ids: Optional[List[int]] = None
    subject_id: Optional[int] = None


class StudentUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    department: Optional[str] = Field(None, min_length=2, max_length=100)
    course: Optional[str] = Field(None, min_length=2, max_length=100)
    semester: Optional[str] = Field(None, min_length=1, max_length=32)
    section: Optional[str] = Field(None, min_length=1, max_length=32)
    email: Optional[EmailStr] = None
    registration_date: Optional[date] = None
    biometric_consent: Optional[bool] = None
    is_active: Optional[bool] = None
    subject_ids: Optional[List[int]] = None

    @field_validator("section")
    @classmethod
    def validate_optional_section(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        clean = value.strip()
        if not clean:
            raise ValueError("Section (SEC) cannot be blank.")
        return clean


class SectionOptionsResponse(BaseModel):
    options: List[str]


class SemesterOptionsResponse(BaseModel):
    semesters: List[str]


class SectionsBySemesterResponse(BaseModel):
    sections: List[str]


class AssignTeacherStudentRequest(BaseModel):
    subject_id: Optional[int] = None


class SectionOptionsUpdate(BaseModel):
    options: List[str] = Field(..., min_length=1, max_length=50)


class SectionOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    is_active: bool
    student_count: int = 0
    created_at: UTCDatetime
    updated_at: UTCDatetime

    model_config = {"from_attributes": True}


class SectionListResponse(BaseModel):
    items: List[SectionOut]
    total: int


class SectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=32)
    description: Optional[str] = Field(None, max_length=200)

    @field_validator("name")
    @classmethod
    def clean_section_name(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Section name cannot be blank.")
        return clean


class SectionUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=32)
    description: Optional[str] = Field(None, max_length=200)
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def clean_optional_section_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip()
        if not clean:
            raise ValueError("Section name cannot be blank.")
        return clean


class StudentSectionAssignRequest(BaseModel):
    student_pk: int
    section: str = Field(..., min_length=1, max_length=32)
    semester: Optional[str] = Field(None, min_length=1, max_length=32)
    subject_id: Optional[int] = None


class StudentOut(BaseModel):
    id: int
    student_id: str
    full_name: str
    department: str
    course: str
    semester: str
    section: str = "A"
    email: str
    registration_date: date
    biometric_consent: bool
    consent_timestamp: Optional[UTCDatetime] = None
    is_active: bool
    face_samples_count: int = 0
    enrolled_subjects: List[StudentSubjectBadge] = []
    created_at: UTCDatetime
    updated_at: UTCDatetime

    model_config = {"from_attributes": True}


class StudentListResponse(BaseModel):
    items: List[StudentOut]
    total: int


class FaceEnrollRequest(BaseModel):
    consent_confirmed: bool = Field(
        ..., description="Explicit student consent required before storing facial embeddings."
    )
    images_base64: List[str] = Field(
        ..., min_length=1, max_length=10, description="Base64-encoded webcam captures."
    )
    directions: Optional[List[str]] = Field(
        None,
        description="Optional guided pose directions matching images_base64 (FRONT, UP, DOWN, LEFT, RIGHT).",
    )
    replace_existing: bool = False


class SampleResult(BaseModel):
    sample_index: int
    accepted: bool
    quality_score: float = 0.0
    pose_direction: Optional[str] = None
    message: str


class PoseCheckRequest(BaseModel):
    image_base64: str = Field(..., min_length=20)
    target_direction: str = Field(..., description="One of FRONT, UP, DOWN, LEFT, RIGHT")


class PoseCheckResponse(BaseModel):
    faces_detected: int
    pose_matched: bool
    detected_direction: str
    target_direction: str
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    quality_score: float
    status: str
    message: str


class FaceEnrollResponse(BaseModel):
    student_id: str
    full_name: str
    accepted_samples: int
    rejected_samples: int
    total_stored_embeddings: int
    results: List[SampleResult]
