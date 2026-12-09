"""Admin-only Subject management routes."""

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.deps import canonicalize_section, get_section_options, record_audit_log
from app.core.security import get_current_admin
from app.db.database import get_db
from app.db.models import (
    Admin,
    ArchivedSubject,
    AttendanceRecord,
    AttendanceSession,
    RecognitionLog,
    Student,
    StudentSubject,
    Subject,
    Teacher,
    TeacherAssignment,
    TeacherSubject,
)
from app.schemas.teacher import (
    AssignedTeacherBrief,
    SubjectCreate,
    SubjectListResponse,
    SubjectOut,
    SubjectTeachersUpdate,
    SubjectUpdate,
)

router = APIRouter(prefix="/api/subjects", tags=["Subjects"])


def _parse_sections_json(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        loaded = json.loads(raw)
        if isinstance(loaded, list):
            seen: set[str] = set()
            result: list[str] = []
            for item in loaded:
                clean = str(item).strip()
                if clean and clean.upper() not in seen:
                    seen.add(clean.upper())
                    result.append(clean)
            return result
    except json.JSONDecodeError:
        pass
    return []


def _normalize_associated_sections(db: Session, raw_sections: list[str]) -> list[str]:
    configured = get_section_options(db)
    seen: set[str] = set()
    normalized: list[str] = []
    for item in raw_sections:
        clean = str(item).strip()
        if not clean:
            continue
        canonical = canonicalize_section(clean, configured)
        if canonical.upper() not in seen:
            seen.add(canonical.upper())
            normalized.append(canonical)
    return normalized


def _serialize_subject(db: Session, subj: Subject) -> SubjectOut:
    enrollment_rows = (
        db.query(StudentSubject.semester, StudentSubject.section, Student.semester, Student.section)
        .join(Student, Student.id == StudentSubject.student_pk)
        .filter(
            StudentSubject.subject_id == subj.id,
            StudentSubject.is_active.is_(True),
            Student.is_active.is_(True),
        )
        .all()
    )
    stu_count = len(enrollment_rows)
    associated_sections = _parse_sections_json(subj.associated_sections)
    clean_subj_sem = (subj.semester or "").strip()

    sem_set = {
        (row[0] or row[2] or "").strip()
        for row in enrollment_rows
        if (row[0] or row[2] or "").strip()
    }
    if clean_subj_sem:
        sem_set.add(clean_subj_sem)
    semesters = sorted(sem_set)

    sec_set = {
        (row[1] or row[3] or "").strip()
        for row in enrollment_rows
        if (row[1] or row[3] or "").strip()
    }
    sec_set.update(associated_sections)
    sections = sorted(sec_set)

    teacher_links = (
        db.query(TeacherSubject)
        .join(Teacher, Teacher.id == TeacherSubject.teacher_pk)
        .options(joinedload(TeacherSubject.teacher))
        .filter(
            TeacherSubject.subject_id == subj.id,
            TeacherSubject.is_active.is_(True),
        )
        .order_by(Teacher.full_name.asc())
        .all()
    )
    assigned_teachers = [
        AssignedTeacherBrief(
            teacher_pk=lnk.teacher.id,
            teacher_id=lnk.teacher.teacher_id,
            full_name=lnk.teacher.full_name,
            is_active=lnk.teacher.is_active,
        )
        for lnk in teacher_links
        if lnk.teacher is not None
    ]
    attendance_count = (
        db.query(func.count(AttendanceRecord.id))
        .filter(AttendanceRecord.subject_id == subj.id)
        .scalar()
        or 0
    )
    return SubjectOut(
        id=subj.id,
        subject_code=subj.subject_code,
        name=subj.name,
        department=subj.department,
        semester=clean_subj_sem or None,
        associated_sections=associated_sections,
        is_active=subj.is_active,
        student_count=stu_count,
        teacher_count=len(assigned_teachers),
        attendance_count=int(attendance_count),
        assigned_teachers=assigned_teachers,
        semesters=semesters,
        sections=sections,
        created_at=subj.created_at,
    )


@router.get("", response_model=SubjectListResponse)
def list_subjects(
    active_only: bool = Query(False),
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    query = db.query(Subject)
    if active_only:
        query = query.filter(Subject.is_active.is_(True))
    items = query.order_by(Subject.name.asc()).all()
    return SubjectListResponse(
        items=[_serialize_subject(db, s) for s in items],
        total=len(items),
    )


@router.post("", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    clean_name = payload.name.strip()
    if db.query(Subject).filter(func.lower(Subject.name) == clean_name.lower()).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Subject '{clean_name}' already exists.",
        )

    clean_code = payload.subject_code.strip().upper() if payload.subject_code and payload.subject_code.strip() else None
    if clean_code and db.query(Subject).filter(func.upper(Subject.subject_code) == clean_code).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Subject code '{clean_code}' already exists.",
        )

    assoc_secs = _normalize_associated_sections(db, payload.associated_sections)
    clean_sem = payload.semester.strip() if payload.semester and payload.semester.strip() else None

    subj = Subject(
        name=clean_name,
        subject_code=clean_code,
        department=payload.department.strip() if payload.department and payload.department.strip() else None,
        semester=clean_sem,
        associated_sections=json.dumps(assoc_secs) if assoc_secs else None,
        is_active=True,
    )
    db.add(subj)
    db.flush()
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="CREATE_SUBJECT",
        target_type="subject",
        target_id=str(subj.id),
        subject_id=subj.id,
        details=f"Created subject '{subj.name}' ({clean_code or 'no code'})",
    )
    db.commit()
    db.refresh(subj)
    return _serialize_subject(db, subj)


@router.put("/{subject_id}", response_model=SubjectOut)
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if subj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    if payload.name is not None:
        clean_name = payload.name.strip()
        conflict = (
            db.query(Subject)
            .filter(func.lower(Subject.name) == clean_name.lower(), Subject.id != subject_id)
            .first()
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Subject '{clean_name}' already exists.",
            )
        subj.name = clean_name

    if payload.subject_code is not None:
        clean_code = payload.subject_code.strip().upper() or None
        if clean_code:
            code_conflict = (
                db.query(Subject)
                .filter(func.upper(Subject.subject_code) == clean_code, Subject.id != subject_id)
                .first()
            )
            if code_conflict:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Subject code '{clean_code}' is already in use.",
                )
        subj.subject_code = clean_code

    if payload.department is not None:
        subj.department = payload.department.strip() or None
    if payload.semester is not None:
        subj.semester = payload.semester.strip() or None
    if payload.associated_sections is not None:
        assoc_secs = _normalize_associated_sections(db, payload.associated_sections)
        subj.associated_sections = json.dumps(assoc_secs) if assoc_secs else None
    if payload.is_active is not None:
        subj.is_active = payload.is_active

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="UPDATE_SUBJECT",
        target_type="subject",
        target_id=str(subj.id),
        subject_id=subj.id,
        details=f"Updated subject '{subj.name}' (active={subj.is_active})",
    )
    db.commit()
    db.refresh(subj)
    return _serialize_subject(db, subj)


@router.put("/{subject_id}/teachers", response_model=SubjectOut)
def update_subject_teachers(
    subject_id: int,
    payload: SubjectTeachersUpdate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin-only assignment/unassignment of teachers for a subject, preserving attendance history."""
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if subj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    target_pks = set(payload.teacher_pks or [])
    if target_pks:
        found_teachers = db.query(Teacher).filter(Teacher.id.in_(target_pks)).all()
        if len(found_teachers) != len(target_pks):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more selected teachers were not found.",
            )

    now = datetime.now(timezone.utc)
    existing_links = db.query(TeacherSubject).filter(TeacherSubject.subject_id == subject_id).all()
    existing_by_tpk = {lnk.teacher_pk: lnk for lnk in existing_links}

    for lnk in existing_links:
        if lnk.teacher_pk in target_pks:
            lnk.is_active = True
            lnk.unassigned_at = None
        elif lnk.is_active:
            lnk.is_active = False
            lnk.unassigned_at = now

    for tpk in target_pks:
        if tpk not in existing_by_tpk:
            db.add(
                TeacherSubject(
                    teacher_pk=tpk,
                    subject_id=subject_id,
                    is_active=True,
                )
            )

    # Keep legacy TeacherAssignment clean
    for la in db.query(TeacherAssignment).filter(
        TeacherAssignment.subject_id == subject_id,
        TeacherAssignment.is_active.is_(True),
    ).all():
        if la.teacher_pk not in target_pks:
            la.is_active = False
            la.unassigned_at = now

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="UPDATE_SUBJECT_TEACHERS",
        target_type="subject",
        target_id=str(subj.id),
        subject_id=subj.id,
        details=f"Updated teacher assignments for '{subj.name}' (count={len(target_pks)})",
    )
    db.commit()
    db.refresh(subj)
    return _serialize_subject(db, subj)


@router.delete("/{subject_id}/teachers/{teacher_pk}", response_model=SubjectOut)
def remove_teacher_from_subject(
    subject_id: int,
    teacher_pk: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Admin-only removal of a teacher assignment from a subject while preserving attendance history."""
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if subj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
    if teacher is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Teacher not found.")

    now = datetime.now(timezone.utc)
    lnk = (
        db.query(TeacherSubject)
        .filter(
            TeacherSubject.subject_id == subject_id,
            TeacherSubject.teacher_pk == teacher_pk,
            TeacherSubject.is_active.is_(True),
        )
        .first()
    )
    if lnk is not None:
        lnk.is_active = False
        lnk.unassigned_at = now

    for la in (
        db.query(TeacherAssignment)
        .filter(
            TeacherAssignment.subject_id == subject_id,
            TeacherAssignment.teacher_pk == teacher_pk,
            TeacherAssignment.is_active.is_(True),
        )
        .all()
    ):
        la.is_active = False
        la.unassigned_at = now

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="REMOVE_SUBJECT_TEACHER",
        target_type="subject",
        target_id=str(subj.id),
        subject_id=subj.id,
        details=f"Removed subject '{subj.name}' from teacher {teacher.full_name} ({teacher.teacher_id})",
    )
    db.commit()
    db.refresh(subj)
    return _serialize_subject(db, subj)


@router.delete("/{subject_id}")
def delete_subject(
    subject_id: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    """Permanently delete a subject from active list while preserving historical attendance & user accounts."""
    subj = db.query(Subject).filter(Subject.id == subject_id).first()
    if subj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    subj_name = subj.name
    subj_code = subj.subject_code

    att_count = (
        db.query(func.count(AttendanceRecord.id))
        .filter(AttendanceRecord.subject_id == subject_id)
        .scalar()
        or 0
    )
    sess_count = (
        db.query(func.count(AttendanceSession.id))
        .filter(AttendanceSession.subject_id == subject_id)
        .scalar()
        or 0
    )
    log_count = (
        db.query(func.count(RecognitionLog.id))
        .filter(RecognitionLog.subject_id == subject_id)
        .scalar()
        or 0
    )
    removed_teacher_links = (
        db.query(func.count(TeacherSubject.id))
        .filter(TeacherSubject.subject_id == subject_id, TeacherSubject.is_active.is_(True))
        .scalar()
        or 0
    )
    removed_student_enrollments = (
        db.query(func.count(StudentSubject.id))
        .filter(StudentSubject.subject_id == subject_id, StudentSubject.is_active.is_(True))
        .scalar()
        or 0
    )

    if att_count > 0 or sess_count > 0 or log_count > 0:
        db.add(
            ArchivedSubject(
                original_subject_id=subj.id,
                subject_code=subj.subject_code,
                name=subj.name,
                department=subj.department,
                semester=subj.semester,
                associated_sections=subj.associated_sections,
                attendance_records_count=int(att_count),
                deleted_by=_admin.username,
            )
        )
        db.query(AttendanceRecord).filter(AttendanceRecord.subject_id == subject_id).update(
            {AttendanceRecord.subject_id: None, AttendanceRecord.subject: subj_name},
            synchronize_session=False,
        )
        db.query(AttendanceSession).filter(AttendanceSession.subject_id == subject_id).update(
            {AttendanceSession.subject_id: None, AttendanceSession.subject: subj_name},
            synchronize_session=False,
        )
        db.query(RecognitionLog).filter(RecognitionLog.subject_id == subject_id).update(
            {RecognitionLog.subject_id: None, RecognitionLog.subject: subj_name},
            synchronize_session=False,
        )

    # Remove teacher assignments & student enrollments safely without deleting Teacher or Student accounts
    db.query(TeacherAssignment).filter(TeacherAssignment.subject_id == subject_id).delete(
        synchronize_session=False
    )
    db.query(TeacherSubject).filter(TeacherSubject.subject_id == subject_id).delete(
        synchronize_session=False
    )
    db.query(StudentSubject).filter(StudentSubject.subject_id == subject_id).delete(
        synchronize_session=False
    )

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=_admin.username,
        action="DELETE_SUBJECT",
        target_type="subject",
        target_id=str(subject_id),
        subject_id=None,
        details=(
            f"Deleted subject '{subj_name}' ({subj_code or 'no code'}); "
            f"preserved {att_count} attendance record(s), removed {removed_teacher_links} teacher link(s) "
            f"and {removed_student_enrollments} student enrollment(s)."
        ),
    )
    db.delete(subj)
    db.commit()

    if att_count > 0:
        msg = (
            f"Subject '{subj_name}' deleted from active subjects. "
            f"Preserved {att_count} historical attendance record(s) safely."
        )
    else:
        msg = f"Subject '{subj_name}' deleted successfully."

    return {
        "action": "deleted",
        "preserved_attendance_count": int(att_count),
        "removed_teacher_links": int(removed_teacher_links),
        "removed_student_enrollments": int(removed_student_enrollments),
        "message": msg,
    }
