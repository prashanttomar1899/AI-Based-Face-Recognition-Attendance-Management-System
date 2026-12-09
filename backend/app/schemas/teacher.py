"""Pydantic schemas for Subject and Teacher Management & Assignment."""

from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.common import UTCDatetime


class SubjectCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    subject_code: Optional[str] = Field(None, max_length=32)
    department: Optional[str] = Field(None, max_length=100)
    semester: Optional[str] = Field(None, max_length=32)
    associated_sections: List[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        clean = v.strip()
        if len(clean) < 2:
            raise ValueError("Subject name must be at least 2 characters.")
        return clean


class SubjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    subject_code: Optional[str] = Field(None, max_length=32)
    department: Optional[str] = Field(None, max_length=100)
    semester: Optional[str] = Field(None, max_length=32)
    associated_sections: Optional[List[str]] = None
    is_active: Optional[bool] = None


class AssignedTeacherBrief(BaseModel):
    teacher_pk: int
    teacher_id: str
    full_name: str
    is_active: bool = True


class SubjectTeachersUpdate(BaseModel):
    teacher_pks: List[int] = Field(default_factory=list)


class SubjectOut(BaseModel):
    id: int
    subject_code: Optional[str] = None
    name: str
    department: Optional[str] = None
    semester: Optional[str] = None
    associated_sections: List[str] = []
    is_active: bool
    student_count: int = 0
    teacher_count: int = 0
    attendance_count: int = 0
    assigned_teachers: List[AssignedTeacherBrief] = []
    semesters: List[str] = []
    sections: List[str] = []
    created_at: UTCDatetime

    model_config = {"from_attributes": True}


class SubjectListResponse(BaseModel):
    items: List[SubjectOut]
    total: int


class TeacherAssignmentOut(BaseModel):
    id: int
    subject_id: int
    subject_name: str
    subject_code: Optional[str] = None
    is_active: bool
    assigned_at: UTCDatetime


class TeacherOut(BaseModel):
    id: int
    teacher_id: str
    full_name: str
    email: str
    role: str = "teacher"
    is_active: bool
    must_change_password: bool
    created_at: UTCDatetime
    updated_at: UTCDatetime
    assignment: Optional[TeacherAssignmentOut] = None
    assigned_subjects: List[TeacherAssignmentOut] = []


class TeacherListResponse(BaseModel):
    items: List[TeacherOut]
    total: int


class TeacherCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    teacher_id: Optional[str] = Field(
        None,
        min_length=3,
        max_length=32,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Auto-generated if omitted.",
    )
    temporary_password: Optional[str] = Field(
        None,
        min_length=8,
        max_length=128,
        description="Secure temporary password; auto-generated if omitted.",
    )
    subject_ids: List[int] = Field(default_factory=list, description="Assign one or more subjects.")
    subject_names: List[str] = Field(default_factory=list, description="Optional subject names to assign/create.")
    subject_id: Optional[int] = None
    subject_name: Optional[str] = Field(None, min_length=2, max_length=120)
    subject_code: Optional[str] = Field(None, max_length=32)

    @field_validator("full_name")
    @classmethod
    def validate_non_blank(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Field cannot be blank.")
        return clean


class TeacherCreateResponse(BaseModel):
    teacher: TeacherOut
    temporary_password: str
    message: str


class TeacherUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=150)
    email: Optional[EmailStr] = None
    subject_ids: Optional[List[int]] = None
    subject_names: Optional[List[str]] = None
    subject_id: Optional[int] = None
    subject_name: Optional[str] = Field(None, min_length=2, max_length=120)
    subject_code: Optional[str] = Field(None, max_length=32)
    is_active: Optional[bool] = None

    @field_validator("full_name")
    @classmethod
    def validate_optional_non_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        clean = v.strip()
        if not clean:
            raise ValueError("Field cannot be blank.")
        return clean


class TeacherPasswordResetResponse(BaseModel):
    teacher_id: str
    full_name: str
    email: str
    temporary_password: str
    must_change_password: bool = True
    message: str


class NextTeacherIdResponse(BaseModel):
    next_teacher_id: str
    suggested_temporary_password: str


class AuditLogOut(BaseModel):
    id: int
    timestamp: UTCDatetime
    actor_role: str
    actor_id: str
    action: str
    target_type: str
    target_id: Optional[str] = None
    subject_id: Optional[int] = None
    details: Optional[str] = None

    model_config = {"from_attributes": True}


class AuditLogListResponse(BaseModel):
    items: List[AuditLogOut]
    total: int
