"""Section Management routes: full CRUD for Admin, section assignment for Admin & authorized Teachers."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import record_audit_log, sync_sections_system_setting
from app.core.security import (
    AuthPrincipal,
    get_authorized_sections_for_teacher,
    get_authorized_subject_ids,
    get_current_admin,
    get_current_user,
)
from app.db.database import get_db
from app.db.models import (
    Admin,
    AttendanceRecord,
    AttendanceSession,
    Section,
    Student,
    StudentSection,
    StudentSubject,
)
from app.schemas.student import (
    SectionCreate,
    SectionListResponse,
    SectionOut,
    SectionUpdate,
    StudentSectionAssignRequest,
)

router = APIRouter(prefix="/api/sections", tags=["Sections"])


def _serialize_section(
    db: Session,
    sec: Section,
    principal: AuthPrincipal,
    authorized_subject_ids: set[int] | None = None,
) -> SectionOut:
    if principal.role == "teacher":
        if not authorized_subject_ids:
            count = 0
        else:
            count = (
                db.query(func.count(func.distinct(Student.id)))
                .join(StudentSubject, StudentSubject.student_pk == Student.id)
                .filter(
                    Student.is_active.is_(True),
                    StudentSubject.is_active.is_(True),
                    StudentSubject.subject_id.in_(authorized_subject_ids),
                    func.upper(func.trim(Student.section)) == sec.name.strip().upper(),
                )
                .scalar()
                or 0
            )
    else:
        count = (
            db.query(func.count(Student.id))
            .filter(
                Student.is_active.is_(True),
                func.upper(func.trim(Student.section)) == sec.name.strip().upper(),
            )
            .scalar()
            or 0
        )

    return SectionOut(
        id=sec.id,
        name=sec.name,
        description=sec.description,
        is_active=sec.is_active,
        student_count=int(count),
        created_at=sec.created_at,
        updated_at=sec.updated_at,
    )


@router.get("", response_model=SectionListResponse)
def list_sections(
    active_only: bool = Query(False),
    assigned_only: bool = Query(False),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """List sections for Admin or active sections for Teachers with scoped student counts."""
    query = db.query(Section)
    if active_only or principal.role == "teacher":
        query = query.filter(Section.is_active.is_(True))
    sections = query.order_by(Section.name.asc()).all()

    authorized_ids = None
    if principal.role == "teacher" and principal.teacher is not None:
        authorized_ids = get_authorized_subject_ids(db, principal.teacher)
        authorized_sections = get_authorized_sections_for_teacher(db, principal.teacher)
        sections = [
            sec for sec in sections if sec.name.strip().upper() in authorized_sections
        ]

    items = [_serialize_section(db, sec, principal, authorized_ids) for sec in sections]
    if assigned_only and principal.role == "teacher":
        items = [item for item in items if item.student_count > 0]
    return SectionListResponse(items=items, total=len(items))


@router.post("", response_model=SectionOut, status_code=status.HTTP_201_CREATED)
def create_section(
    payload: SectionCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    """Admin-only creation of a new student section."""
    clean_name = payload.name.strip()
    existing = (
        db.query(Section)
        .filter(func.upper(Section.name) == clean_name.upper())
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Section '{existing.name}' already exists.",
        )

    sec = Section(
        name=clean_name,
        description=payload.description.strip() if payload.description else None,
        is_active=True,
    )
    db.add(sec)
    db.flush()
    sync_sections_system_setting(db, added_name=sec.name)
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="CREATE_SECTION",
        target_type="section",
        target_id=sec.name,
        details=f"Created section '{sec.name}'",
    )
    db.commit()
    db.refresh(sec)
    return SectionOut(
        id=sec.id,
        name=sec.name,
        description=sec.description,
        is_active=sec.is_active,
        student_count=0,
        created_at=sec.created_at,
        updated_at=sec.updated_at,
    )


@router.put("/assign-student")
def assign_student_section(
    payload: StudentSectionAssignRequest,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Modify a student's section (Admin or Teacher authorized for that student's enrolled subject)."""
    clean_sec = payload.section.strip()
    target_sec = (
        db.query(Section)
        .filter(func.upper(Section.name) == clean_sec.upper())
        .first()
    )
    if target_sec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Section '{clean_sec}' not found.",
        )
    if not target_sec.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Section '{target_sec.name}' is inactive and cannot be assigned.",
        )

    student = db.query(Student).filter(Student.id == payload.student_pk).first()
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    if (student.section or "").strip().upper() == target_sec.name.strip().upper():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Student is already assigned to section '{target_sec.name}'. Select a different target section.",
        )

    audit_subject_id = payload.subject_id
    if principal.role == "teacher" and principal.teacher is not None:
        if not student.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: student account is inactive.",
            )
        authorized_ids = get_authorized_subject_ids(db, principal.teacher)
        if not authorized_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No active subject assignment found for your account.",
            )
        if payload.subject_id is not None and payload.subject_id not in authorized_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you are not assigned to the specified subject.",
            )
        authorized_sections = get_authorized_sections_for_teacher(
            db, principal.teacher, subject_id=payload.subject_id
        )
        if target_sec.name.strip().upper() not in authorized_sections:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: you are not authorized to assign students to section '{target_sec.name}'.",
            )
        check_ids = [payload.subject_id] if payload.subject_id is not None else list(authorized_ids)
        matching_enrollments = (
            db.query(StudentSubject)
            .filter(
                StudentSubject.student_pk == student.id,
                StudentSubject.subject_id.in_(check_ids),
                StudentSubject.is_active.is_(True),
            )
            .all()
        )
        if not matching_enrollments:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: student is not enrolled in any of your assigned subjects.",
            )
        if audit_subject_id is None and len(matching_enrollments) == 1:
            audit_subject_id = matching_enrollments[0].subject_id
        for enr in matching_enrollments:
            enr.section = target_sec.name
            if payload.semester is not None:
                enr.semester = payload.semester.strip()
    else:
        for enr in (
            db.query(StudentSubject)
            .filter(StudentSubject.student_pk == student.id, StudentSubject.is_active.is_(True))
            .all()
        ):
            enr.section = target_sec.name
            if payload.semester is not None:
                enr.semester = payload.semester.strip()

    old_section = student.section
    student.section = target_sec.name
    if payload.semester is not None:
        student.semester = payload.semester.strip()

    membership = db.query(StudentSection).filter(StudentSection.student_pk == student.id).first()
    if membership is None:
        db.add(StudentSection(student_pk=student.id, semester=student.semester, section=student.section))
    else:
        membership.semester = student.semester
        membership.section = student.section

    record_audit_log(
        db,
        actor_role=principal.role,
        actor_id=principal.identifier,
        action="UPDATE_STUDENT_SECTION",
        target_type="student",
        target_id=student.student_id,
        subject_id=audit_subject_id,
        details=f"Changed section for {student.full_name} ({student.student_id}) from '{old_section}' to '{target_sec.name}'",
    )
    db.commit()
    return {
        "message": f"Updated section for {student.full_name} to '{target_sec.name}'.",
        "student_id": student.student_id,
        "section": target_sec.name,
        "semester": student.semester,
    }


@router.put("/{section_id}", response_model=SectionOut)
def update_section(
    section_id: int,
    payload: SectionUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    """Admin-only edit, rename (cascading across student/attendance records), or deactivate/activate."""
    sec = db.query(Section).filter(Section.id == section_id).first()
    if sec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found.")

    old_name = sec.name
    changes = []

    if payload.name is not None:
        new_name = payload.name.strip()
        if new_name.upper() != old_name.upper():
            conflict = (
                db.query(Section)
                .filter(func.upper(Section.name) == new_name.upper(), Section.id != section_id)
                .first()
            )
            if conflict is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Section '{conflict.name}' already exists.",
                )
        if new_name != old_name:
            sec.name = new_name
            db.query(Student).filter(func.upper(func.trim(Student.section)) == old_name.upper()).update(
                {Student.section: new_name}, synchronize_session=False
            )
            db.query(StudentSection).filter(
                func.upper(func.trim(StudentSection.section)) == old_name.upper()
            ).update({StudentSection.section: new_name}, synchronize_session=False)
            db.query(StudentSubject).filter(
                func.upper(func.trim(StudentSubject.section)) == old_name.upper()
            ).update({StudentSubject.section: new_name}, synchronize_session=False)
            db.query(AttendanceRecord).filter(
                func.upper(func.trim(AttendanceRecord.section)) == old_name.upper()
            ).update({AttendanceRecord.section: new_name}, synchronize_session=False)
            db.query(AttendanceSession).filter(
                func.upper(func.trim(AttendanceSession.section)) == old_name.upper()
            ).update({AttendanceSession.section: new_name}, synchronize_session=False)
            import json
            from app.db.models import Subject
            for subj in db.query(Subject).filter(Subject.associated_sections.isnot(None)).all():
                try:
                    sec_list = json.loads(subj.associated_sections or "[]")
                    if isinstance(sec_list, list):
                        updated_list = [
                            new_name if str(x).strip().upper() == old_name.upper() else str(x).strip()
                            for x in sec_list
                            if str(x).strip()
                        ]
                        subj.associated_sections = json.dumps(updated_list)
                except json.JSONDecodeError:
                    pass
            changes.append(f"renamed '{old_name}' -> '{new_name}'")

    if payload.description is not None:
        sec.description = payload.description.strip() or None
        changes.append("updated description")

    if payload.is_active is not None and payload.is_active != sec.is_active:
        sec.is_active = payload.is_active
        changes.append("activated" if sec.is_active else "deactivated")

    db.flush()
    sync_sections_system_setting(
        db,
        renamed_from=old_name if sec.name != old_name else None,
        renamed_to=sec.name if sec.name != old_name else None,
    )
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="UPDATE_SECTION",
        target_type="section",
        target_id=sec.name,
        details=f"Section {sec.name}: {', '.join(changes) if changes else 'updated'}",
    )
    db.commit()
    db.refresh(sec)

    admin_principal = AuthPrincipal(role="admin", user_id=admin.id, identifier=admin.username, admin=admin)
    return _serialize_section(db, sec, admin_principal)


@router.delete("/{section_id}")
def delete_section(
    section_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    """Admin-only deletion of an unused section (blocks if students/attendance reference it)."""
    sec = db.query(Section).filter(Section.id == section_id).first()
    if sec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found.")

    sec_key = sec.name.strip().upper()
    used_student = (
        db.query(Student.id).filter(func.upper(func.trim(Student.section)) == sec_key).first()
    )
    used_enroll = (
        db.query(StudentSubject.id).filter(func.upper(func.trim(StudentSubject.section)) == sec_key).first()
    )
    used_att = (
        db.query(AttendanceRecord.id).filter(func.upper(func.trim(AttendanceRecord.section)) == sec_key).first()
    )
    if used_student or used_enroll or used_att:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Section '{sec.name}' is currently referenced by students or attendance history. "
                "Deactivate it instead or reassign students before deleting."
            ),
        )

    sec_name = sec.name
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="DELETE_SECTION",
        target_type="section",
        target_id=sec_name,
        details=f"Deleted unused section '{sec_name}'",
    )
    db.delete(sec)
    db.flush()
    sync_sections_system_setting(db, removed_name=sec_name)
    db.commit()
    return {"message": f"Section '{sec_name}' deleted."}
