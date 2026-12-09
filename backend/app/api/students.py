"""Student CRUD, consent-based face enrollment, and biometric deletion routes."""

import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
from uuid import uuid4

import cv2
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.ai.engine import get_face_engine
from app.ai.pose import VALID_DIRECTIONS
from app.api.deps import (
    canonicalize_section,
    ensure_section_exists,
    get_runtime_ai_settings,
    get_section_options,
    record_audit_log,
    save_section_options,
)
from app.config.settings import get_settings
from app.core.security import (
    AuthPrincipal,
    authorize_teacher_subject,
    get_authorized_sections_for_teacher,
    get_authorized_subject_ids,
    get_current_admin,
    get_current_user,
)
from app.core.timezone import get_local_today
from app.db.database import get_db
from app.db.models import (
    Admin,
    FaceEmbedding,
    Section,
    Student,
    StudentSection,
    StudentSubject,
    Subject,
    Teacher,
)
from app.schemas.student import (
    AssignTeacherStudentRequest,
    EnrollExistingStudentRequest,
    FaceEnrollRequest,
    FaceEnrollResponse,
    PoseCheckRequest,
    PoseCheckResponse,
    SampleResult,
    SectionOptionsResponse,
    SectionOptionsUpdate,
    SectionsBySemesterResponse,
    SemesterOptionsResponse,
    StudentCreate,
    StudentListResponse,
    StudentOut,
    StudentSubjectBadge,
    StudentUpdate,
)

router = APIRouter(prefix="/api/students", tags=["Students"])


def _get_enrolled_subjects_map(
    db: Session,
    student_pks: List[int],
    restrict_subject_ids: Optional[set[int]] = None,
) -> Dict[int, List[StudentSubjectBadge]]:
    if not student_pks:
        return {}
    query = (
        db.query(StudentSubject)
        .options(joinedload(StudentSubject.subject))
        .filter(
            StudentSubject.student_pk.in_(student_pks),
            StudentSubject.is_active.is_(True),
        )
    )
    if restrict_subject_ids is not None:
        if not restrict_subject_ids:
            return {}
        query = query.filter(StudentSubject.subject_id.in_(restrict_subject_ids))
    rows = query.all()
    mapping: Dict[int, List[StudentSubjectBadge]] = {}
    for row in rows:
        if row.subject is None or not row.subject.is_active:
            continue
        mapping.setdefault(row.student_pk, []).append(
            StudentSubjectBadge(
                subject_id=row.subject.id,
                subject_name=row.subject.name,
                subject_code=row.subject.subject_code,
                semester=row.semester or "",
                section=row.section or "",
            )
        )
    return mapping


def _serialize_student(
    student: Student,
    sample_count: int,
    enrolled_subjects: Optional[List[StudentSubjectBadge]] = None,
) -> StudentOut:
    return StudentOut(
        id=student.id,
        student_id=student.student_id,
        full_name=student.full_name,
        department=student.department,
        course=student.course,
        semester=student.semester,
        section=student.section,
        email=student.email,
        registration_date=student.registration_date,
        biometric_consent=student.biometric_consent,
        consent_timestamp=student.consent_timestamp,
        is_active=student.is_active,
        face_samples_count=sample_count,
        enrolled_subjects=enrolled_subjects or [],
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


def _serialize_single_student(
    db: Session,
    student: Student,
    restrict_subject_ids: Optional[set[int]] = None,
) -> StudentOut:
    count = (
        db.query(func.count(FaceEmbedding.id))
        .filter(FaceEmbedding.student_pk == student.id)
        .scalar()
        or 0
    )
    subj_map = _get_enrolled_subjects_map(
        db, [student.id], restrict_subject_ids=restrict_subject_ids
    )
    return _serialize_student(student, int(count), subj_map.get(student.id, []))


def _authorize_teacher_student_access(
    db: Session,
    teacher: Teacher,
    student_pk: int,
    subject_id: Optional[int] = None,
) -> tuple[set[int], Student, List[StudentSubject]]:
    """Ensure student exists, is active, and is enrolled in at least one authorized subject."""
    authorized_ids = get_authorized_subject_ids(db, teacher)
    if not authorized_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active subject assignment found for your account. Contact Administrator.",
        )
    if subject_id is not None and subject_id not in authorized_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: you are not assigned to subject ID {subject_id}.",
        )

    student = db.query(Student).filter(Student.id == student_pk).first()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    if not student.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: student account is inactive.",
        )

    target_ids = [subject_id] if subject_id is not None else list(authorized_ids)
    enrollments = (
        db.query(StudentSubject)
        .options(joinedload(StudentSubject.subject))
        .filter(
            StudentSubject.student_pk == student.id,
            StudentSubject.subject_id.in_(target_ids),
            StudentSubject.is_active.is_(True),
        )
        .all()
    )
    if not enrollments:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: student is not enrolled in your assigned subject(s).",
        )
    return authorized_ids, student, enrollments


def _purge_student_biometric_files(student_id: str) -> None:
    settings = get_settings()
    student_dir = Path(settings.biometric_storage_dir) / student_id
    if student_dir.exists() and student_dir.is_dir():
        shutil.rmtree(student_dir, ignore_errors=True)


@router.get("", response_model=StudentListResponse)
def list_students(
    search: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    semester: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    subject_id: Optional[int] = Query(None),
    is_active: Optional[bool] = Query(None),
    teacher_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    query = db.query(Student)
    restrict_subject_ids: Optional[set[int]] = None

    if principal.role == "teacher" and principal.teacher is not None:
        authorized_ids = get_authorized_subject_ids(db, principal.teacher)
        if not authorized_ids:
            return StudentListResponse(items=[], total=0)
        if teacher_id and teacher_id.strip().upper() != principal.teacher.teacher_id.upper():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot query another teacher's students.",
            )
        if subject_id is not None:
            if subject_id not in authorized_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied: cannot view students outside your assigned subjects.",
                )
            filter_ids = {subject_id}
        else:
            filter_ids = authorized_ids

        authorized_sections = get_authorized_sections_for_teacher(
            db, principal.teacher, subject_id=subject_id
        )
        if section and section.strip().upper() not in authorized_sections:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: you are not authorized to view students in section '{section.strip()}'.",
            )
        if not authorized_sections:
            return StudentListResponse(items=[], total=0)

        restrict_subject_ids = authorized_ids
        query = (
            query.join(
                StudentSubject,
                (StudentSubject.student_pk == Student.id)
                & (StudentSubject.subject_id.in_(filter_ids))
                & (StudentSubject.is_active.is_(True)),
            )
            .filter(
                Student.is_active.is_(True),
                func.upper(func.trim(Student.section)).in_(authorized_sections),
            )
            .distinct()
        )
    elif subject_id is not None:
        query = (
            query.join(
                StudentSubject,
                (StudentSubject.student_pk == Student.id)
                & (StudentSubject.subject_id == subject_id)
                & (StudentSubject.is_active.is_(True)),
            )
            .distinct()
        )

    if principal.role != "teacher" and is_active is not None:
        query = query.filter(Student.is_active.is_(is_active))

    if semester:
        query = query.filter(func.upper(func.trim(Student.semester)) == semester.strip().upper())
    if section:
        query = query.filter(func.upper(func.trim(Student.section)) == section.strip().upper())

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (Student.student_id.ilike(term))
            | (Student.full_name.ilike(term))
            | (Student.email.ilike(term))
        )
    if department:
        query = query.filter(Student.department.ilike(f"%{department.strip()}%"))

    students = query.order_by(Student.created_at.desc()).all()
    student_pks = [st.id for st in students]
    counts = dict(
        db.query(FaceEmbedding.student_pk, func.count(FaceEmbedding.id))
        .group_by(FaceEmbedding.student_pk)
        .all()
    )
    subj_map = _get_enrolled_subjects_map(
        db, student_pks, restrict_subject_ids=restrict_subject_ids
    )

    items = [
        _serialize_student(st, int(counts.get(st.id, 0)), subj_map.get(st.id, []))
        for st in students
    ]
    return StudentListResponse(items=items, total=len(items))


@router.get("/semesters", response_model=SemesterOptionsResponse)
def list_available_semesters(
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Fetch distinct active semesters from the central Student database (scoped to authorized sections for teachers)."""
    query = db.query(Student.semester).filter(Student.is_active.is_(True))
    if principal.role == "teacher" and principal.teacher is not None:
        authorized_sections = get_authorized_sections_for_teacher(db, principal.teacher)
        if not authorized_sections:
            return SemesterOptionsResponse(semesters=[])
        query = query.filter(func.upper(func.trim(Student.section)).in_(authorized_sections))

    raw_rows = query.distinct().all()
    seen: dict[str, str] = {}
    for (raw_sem,) in raw_rows:
        clean = (raw_sem or "").strip()
        if clean and clean.upper() not in seen:
            seen[clean.upper()] = clean

    def _sem_sort_key(val: str) -> tuple[int, str]:
        return (0, f"{int(val):06d}") if val.isdigit() else (1, val.upper())

    semesters = sorted(seen.values(), key=_sem_sort_key)
    return SemesterOptionsResponse(semesters=semesters)


@router.get("/sections-by-semester", response_model=SectionsBySemesterResponse)
def list_sections_by_semester(
    semester: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Fetch sections belonging to a selected semester from the central Student database."""
    clean_sem = semester.strip()
    if not clean_sem:
        return SectionsBySemesterResponse(sections=[])

    query = db.query(Student.section).filter(
        Student.is_active.is_(True),
        func.upper(func.trim(Student.semester)) == clean_sem.upper(),
    )
    if principal.role == "teacher" and principal.teacher is not None:
        authorized_sections = get_authorized_sections_for_teacher(db, principal.teacher)
        if not authorized_sections:
            return SectionsBySemesterResponse(sections=[])
        query = query.filter(func.upper(func.trim(Student.section)).in_(authorized_sections))

    raw_rows = query.distinct().all()
    configured_options = get_section_options(db)
    seen: dict[str, str] = {}
    for (raw_sec,) in raw_rows:
        clean = (raw_sec or "").strip()
        if clean and clean.upper() not in seen:
            seen[clean.upper()] = canonicalize_section(clean, configured_options)

    sections = sorted(seen.values(), key=lambda s: s.upper())
    return SectionsBySemesterResponse(sections=sections)


@router.get("/central", response_model=StudentListResponse)
def list_central_students(
    semester: str = Query(..., min_length=1),
    section: str = Query(..., min_length=1),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Fetch students from the central Admin database filtered by semester and section."""
    clean_sem = semester.strip()
    clean_sec = section.strip()
    restrict_subject_ids: Optional[set[int]] = None

    if principal.role == "teacher" and principal.teacher is not None:
        authorized_ids = get_authorized_subject_ids(db, principal.teacher)
        if not authorized_ids:
            return StudentListResponse(items=[], total=0)
        authorized_sections = get_authorized_sections_for_teacher(db, principal.teacher)
        if clean_sec.upper() not in authorized_sections:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: you are not authorized to view students in section '{clean_sec}'.",
            )
        restrict_subject_ids = authorized_ids

    query = db.query(Student).filter(
        Student.is_active.is_(True),
        func.upper(func.trim(Student.semester)) == clean_sem.upper(),
        func.upper(func.trim(Student.section)) == clean_sec.upper(),
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            (Student.student_id.ilike(term))
            | (Student.full_name.ilike(term))
            | (Student.email.ilike(term))
        )

    students = query.order_by(Student.full_name.asc(), Student.student_id.asc()).all()
    student_pks = [st.id for st in students]
    counts = dict(
        db.query(FaceEmbedding.student_pk, func.count(FaceEmbedding.id))
        .group_by(FaceEmbedding.student_pk)
        .all()
    )
    subj_map = _get_enrolled_subjects_map(
        db, student_pks, restrict_subject_ids=restrict_subject_ids
    )
    items = [
        _serialize_student(st, int(counts.get(st.id, 0)), subj_map.get(st.id, []))
        for st in students
    ]
    return StudentListResponse(items=items, total=len(items))


@router.get("/sections", response_model=SectionOptionsResponse)
def list_section_options(
    db: Session = Depends(get_db),
    _principal: AuthPrincipal = Depends(get_current_user),
):
    """Return configurable Section (SEC) dropdown options."""
    return SectionOptionsResponse(options=get_section_options(db))


@router.put("/sections", response_model=SectionOptionsResponse)
def update_section_options(
    payload: SectionOptionsUpdate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Allow Admin to add or modify configurable Section (SEC) dropdown options."""
    try:
        saved = save_section_options(db, payload.options)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err
    return SectionOptionsResponse(options=saved)


@router.post("/check-pose", response_model=PoseCheckResponse)
def check_student_face_pose(
    payload: PoseCheckRequest,
    db: Session = Depends(get_db),
    _principal: AuthPrincipal = Depends(get_current_user),
):
    """Evaluate webcam frame for single-face presence and requested 5-direction head pose."""
    ai_cfg = get_runtime_ai_settings(db)
    engine = get_face_engine()
    try:
        pose_res = engine.check_registration_pose(
            image_base64=payload.image_base64,
            target_direction=payload.target_direction,
            min_face_size_px=ai_cfg["min_face_size_px"],
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err

    return PoseCheckResponse(
        faces_detected=pose_res.faces_detected,
        pose_matched=pose_res.pose_matched,
        detected_direction=pose_res.detected_direction,
        target_direction=pose_res.target_direction,
        yaw_deg=pose_res.yaw_deg,
        pitch_deg=pose_res.pitch_deg,
        roll_deg=pose_res.roll_deg,
        quality_score=pose_res.quality_score,
        status=pose_res.status,
        message=pose_res.message,
    )


@router.get("/{student_pk}", response_model=StudentOut)
def get_student(
    student_pk: int,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    if principal.role == "teacher" and principal.teacher is not None:
        authorized_ids, student, _ = _authorize_teacher_student_access(
            db, principal.teacher, student_pk
        )
        return _serialize_single_student(db, student, restrict_subject_ids=authorized_ids)

    student = db.query(Student).filter(Student.id == student_pk).first()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    return _serialize_single_student(db, student)


@router.post("", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    clean_sid = payload.student_id.strip()
    clean_email = payload.email.strip().lower()

    if principal.role == "teacher" and principal.teacher is not None:
        teacher = principal.teacher
        authorized_ids = get_authorized_subject_ids(db, teacher)
        if not authorized_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No active subject assignment found for your account. Contact Administrator.",
            )

        requested_sids: List[int] = []
        if payload.subject_ids is not None:
            for sid in payload.subject_ids:
                if sid not in authorized_ids:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied: teachers can only enroll students in their assigned subjects.",
                    )
                if sid not in requested_sids:
                    requested_sids.append(sid)
        if payload.subject_id is not None:
            authorize_teacher_subject(db, teacher, subject_id=payload.subject_id)
            if payload.subject_id not in requested_sids:
                requested_sids.append(payload.subject_id)

        if not requested_sids:
            default_subj = authorize_teacher_subject(db, teacher)
            requested_sids = [default_subj.id]

        target_subjects = (
            db.query(Subject)
            .filter(Subject.id.in_(requested_sids), Subject.is_active.is_(True))
            .all()
        )
        target_subj_names = ", ".join(s.name for s in target_subjects)

        existing_sid = (
            db.query(Student)
            .filter(func.upper(Student.student_id) == clean_sid.upper())
            .first()
        )
        if existing_sid is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Student ID '{clean_sid}' already exists. Duplicate student registration is not allowed.",
            )

        existing_email = (
            db.query(Student).filter(func.lower(Student.email) == clean_email).first()
        )
        if existing_email is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Email '{clean_email}' is already registered to another student.",
            )

        clean_sec = payload.section.strip()
        authorized_sections = get_authorized_sections_for_teacher(db, teacher)
        if clean_sec.upper() not in authorized_sections:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: you are not authorized to add students to section '{clean_sec}'.",
            )
        section_options = get_section_options(db)
        canonical_sec = canonicalize_section(clean_sec, section_options)
        ensure_section_exists(db, canonical_sec)
        clean_sem = payload.semester.strip()
        student = Student(
            student_id=clean_sid,
            full_name=payload.full_name.strip(),
            department=payload.department.strip(),
            course=(payload.course or payload.department).strip(),
            semester=clean_sem,
            section=canonical_sec,
            email=clean_email,
            registration_date=payload.registration_date or get_local_today(),
            biometric_consent=payload.biometric_consent,
            consent_timestamp=datetime.now(timezone.utc) if payload.biometric_consent else None,
            is_active=True,
        )
        db.add(student)
        db.flush()
        db.add(StudentSection(student_pk=student.id, semester=clean_sem, section=canonical_sec))
        for subj in target_subjects:
            db.add(
                StudentSubject(
                    student_pk=student.id,
                    subject_id=subj.id,
                    semester=clean_sem,
                    section=canonical_sec,
                    enrolled_by=teacher.teacher_id,
                    is_active=True,
                )
            )
        record_audit_log(
            db,
            actor_role="teacher",
            actor_id=teacher.teacher_id,
            action="ADD_STUDENT",
            target_type="student",
            target_id=student.student_id,
            subject_id=target_subjects[0].id,
            details=f"Created student {student.full_name} ({student.student_id}) in {target_subj_names}",
        )
        db.commit()
        db.refresh(student)
        return _serialize_single_student(
            db, student, restrict_subject_ids=authorized_ids
        )

    # Admin path: strict duplicate checks preserved, optional multi-subject enrollment
    if db.query(Student).filter(func.upper(Student.student_id) == clean_sid.upper()).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Student ID '{clean_sid}' already exists.",
        )
    if db.query(Student).filter(func.lower(Student.email) == clean_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Email '{clean_email}' is already registered.",
        )

    section_options = get_section_options(db)
    canonical_sec = canonicalize_section(payload.section, section_options)
    ensure_section_exists(db, canonical_sec)
    clean_sem = payload.semester.strip()
    student = Student(
        student_id=clean_sid,
        full_name=payload.full_name.strip(),
        department=payload.department.strip(),
        course=(payload.course or payload.department).strip(),
        semester=clean_sem,
        section=canonical_sec,
        email=clean_email,
        registration_date=payload.registration_date or get_local_today(),
        biometric_consent=payload.biometric_consent,
        consent_timestamp=datetime.now(timezone.utc) if payload.biometric_consent else None,
        is_active=True,
    )
    db.add(student)
    db.flush()
    db.add(StudentSection(student_pk=student.id, semester=clean_sem, section=canonical_sec))

    admin_subj_ids = list(payload.subject_ids or [])
    if payload.subject_id is not None and payload.subject_id not in admin_subj_ids:
        admin_subj_ids.append(payload.subject_id)
    if admin_subj_ids:
        valid_subjs = (
            db.query(Subject)
            .filter(Subject.id.in_(set(admin_subj_ids)), Subject.is_active.is_(True))
            .all()
        )
        for subj in valid_subjs:
            db.add(
                StudentSubject(
                    student_pk=student.id,
                    subject_id=subj.id,
                    semester=clean_sem,
                    section=canonical_sec,
                    enrolled_by=principal.identifier,
                    is_active=True,
                )
            )

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=principal.identifier,
        action="ADD_STUDENT",
        target_type="student",
        target_id=student.student_id,
        details=f"Admin registered student {student.full_name} ({student.student_id})",
    )
    db.commit()
    db.refresh(student)
    return _serialize_single_student(db, student)


@router.post("/enroll-existing", response_model=StudentOut)
def enroll_existing_student_in_subject(
    payload: EnrollExistingStudentRequest,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Associate an existing student with a subject without duplicating student profile."""
    clean_sid = payload.student_id.strip()
    restrict_subject_ids: Optional[set[int]] = None

    if principal.role == "teacher" and principal.teacher is not None:
        teacher = principal.teacher
        authorized_ids = get_authorized_subject_ids(db, teacher)
        target_subject = authorize_teacher_subject(db, teacher, subject_id=payload.subject_id)
        if not payload.email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Registered student email is required alongside Student ID.",
            )
        clean_email = payload.email.strip().lower()
        student = (
            db.query(Student)
            .filter(
                func.upper(Student.student_id) == clean_sid.upper(),
                func.lower(Student.email) == clean_email,
            )
            .first()
        )
        if student is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No existing student found matching that Student ID and Email.",
            )
        restrict_subject_ids = authorized_ids
        actor_role = "teacher"
        actor_id = teacher.teacher_id
    else:
        if payload.subject_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="subject_id is required.",
            )
        target_subject = (
            db.query(Subject)
            .filter(Subject.id == payload.subject_id, Subject.is_active.is_(True))
            .first()
        )
        if target_subject is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
        student = (
            db.query(Student)
            .filter(func.upper(Student.student_id) == clean_sid.upper())
            .first()
        )
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
        actor_role = "admin"
        actor_id = principal.identifier

    enroll_sem = (payload.semester or student.semester).strip()
    enroll_sec = canonicalize_section(payload.section or student.section, get_section_options(db))

    existing_enroll = (
        db.query(StudentSubject)
        .filter(
            StudentSubject.student_pk == student.id,
            StudentSubject.subject_id == target_subject.id,
        )
        .first()
    )
    if existing_enroll is not None and existing_enroll.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Student '{student.student_id}' is already enrolled in {target_subject.name}.",
        )
    if existing_enroll is not None:
        existing_enroll.is_active = True
        existing_enroll.removed_at = None
        existing_enroll.removed_by = None
        existing_enroll.enrolled_by = actor_id
        existing_enroll.enrolled_at = datetime.now(timezone.utc)
        existing_enroll.semester = enroll_sem
        existing_enroll.section = enroll_sec
    else:
        db.add(
            StudentSubject(
                student_pk=student.id,
                subject_id=target_subject.id,
                semester=enroll_sem,
                section=enroll_sec,
                enrolled_by=actor_id,
                is_active=True,
            )
        )
    student.is_active = True
    record_audit_log(
        db,
        actor_role=actor_role,
        actor_id=actor_id,
        action="ENROLL_EXISTING_STUDENT",
        target_type="student",
        target_id=student.student_id,
        subject_id=target_subject.id,
        details=f"Enrolled existing student {student.full_name} ({student.student_id}) in {target_subject.name}",
    )
    db.commit()
    db.refresh(student)
    return _serialize_single_student(
        db,
        student,
        restrict_subject_ids=restrict_subject_ids,
    )


@router.post("/{student_pk}/add-to-my-students", response_model=StudentOut)
def add_existing_student_to_teacher(
    student_pk: int,
    payload: Optional[AssignTeacherStudentRequest] = None,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Associate an existing student from the central Admin database with the current teacher's records."""
    if principal.role != "teacher" or principal.teacher is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers can add students to teacher records.",
        )

    teacher = principal.teacher
    authorized_ids = get_authorized_subject_ids(db, teacher)
    requested_subject_id = payload.subject_id if payload is not None else None
    target_subject = authorize_teacher_subject(db, teacher, subject_id=requested_subject_id)

    student = db.query(Student).filter(Student.id == student_pk).first()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    if not student.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: student account is inactive.",
        )

    authorized_sections = get_authorized_sections_for_teacher(
        db, teacher, subject_id=target_subject.id
    )
    if (student.section or "").strip().upper() not in authorized_sections:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: you are not authorized to add students from section '{student.section}'.",
        )

    enroll_sem = (student.semester or "").strip()
    enroll_sec = canonicalize_section(student.section, get_section_options(db))

    existing_enroll = (
        db.query(StudentSubject)
        .filter(
            StudentSubject.student_pk == student.id,
            StudentSubject.subject_id == target_subject.id,
        )
        .first()
    )
    if existing_enroll is not None and existing_enroll.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Student '{student.student_id}' is already in your records for {target_subject.name}.",
        )

    if existing_enroll is not None:
        existing_enroll.is_active = True
        existing_enroll.removed_at = None
        existing_enroll.removed_by = None
        existing_enroll.enrolled_by = teacher.teacher_id
        existing_enroll.enrolled_at = datetime.now(timezone.utc)
        existing_enroll.semester = enroll_sem
        existing_enroll.section = enroll_sec
    else:
        db.add(
            StudentSubject(
                student_pk=student.id,
                subject_id=target_subject.id,
                semester=enroll_sem,
                section=enroll_sec,
                enrolled_by=teacher.teacher_id,
                is_active=True,
            )
        )

    record_audit_log(
        db,
        actor_role="teacher",
        actor_id=teacher.teacher_id,
        action="ADD_STUDENT_TO_TEACHER",
        target_type="student",
        target_id=student.student_id,
        subject_id=target_subject.id,
        details=f"Added existing central student {student.full_name} ({student.student_id}) to {target_subject.name}",
    )
    db.commit()
    db.refresh(student)
    return _serialize_single_student(db, student, restrict_subject_ids=authorized_ids)


@router.put("/{student_pk}", response_model=StudentOut)
def update_student(
    student_pk: int,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    restrict_subject_ids: Optional[set[int]] = None
    teacher_enrollments: List[StudentSubject] = []
    if principal.role == "teacher" and principal.teacher is not None:
        authorized_ids, student, teacher_enrollments = _authorize_teacher_student_access(
            db, principal.teacher, student_pk
        )
        restrict_subject_ids = authorized_ids
        if payload.subject_ids is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: teachers cannot reassign student subjects.",
            )
    else:
        student = db.query(Student).filter(Student.id == student_pk).first()
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    if payload.email is not None:
        clean_email = payload.email.strip().lower()
        conflict = (
            db.query(Student)
            .filter(func.lower(Student.email) == clean_email, Student.id != student_pk)
            .first()
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Email '{clean_email}' is already used by another student.",
            )
        student.email = clean_email

    if payload.full_name is not None:
        student.full_name = payload.full_name.strip()
    if payload.department is not None:
        student.department = payload.department.strip()
    if payload.course is not None:
        student.course = payload.course.strip()
    if payload.semester is not None:
        student.semester = payload.semester.strip()
    if payload.section is not None:
        if principal.role == "teacher" and principal.teacher is not None:
            clean_sec = payload.section.strip()
            authorized_sections = get_authorized_sections_for_teacher(db, principal.teacher)
            if clean_sec.upper() not in authorized_sections:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access denied: you are not authorized to assign students to section '{clean_sec}'.",
                )
            student.section = canonicalize_section(clean_sec, get_section_options(db))
            ensure_section_exists(db, student.section)
        else:
            student.section = canonicalize_section(payload.section, get_section_options(db))
            ensure_section_exists(db, student.section)
    if payload.registration_date is not None:
        student.registration_date = payload.registration_date
    if payload.is_active is not None:
        if principal.role == "teacher":
            if payload.is_active is False:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Teachers remove students from their subject rather than globally deactivating accounts.",
                )
        else:
            student.is_active = payload.is_active
    if payload.biometric_consent is not None:
        student.biometric_consent = payload.biometric_consent
        student.consent_timestamp = (
            datetime.now(timezone.utc) if payload.biometric_consent else None
        )

    if principal.role == "admin" and payload.subject_ids is not None:
        target_ids = set(payload.subject_ids)
        existing_rows = (
            db.query(StudentSubject).filter(StudentSubject.student_pk == student.id).all()
        )
        existing_by_subj = {r.subject_id: r for r in existing_rows}
        now_utc = datetime.now(timezone.utc)
        for sid, row in existing_by_subj.items():
            if sid in target_ids:
                row.is_active = True
                row.removed_at = None
                row.removed_by = None
                row.semester = student.semester
                row.section = student.section
            elif row.is_active:
                row.is_active = False
                row.removed_at = now_utc
                row.removed_by = principal.identifier
        for sid in target_ids:
            if sid not in existing_by_subj:
                subj = (
                    db.query(Subject)
                    .filter(Subject.id == sid, Subject.is_active.is_(True))
                    .first()
                )
                if subj is not None:
                    db.add(
                        StudentSubject(
                            student_pk=student.id,
                            subject_id=sid,
                            semester=student.semester,
                            section=student.section,
                            enrolled_by=principal.identifier,
                            is_active=True,
                        )
                    )
    else:
        rows_to_sync = (
            teacher_enrollments
            if principal.role == "teacher"
            else db.query(StudentSubject)
            .filter(StudentSubject.student_pk == student.id, StudentSubject.is_active.is_(True))
            .all()
        )
        for row in rows_to_sync:
            row.semester = student.semester
            row.section = student.section

    membership = (
        db.query(StudentSection).filter(StudentSection.student_pk == student.id).first()
    )
    if membership is None:
        db.add(
            StudentSection(
                student_pk=student.id,
                semester=student.semester,
                section=student.section,
            )
        )
    else:
        membership.semester = student.semester
        membership.section = student.section

    if principal.role == "teacher" and principal.teacher is not None:
        record_audit_log(
            db,
            actor_role="teacher",
            actor_id=principal.teacher.teacher_id,
            action="UPDATE_STUDENT",
            target_type="student",
            target_id=student.student_id,
            subject_id=teacher_enrollments[0].subject_id if teacher_enrollments else None,
            details=f"Updated details for student {student.full_name} ({student.student_id})",
        )
    else:
        record_audit_log(
            db,
            actor_role="admin",
            actor_id=principal.identifier,
            action="UPDATE_STUDENT",
            target_type="student",
            target_id=student.student_id,
            details=f"Admin updated details for student {student.full_name} ({student.student_id})",
        )

    db.commit()
    db.refresh(student)
    return _serialize_single_student(db, student, restrict_subject_ids=restrict_subject_ids)


@router.delete("/{student_pk}/enrollments/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_student_subject_enrollment(
    student_pk: int,
    subject_id: int,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Remove a student's enrollment from a specific subject while preserving profile & attendance history."""
    if principal.role == "teacher" and principal.teacher is not None:
        _, student, enrollments = _authorize_teacher_student_access(
            db, principal.teacher, student_pk, subject_id=subject_id
        )
        enrollment = enrollments[0]
    else:
        student = db.query(Student).filter(Student.id == student_pk).first()
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
        enrollment = (
            db.query(StudentSubject)
            .options(joinedload(StudentSubject.subject))
            .filter(
                StudentSubject.student_pk == student.id,
                StudentSubject.subject_id == subject_id,
                StudentSubject.is_active.is_(True),
            )
            .first()
        )
        if enrollment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active subject enrollment not found for this student.",
            )

    enrollment.is_active = False
    enrollment.removed_at = datetime.now(timezone.utc)
    enrollment.removed_by = principal.identifier
    subj_name = enrollment.subject.name if enrollment.subject else str(subject_id)
    record_audit_log(
        db,
        actor_role=principal.role,
        actor_id=principal.identifier,
        action="REMOVE_STUDENT_FROM_SUBJECT",
        target_type="student",
        target_id=student.student_id,
        subject_id=subject_id,
        details=f"Removed student {student.full_name} ({student.student_id}) from {subj_name}; attendance history preserved",
    )
    db.commit()


@router.delete("/{student_pk}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(
    student_pk: int,
    subject_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    if principal.role == "teacher" and principal.teacher is not None:
        _, student, enrollments = _authorize_teacher_student_access(
            db, principal.teacher, student_pk, subject_id=subject_id
        )
        if subject_id is None and len(enrollments) > 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Student is enrolled in multiple subjects you teach. Specify subject_id to remove.",
            )
        enrollment = enrollments[0]
        # Soft-remove ONLY from this teacher's subject; preserve Student profile & attendance history
        enrollment.is_active = False
        enrollment.removed_at = datetime.now(timezone.utc)
        enrollment.removed_by = principal.teacher.teacher_id
        subj_name = enrollment.subject.name if enrollment.subject else str(enrollment.subject_id)
        record_audit_log(
            db,
            actor_role="teacher",
            actor_id=principal.teacher.teacher_id,
            action="REMOVE_STUDENT_FROM_SUBJECT",
            target_type="student",
            target_id=student.student_id,
            subject_id=enrollment.subject_id,
            details=f"Removed student {student.full_name} ({student.student_id}) from {subj_name}; attendance history preserved",
        )
        db.commit()
        return

    student = db.query(Student).filter(Student.id == student_pk).first()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    student_id = student.student_id
    full_name = student.full_name
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=principal.identifier,
        action="DELETE_STUDENT",
        target_type="student",
        target_id=student_id,
        details=f"Admin permanently deleted student {full_name} ({student_id})",
    )
    db.delete(student)
    db.commit()
    _purge_student_biometric_files(student_id)


@router.post("/{student_pk}/enroll-faces", response_model=FaceEnrollResponse)
def enroll_student_faces(
    student_pk: int,
    payload: FaceEnrollRequest,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    teacher_subject_id: Optional[int] = None
    if principal.role == "teacher" and principal.teacher is not None:
        _, student, enrollments = _authorize_teacher_student_access(
            db, principal.teacher, student_pk
        )
        teacher_subject_id = enrollments[0].subject_id if enrollments else None
    else:
        student = db.query(Student).filter(Student.id == student_pk).first()
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    if not payload.consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit student biometric consent is required before saving face embeddings.",
        )

    settings = get_settings()
    ai_cfg = get_runtime_ai_settings(db)

    norm_directions: Optional[list[str]] = None
    if payload.directions is not None:
        norm_directions = [d.strip().upper() for d in payload.directions]
        if len(norm_directions) != len(payload.images_base64):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Number of directions must match number of captured face images.",
            )
        if len(norm_directions) != len(VALID_DIRECTIONS) or set(norm_directions) != set(VALID_DIRECTIONS):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Guided registration requires exactly one sample for each of: FRONT, UP, DOWN, LEFT, RIGHT.",
            )

    if payload.replace_existing:
        db.query(FaceEmbedding).filter(FaceEmbedding.student_pk == student.id).delete()
        _purge_student_biometric_files(student.student_id)
        db.flush()

    existing_count = (
        db.query(func.count(FaceEmbedding.id))
        .filter(FaceEmbedding.student_pk == student.id)
        .scalar()
        or 0
    )
    available_slots = settings.max_face_samples_per_student - int(existing_count)
    if available_slots <= 0 or (norm_directions is not None and available_slots < len(norm_directions)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Maximum {settings.max_face_samples_per_student} samples already stored for "
                "this student. Enable 'replace existing' or clear biometrics first."
            ),
        )

    engine = get_face_engine()
    try:
        eval_results = engine.evaluate_enrollment_samples(
            payload.images_base64[:available_slots],
            min_face_size_px=ai_cfg["min_face_size_px"],
            directions=norm_directions,
        )
    except ValueError as err:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err

    if norm_directions is not None and any(not r.accepted for r in eval_results):
        db.rollback()
        failed_msgs = "; ".join(
            f"{r.pose_direction or f'Sample #{r.sample_index + 1}'}: {r.message}"
            for r in eval_results
            if not r.accepted
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Guided pose validation failed — {failed_msgs}",
        )

    student_bio_dir = Path(settings.biometric_storage_dir) / student.student_id
    student_bio_dir.mkdir(parents=True, exist_ok=True)

    accepted = 0
    rejected = 0
    response_results: list[SampleResult] = []

    for res in eval_results:
        if res.accepted and res.embedding_bytes is not None and len(res.embedding_bytes) == 512 * 4:
            sample_path = None
            if res.aligned_crop_rgb is not None:
                filename = f"{uuid4().hex}.jpg"
                target = student_bio_dir / filename
                crop_bgr = cv2.cvtColor(res.aligned_crop_rgb, cv2.COLOR_RGB2BGR)
                cv2.imwrite(str(target), crop_bgr)
                sample_path = str(target)

            db.add(
                FaceEmbedding(
                    student_pk=student.id,
                    embedding_vector=res.embedding_bytes,
                    embedding_dim=512,
                    model_name=settings.face_recognition_model,
                    quality_score=res.quality_score,
                    pose_direction=res.pose_direction,
                    sample_image_path=sample_path,
                )
            )
            accepted += 1
        else:
            rejected += 1

        response_results.append(
            SampleResult(
                sample_index=res.sample_index,
                accepted=res.accepted and res.embedding_bytes is not None and len(res.embedding_bytes) == 512 * 4,
                quality_score=res.quality_score,
                pose_direction=res.pose_direction,
                message=res.message,
            )
        )

    if accepted > 0:
        student.biometric_consent = True
        if student.consent_timestamp is None:
            student.consent_timestamp = datetime.now(timezone.utc)
    if principal.role == "teacher" and principal.teacher is not None:
        record_audit_log(
            db,
            actor_role="teacher",
            actor_id=principal.teacher.teacher_id,
            action="ENROLL_STUDENT_FACES",
            target_type="student",
            target_id=student.student_id,
            subject_id=teacher_subject_id,
            details=f"Enrolled {accepted} 512-D face embedding(s) for {student.full_name} ({student.student_id})",
        )
    elif accepted > 0:
        record_audit_log(
            db,
            actor_role="admin",
            actor_id=principal.identifier,
            action="ENROLL_STUDENT_FACES",
            target_type="student",
            target_id=student.student_id,
            details=f"Admin enrolled {accepted} 512-D face embedding(s) for {student.full_name} ({student.student_id})",
        )
    db.commit()

    total_stored = (
        db.query(func.count(FaceEmbedding.id))
        .filter(FaceEmbedding.student_pk == student.id)
        .scalar()
        or 0
    )

    return FaceEnrollResponse(
        student_id=student.student_id,
        full_name=student.full_name,
        accepted_samples=accepted,
        rejected_samples=rejected,
        total_stored_embeddings=int(total_stored),
        results=response_results,
    )


@router.delete("/{student_pk}/biometrics")
def delete_student_biometrics(
    student_pk: int,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    teacher_subject_id: Optional[int] = None
    if principal.role == "teacher" and principal.teacher is not None:
        _, student, enrollments = _authorize_teacher_student_access(
            db, principal.teacher, student_pk
        )
        teacher_subject_id = enrollments[0].subject_id if enrollments else None
    else:
        student = db.query(Student).filter(Student.id == student_pk).first()
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    deleted_count = (
        db.query(FaceEmbedding).filter(FaceEmbedding.student_pk == student.id).delete()
    )
    student.biometric_consent = False
    student.consent_timestamp = None
    if principal.role == "teacher" and principal.teacher is not None:
        record_audit_log(
            db,
            actor_role="teacher",
            actor_id=principal.teacher.teacher_id,
            action="CLEAR_STUDENT_BIOMETRICS",
            target_type="student",
            target_id=student.student_id,
            subject_id=teacher_subject_id,
            details=f"Cleared {deleted_count} biometric embedding(s) for {student.full_name} ({student.student_id})",
        )
    else:
        record_audit_log(
            db,
            actor_role="admin",
            actor_id=principal.identifier,
            action="CLEAR_STUDENT_BIOMETRICS",
            target_type="student",
            target_id=student.student_id,
            details=f"Admin cleared {deleted_count} biometric embedding(s) for {student.full_name} ({student.student_id})",
        )
    db.commit()
    _purge_student_biometric_files(student.student_id)

    return {
        "message": f"Deleted {deleted_count} biometric embedding(s) for {student.full_name}.",
        "deleted_embeddings": deleted_count,
    }
