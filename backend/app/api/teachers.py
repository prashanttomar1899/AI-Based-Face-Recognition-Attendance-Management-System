"""Admin-only Teacher Registration, Assignment (1 Teacher = 1 Subject), and Lifecycle routes."""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import (
    generate_next_teacher_id,
    record_audit_log,
    resolve_subject_for_assignment,
    serialize_teacher,
)
from app.core.security import (
    generate_temporary_password,
    get_current_admin,
    hash_password,
)
from app.db.database import get_db
from app.db.models import Admin, AuditLog, Subject, Teacher, TeacherAssignment, TeacherSubject
from app.schemas.teacher import (
    AuditLogListResponse,
    AuditLogOut,
    NextTeacherIdResponse,
    TeacherCreate,
    TeacherCreateResponse,
    TeacherListResponse,
    TeacherOut,
    TeacherPasswordResetResponse,
    TeacherUpdate,
)

router = APIRouter(prefix="/api/teachers", tags=["Teachers"])


@router.get("/next-id", response_model=NextTeacherIdResponse)
def preview_next_teacher_id(
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Return next auto-generated unique Teacher ID and suggested temporary password."""
    return NextTeacherIdResponse(
        next_teacher_id=generate_next_teacher_id(db),
        suggested_temporary_password=generate_temporary_password(12),
    )


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    actor_role: Optional[str] = Query(None),
    actor_id: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin-only endpoint to audit teacher and system actions."""
    query = db.query(AuditLog)
    if actor_role:
        query = query.filter(func.lower(AuditLog.actor_role) == actor_role.strip().lower())
    if actor_id:
        query = query.filter(AuditLog.actor_id.ilike(f"%{actor_id.strip()}%"))
    if action:
        query = query.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    total = query.count()
    items = query.order_by(AuditLog.timestamp.desc()).offset(offset).limit(limit).all()
    return AuditLogListResponse(
        items=[AuditLogOut.model_validate(item) for item in items],
        total=total,
    )


def _resolve_requested_subjects(
    db: Session,
    *,
    subject_ids: Optional[List[int]] = None,
    subject_names: Optional[List[str]] = None,
    subject_id: Optional[int] = None,
    subject_name: Optional[str] = None,
    subject_code: Optional[str] = None,
) -> List[Subject]:
    resolved: List[Subject] = []
    seen_ids: set[int] = set()

    for sid in (subject_ids or []):
        if sid not in seen_ids:
            subj = resolve_subject_for_assignment(db, subject_id=sid, subject_name=None)
            seen_ids.add(subj.id)
            resolved.append(subj)

    for sname in (subject_names or []):
        clean = (sname or "").strip()
        if clean:
            subj = resolve_subject_for_assignment(db, subject_id=None, subject_name=clean)
            if subj.id not in seen_ids:
                seen_ids.add(subj.id)
                resolved.append(subj)

    if subject_id is not None or (subject_name and subject_name.strip()):
        subj = resolve_subject_for_assignment(
            db,
            subject_id=subject_id,
            subject_name=subject_name,
            subject_code=subject_code,
        )
        if subj.id not in seen_ids:
            seen_ids.add(subj.id)
            resolved.append(subj)

    return resolved


def _sync_teacher_subject_links(db: Session, teacher: Teacher, target_subjects: List[Subject]) -> None:
    """Replace active subject assignments for a teacher in both teacher_subjects and legacy table."""
    now = datetime.now(timezone.utc)
    target_ids = {s.id for s in target_subjects}

    existing_links = db.query(TeacherSubject).filter(TeacherSubject.teacher_pk == teacher.id).all()
    existing_by_sid = {lnk.subject_id: lnk for lnk in existing_links}

    for lnk in existing_links:
        if lnk.subject_id in target_ids:
            lnk.is_active = True
            lnk.unassigned_at = None
        elif lnk.is_active:
            lnk.is_active = False
            lnk.unassigned_at = now

    for subj in target_subjects:
        if subj.id not in existing_by_sid:
            db.add(
                TeacherSubject(
                    teacher_pk=teacher.id,
                    subject_id=subj.id,
                    is_active=True,
                )
            )

    # Keep legacy TeacherAssignment clean
    for la in db.query(TeacherAssignment).filter(
        TeacherAssignment.teacher_pk == teacher.id,
        TeacherAssignment.is_active.is_(True),
    ).all():
        la.is_active = False
        la.unassigned_at = now
    if target_subjects:
        db.add(
            TeacherAssignment(
                teacher_pk=teacher.id,
                subject_id=target_subjects[0].id,
                is_active=True,
            )
        )


@router.get("", response_model=TeacherListResponse)
def list_teachers(
    search: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    subject_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin-only listing of all registered teachers and their assigned subjects."""
    query = db.query(Teacher)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (Teacher.teacher_id.ilike(term))
            | (Teacher.full_name.ilike(term))
            | (Teacher.email.ilike(term))
        )
    if is_active is not None:
        query = query.filter(Teacher.is_active.is_(is_active))
    if subject_id is not None:
        query = query.join(
            TeacherSubject,
            (TeacherSubject.teacher_pk == Teacher.id)
            & (TeacherSubject.is_active.is_(True)),
        ).filter(TeacherSubject.subject_id == subject_id)

    teachers = query.order_by(Teacher.created_at.desc()).all()
    items = [serialize_teacher(db, t) for t in teachers]
    return TeacherListResponse(items=items, total=len(items))


@router.get("/{teacher_pk}", response_model=TeacherOut)
def get_teacher(
    teacher_pk: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found.")
    return serialize_teacher(db, teacher)


@router.post(
    "",
    response_model=TeacherCreateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin)],
)
def create_teacher(
    payload: TeacherCreate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin-only teacher registration with auto-generated ID, optional multi-subject assignment, and temp password."""
    clean_email = payload.email.strip().lower()
    if db.query(Teacher).filter(func.lower(Teacher.email) == clean_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Email '{clean_email}' is already registered to another teacher.",
        )

    if payload.teacher_id and payload.teacher_id.strip():
        clean_tid = payload.teacher_id.strip().upper()
        if db.query(Teacher).filter(func.upper(Teacher.teacher_id) == clean_tid).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Teacher ID '{clean_tid}' already exists.",
            )
    else:
        clean_tid = generate_next_teacher_id(db)

    subjects = _resolve_requested_subjects(
        db,
        subject_ids=payload.subject_ids,
        subject_names=payload.subject_names,
        subject_id=payload.subject_id,
        subject_name=payload.subject_name,
        subject_code=payload.subject_code,
    )

    temp_password = (
        payload.temporary_password.strip()
        if payload.temporary_password and payload.temporary_password.strip()
        else generate_temporary_password(12)
    )
    teacher = Teacher(
        teacher_id=clean_tid,
        full_name=payload.full_name.strip(),
        email=clean_email,
        password_hash=hash_password(temp_password),
        role="teacher",
        is_active=True,
        must_change_password=True,
    )
    db.add(teacher)
    db.flush()

    if subjects:
        _sync_teacher_subject_links(db, teacher, subjects)

    subject_label = ", ".join(s.name for s in subjects) if subjects else "No subjects assigned yet"
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="CREATE_TEACHER",
        target_type="teacher",
        target_id=clean_tid,
        subject_id=subjects[0].id if len(subjects) == 1 else None,
        details=f"Registered teacher {teacher.full_name} ({clean_tid}) assigned to: {subject_label}",
    )
    db.commit()
    db.refresh(teacher)

    return TeacherCreateResponse(
        teacher=serialize_teacher(db, teacher),
        temporary_password=temp_password,
        message=(
            f"Teacher {teacher.full_name} ({teacher.teacher_id}) registered ({subject_label}). "
            "Share the temporary password securely; password change is required on first login."
        ),
    )


@router.put("/{teacher_pk}", response_model=TeacherOut)
def update_teacher(
    teacher_pk: int,
    payload: TeacherUpdate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin-only update of teacher details, status, and multi-subject assignments."""
    teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found.")

    if payload.email is not None:
        clean_email = payload.email.strip().lower()
        conflict = (
            db.query(Teacher)
            .filter(func.lower(Teacher.email) == clean_email, Teacher.id != teacher_pk)
            .first()
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Email '{clean_email}' is already used by another teacher.",
            )
        teacher.email = clean_email

    if payload.full_name is not None:
        teacher.full_name = payload.full_name.strip()
    if payload.is_active is not None:
        teacher.is_active = payload.is_active

    multi_touched = payload.subject_ids is not None or payload.subject_names is not None
    single_touched = (
        payload.subject_id is not None
        or (payload.subject_name is not None and bool(payload.subject_name.strip()))
    )
    if multi_touched or single_touched:
        target_subjects = _resolve_requested_subjects(
            db,
            subject_ids=payload.subject_ids,
            subject_names=payload.subject_names,
            subject_id=payload.subject_id,
            subject_name=payload.subject_name,
            subject_code=payload.subject_code,
        )
        _sync_teacher_subject_links(db, teacher, target_subjects)
        subject_label = ", ".join(s.name for s in target_subjects) if target_subjects else "None"
        record_audit_log(
            db,
            actor_role="admin",
            actor_id=_admin.username,
            action="UPDATE_TEACHER_SUBJECT",
            target_type="teacher",
            target_id=teacher.teacher_id,
            subject_id=target_subjects[0].id if len(target_subjects) == 1 else None,
            details=f"Assigned subjects updated to: {subject_label}",
        )

    db.commit()
    db.refresh(teacher)
    return serialize_teacher(db, teacher)


@router.post("/{teacher_pk}/deactivate", response_model=TeacherOut)
def deactivate_teacher(
    teacher_pk: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found.")
    teacher.is_active = False
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="DEACTIVATE_TEACHER",
        target_type="teacher",
        target_id=teacher.teacher_id,
        details=f"Deactivated teacher {teacher.full_name} ({teacher.teacher_id})",
    )
    db.commit()
    db.refresh(teacher)
    return serialize_teacher(db, teacher)


@router.post("/{teacher_pk}/activate", response_model=TeacherOut)
def activate_teacher(
    teacher_pk: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found.")
    teacher.is_active = True
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="ACTIVATE_TEACHER",
        target_type="teacher",
        target_id=teacher.teacher_id,
        details=f"Activated teacher {teacher.full_name} ({teacher.teacher_id})",
    )
    db.commit()
    db.refresh(teacher)
    return serialize_teacher(db, teacher)


@router.post("/{teacher_pk}/reset-password", response_model=TeacherPasswordResetResponse)
def reset_teacher_password(
    teacher_pk: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin resets a teacher's password to a fresh secure temporary password."""
    teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found.")

    temp_password = generate_temporary_password(12)
    teacher.password_hash = hash_password(temp_password)
    teacher.must_change_password = True
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="RESET_TEACHER_PASSWORD",
        target_type="teacher",
        target_id=teacher.teacher_id,
        details=f"Admin reset password for teacher {teacher.full_name} ({teacher.teacher_id})",
    )
    db.commit()
    db.refresh(teacher)

    return TeacherPasswordResetResponse(
        teacher_id=teacher.teacher_id,
        full_name=teacher.full_name,
        email=teacher.email,
        temporary_password=temp_password,
        must_change_password=True,
        message=(
            f"Temporary password reset for {teacher.full_name} ({teacher.teacher_id}). "
            "Teacher must change it on next login."
        ),
    )


@router.delete("/{teacher_pk}")
def delete_teacher(
    teacher_pk: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin-only permanent deletion of a teacher account while preserving attendance history."""
    teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found.")

    tid = teacher.teacher_id
    tname = teacher.full_name

    # Nullify foreign keys explicitly so SQLite preserves attendance/session/log history safely
    from app.db.models import AttendanceRecord, AttendanceSession, RecognitionLog

    db.query(AttendanceRecord).filter(AttendanceRecord.teacher_pk == teacher_pk).update(
        {AttendanceRecord.teacher_pk: None}, synchronize_session=False
    )
    db.query(RecognitionLog).filter(RecognitionLog.teacher_pk == teacher_pk).update(
        {RecognitionLog.teacher_pk: None}, synchronize_session=False
    )
    db.query(AttendanceSession).filter(AttendanceSession.teacher_pk == teacher_pk).update(
        {AttendanceSession.teacher_pk: None}, synchronize_session=False
    )

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="DELETE_TEACHER",
        target_type="teacher",
        target_id=tid,
        details=f"Deleted teacher {tname} ({tid}); historical attendance records preserved.",
    )
    db.delete(teacher)
    db.commit()
    return {"message": f"Teacher '{tname}' ({tid}) deleted successfully."}
