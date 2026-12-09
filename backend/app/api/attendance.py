"""Attendance records, search/filter, percentage calculation, and CSV/Excel exports."""

import csv
import io
from datetime import date, datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.deps import canonicalize_section, get_section_options, record_audit_log, resolve_subject_for_assignment
from app.core.security import (
    AuthPrincipal,
    authorize_teacher_subject,
    get_active_teacher_subjects,
    get_authorized_subject_ids,
    get_current_admin,
    get_current_user,
)
from app.db.database import get_db
from app.db.models import Admin, AttendanceRecord, Student, StudentSubject, Subject, Teacher
from app.schemas.attendance import (
    AttendanceListResponse,
    AttendanceRecordOut,
    AttendanceUpdate,
    StudentAttendanceSummary,
)

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


def _serialize_record(rec: AttendanceRecord) -> AttendanceRecordOut:
    return AttendanceRecordOut(
        id=rec.id,
        student_pk=rec.student_pk,
        student_id=rec.student.student_id,
        full_name=rec.student.full_name,
        department=rec.student.department,
        course=rec.student.course,
        semester=rec.semester or rec.student.semester,
        section=rec.section or rec.student.section,
        teacher_pk=rec.teacher_pk,
        teacher_id=rec.teacher.teacher_id if rec.teacher else None,
        teacher_name=rec.teacher.full_name if rec.teacher else None,
        subject_id=rec.subject_id,
        subject=rec.subject,
        session_id=rec.session_id,
        attendance_date=rec.attendance_date,
        attendance_time=rec.attendance_time,
        status=rec.status,
        confidence_score=rec.confidence_score,
        liveness_verified=rec.liveness_verified,
        marked_by=rec.marked_by,
    )


def _resolve_attendance_scope(
    db: Session,
    principal: AuthPrincipal,
    subject: Optional[str] = None,
    subject_id: Optional[int] = None,
    teacher_id: Optional[str] = None,
    semester: Optional[str] = None,
    section: Optional[str] = None,
) -> dict:
    """Enforce strict multi-subject teacher isolation or allow Admin-specified filters."""
    if principal.role == "teacher" and principal.teacher is not None:
        teacher = principal.teacher
        if teacher_id and teacher_id.strip().upper() != teacher.teacher_id.upper():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot view another teacher's attendance data.",
            )

        authorized_ids = get_authorized_subject_ids(db, teacher)
        if not authorized_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No active subject assignment found for your account. Contact Administrator.",
            )

        if subject_id is not None or (subject and subject.strip()):
            target_subj = authorize_teacher_subject(
                db, teacher, subject_id=subject_id, subject_name=subject
            )
            scoped_subject_ids = {target_subj.id}
            scoped_subject_name = target_subj.name
        else:
            scoped_subject_ids = authorized_ids
            scoped_subject_name = None

        return {
            "is_teacher": True,
            "teacher_pk": teacher.id,
            "subject_ids": scoped_subject_ids,
            "subject_id": next(iter(scoped_subject_ids)) if len(scoped_subject_ids) == 1 else None,
            "subject": scoped_subject_name,
            "semester": semester,
            "section": section,
        }

    resolved_teacher_pk = None
    if teacher_id and teacher_id.strip():
        t_row = (
            db.query(Teacher)
            .filter(func.upper(Teacher.teacher_id) == teacher_id.strip().upper())
            .first()
        )
        resolved_teacher_pk = t_row.id if t_row else -1

    return {
        "is_teacher": False,
        "teacher_pk": resolved_teacher_pk,
        "subject_ids": {subject_id} if subject_id is not None else None,
        "subject_id": subject_id,
        "subject": subject,
        "semester": semester,
        "section": section,
    }


def _filtered_attendance_query(
    db: Session,
    scope: dict,
    search: Optional[str] = None,
    attendance_date: Optional[date] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    department: Optional[str] = None,
):
    query = (
        db.query(AttendanceRecord)
        .join(Student, AttendanceRecord.student_pk == Student.id)
        .options(joinedload(AttendanceRecord.student), joinedload(AttendanceRecord.teacher))
    )
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (Student.student_id.ilike(term)) | (Student.full_name.ilike(term))
        )
    if attendance_date:
        query = query.filter(AttendanceRecord.attendance_date == attendance_date)
    if start_date:
        query = query.filter(AttendanceRecord.attendance_date >= start_date)
    if end_date:
        query = query.filter(AttendanceRecord.attendance_date <= end_date)
    if department:
        query = query.filter(Student.department.ilike(f"%{department.strip()}%"))

    if scope["is_teacher"]:
        query = query.filter(
            (AttendanceRecord.teacher_pk == scope["teacher_pk"])
            | (AttendanceRecord.teacher_pk.is_(None)),
            AttendanceRecord.subject_id.in_(scope["subject_ids"]),
        )
    else:
        if scope["teacher_pk"] is not None:
            query = query.filter(AttendanceRecord.teacher_pk == scope["teacher_pk"])
        if scope["subject_id"] is not None:
            query = query.filter(AttendanceRecord.subject_id == scope["subject_id"])
        if scope["subject"]:
            query = query.filter(AttendanceRecord.subject.ilike(f"%{scope['subject'].strip()}%"))

    if scope["semester"]:
        query = query.filter(
            func.upper(func.trim(Student.semester)) == scope["semester"].strip().upper()
        )
    if scope["section"]:
        query = query.filter(
            func.upper(func.trim(Student.section)) == scope["section"].strip().upper()
        )
    return query


@router.get("", response_model=AttendanceListResponse)
def list_attendance(
    search: Optional[str] = Query(None, description="Search by student ID or name"),
    attendance_date: Optional[date] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    subject: Optional[str] = Query(None),
    subject_id: Optional[int] = Query(None),
    teacher_id: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    semester: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    scope = _resolve_attendance_scope(
        db,
        principal,
        subject=subject,
        subject_id=subject_id,
        teacher_id=teacher_id,
        semester=semester,
        section=section,
    )
    query = _filtered_attendance_query(
        db,
        scope=scope,
        search=search,
        attendance_date=attendance_date,
        start_date=start_date,
        end_date=end_date,
        department=department,
    )
    total = query.count()
    records = (
        query.order_by(AttendanceRecord.attendance_time.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return AttendanceListResponse(
        items=[_serialize_record(r) for r in records],
        total=total,
    )


@router.get("/filters")
def get_filter_options(
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    if principal.role == "teacher" and principal.teacher is not None:
        links = get_active_teacher_subjects(db, principal.teacher)
        authorized_ids = {lnk.subject_id for lnk in links}
        subject_names = sorted({lnk.subject.name for lnk in links if lnk.subject})
        enrolled_rows = (
            db.query(Student.department, Student.semester, Student.section)
            .join(
                StudentSubject,
                (StudentSubject.student_pk == Student.id)
                & (StudentSubject.subject_id.in_(authorized_ids) if authorized_ids else False)
                & (StudentSubject.is_active.is_(True)),
            )
            .filter(Student.is_active.is_(True))
            .all()
        ) if authorized_ids else []
        history_rows = (
            db.query(Student.department, Student.semester, Student.section)
            .join(AttendanceRecord, AttendanceRecord.student_pk == Student.id)
            .filter(
                (AttendanceRecord.teacher_pk == principal.teacher.id)
                | (AttendanceRecord.teacher_pk.is_(None)),
                AttendanceRecord.subject_id.in_(authorized_ids) if authorized_ids else False,
            )
            .all()
        ) if authorized_ids else []
        combined = [*enrolled_rows, *history_rows]
        departments = sorted({r[0].strip() for r in combined if r[0] and r[0].strip()})
        semesters = sorted({r[1].strip() for r in combined if r[1] and r[1].strip()})
        db_sections = sorted({r[2].strip() for r in combined if r[2] and r[2].strip()})
        configured_sections = get_section_options(db)
        sections: List[str] = []
        seen_sections: set[str] = set()
        for sec in [*configured_sections, *db_sections]:
            clean = sec.strip()
            if clean and clean.upper() not in seen_sections:
                seen_sections.add(clean.upper())
                sections.append(clean)
        return {
            "subjects": subject_names,
            "subject_options": [
                {"id": lnk.subject_id, "name": lnk.subject.name, "subject_code": lnk.subject.subject_code}
                for lnk in links
                if lnk.subject
            ],
            "departments": departments,
            "sections": sections,
            "semesters": semesters,
        }

    subjects = [
        row[0]
        for row in db.query(AttendanceRecord.subject)
        .distinct()
        .order_by(AttendanceRecord.subject.asc())
        .all()
    ]
    departments = [
        row[0]
        for row in db.query(Student.department)
        .distinct()
        .order_by(Student.department.asc())
        .all()
    ]
    semesters = [
        row[0]
        for row in db.query(Student.semester)
        .distinct()
        .order_by(Student.semester.asc())
        .all()
        if row[0]
    ]
    db_sections = [
        row[0]
        for row in db.query(Student.section)
        .distinct()
        .order_by(Student.section.asc())
        .all()
        if row[0]
    ]
    configured_sections = get_section_options(db)
    sections: List[str] = []
    seen_sections: set[str] = set()
    for sec in [*configured_sections, *db_sections]:
        clean = sec.strip()
        if clean and clean.upper() not in seen_sections:
            seen_sections.add(clean.upper())
            sections.append(clean)
    return {
        "subjects": subjects,
        "departments": departments,
        "sections": sections,
        "semesters": semesters,
    }


@router.get("/summary", response_model=List[StudentAttendanceSummary])
def get_student_attendance_percentages(
    subject: Optional[str] = Query(None),
    subject_id: Optional[int] = Query(None),
    teacher_id: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    semester: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Calculate per-student attendance count and percentage across tracked sessions."""
    scope = _resolve_attendance_scope(
        db,
        principal,
        subject=subject,
        subject_id=subject_id,
        teacher_id=teacher_id,
        semester=semester,
        section=section,
    )

    session_query = db.query(
        AttendanceRecord.attendance_date, AttendanceRecord.subject
    ).distinct()
    if department or scope["section"] or scope["semester"] or scope["is_teacher"]:
        session_query = session_query.join(
            Student, AttendanceRecord.student_pk == Student.id
        )
    if department:
        session_query = session_query.filter(
            Student.department.ilike(f"%{department.strip()}%")
        )
    if scope["is_teacher"]:
        session_query = session_query.filter(
            (AttendanceRecord.teacher_pk == scope["teacher_pk"])
            | (AttendanceRecord.teacher_pk.is_(None)),
            AttendanceRecord.subject_id.in_(scope["subject_ids"]),
        )
    else:
        if scope["teacher_pk"] is not None:
            session_query = session_query.filter(
                AttendanceRecord.teacher_pk == scope["teacher_pk"]
            )
        if scope["subject_id"] is not None:
            session_query = session_query.filter(
                AttendanceRecord.subject_id == scope["subject_id"]
            )
        if scope["subject"]:
            session_query = session_query.filter(
                AttendanceRecord.subject.ilike(f"%{scope['subject'].strip()}%")
            )

    if scope["semester"]:
        session_query = session_query.filter(
            func.upper(func.trim(Student.semester)) == scope["semester"].strip().upper()
        )
    if scope["section"]:
        session_query = session_query.filter(
            func.upper(func.trim(Student.section)) == scope["section"].strip().upper()
        )

    if start_date:
        session_query = session_query.filter(AttendanceRecord.attendance_date >= start_date)
    if end_date:
        session_query = session_query.filter(AttendanceRecord.attendance_date <= end_date)
    total_sessions = session_query.count()

    student_query = db.query(Student).filter(Student.is_active.is_(True))
    if scope["is_teacher"]:
        student_query = (
            student_query.join(
                StudentSubject,
                (StudentSubject.student_pk == Student.id)
                & (StudentSubject.subject_id.in_(scope["subject_ids"]))
                & (StudentSubject.is_active.is_(True)),
            )
            .distinct()
        )
    elif scope["subject_id"] is not None:
        student_query = (
            student_query.join(
                StudentSubject,
                (StudentSubject.student_pk == Student.id)
                & (StudentSubject.subject_id == scope["subject_id"])
                & (StudentSubject.is_active.is_(True)),
            )
            .distinct()
        )
    if department:
        student_query = student_query.filter(
            Student.department.ilike(f"%{department.strip()}%")
        )
    if scope["semester"]:
        student_query = student_query.filter(
            func.upper(func.trim(Student.semester)) == scope["semester"].strip().upper()
        )
    if scope["section"]:
        student_query = student_query.filter(
            func.upper(func.trim(Student.section)) == scope["section"].strip().upper()
        )
    students = student_query.order_by(Student.student_id.asc()).all()

    att_query = db.query(
        AttendanceRecord.student_pk,
        func.count(AttendanceRecord.id),
    )
    if scope["is_teacher"]:
        att_query = att_query.filter(
            (AttendanceRecord.teacher_pk == scope["teacher_pk"])
            | (AttendanceRecord.teacher_pk.is_(None)),
            AttendanceRecord.subject_id.in_(scope["subject_ids"]),
        )
    else:
        if scope["teacher_pk"] is not None:
            att_query = att_query.filter(AttendanceRecord.teacher_pk == scope["teacher_pk"])
        if scope["subject_id"] is not None:
            att_query = att_query.filter(AttendanceRecord.subject_id == scope["subject_id"])
        if scope["subject"]:
            att_query = att_query.filter(
                AttendanceRecord.subject.ilike(f"%{scope['subject'].strip()}%")
            )
    if start_date:
        att_query = att_query.filter(AttendanceRecord.attendance_date >= start_date)
    if end_date:
        att_query = att_query.filter(AttendanceRecord.attendance_date <= end_date)
    present_map = dict(att_query.group_by(AttendanceRecord.student_pk).all())

    summaries: List[StudentAttendanceSummary] = []
    for st in students:
        present_count = int(present_map.get(st.id, 0))
        pct = round((present_count / total_sessions) * 100, 2) if total_sessions > 0 else 0.0
        summaries.append(
            StudentAttendanceSummary(
                student_id=st.student_id,
                full_name=st.full_name,
                department=st.department,
                course=st.course,
                semester=st.semester,
                section=st.section,
                days_present=present_count,
                total_tracked_days=total_sessions,
                attendance_percentage=pct,
            )
        )
    return summaries


@router.get("/export/csv")
def export_attendance_csv(
    search: Optional[str] = Query(None),
    attendance_date: Optional[date] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    subject: Optional[str] = Query(None),
    subject_id: Optional[int] = Query(None),
    teacher_id: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    semester: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    scope = _resolve_attendance_scope(
        db,
        principal,
        subject=subject,
        subject_id=subject_id,
        teacher_id=teacher_id,
        semester=semester,
        section=section,
    )
    records = (
        _filtered_attendance_query(
            db,
            scope=scope,
            search=search,
            attendance_date=attendance_date,
            start_date=start_date,
            end_date=end_date,
            department=department,
        )
        .order_by(AttendanceRecord.attendance_time.desc())
        .all()
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Record ID",
            "Student ID",
            "Full Name",
            "Department",
            "Course",
            "Semester",
            "Section",
            "Subject",
            "Date",
            "Time (UTC)",
            "Status",
            "Confidence (%)",
            "Liveness Verified",
            "Marked By",
            "Teacher ID",
        ]
    )
    for rec in records:
        writer.writerow(
            [
                rec.id,
                rec.student.student_id,
                rec.student.full_name,
                rec.student.department,
                rec.student.course,
                rec.semester or rec.student.semester,
                rec.section or rec.student.section,
                rec.subject,
                rec.attendance_date.isoformat(),
                rec.attendance_time.strftime("%Y-%m-%d %H:%M:%S"),
                rec.status,
                round(rec.confidence_score * 100, 2),
                "Yes" if rec.liveness_verified else "No",
                rec.marked_by,
                rec.teacher.teacher_id if rec.teacher else "",
            ]
        )

    filename = f"attendance_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/excel")
def export_attendance_excel(
    search: Optional[str] = Query(None),
    attendance_date: Optional[date] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    subject: Optional[str] = Query(None),
    subject_id: Optional[int] = Query(None),
    teacher_id: Optional[str] = Query(None),
    department: Optional[str] = Query(None),
    semester: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    scope = _resolve_attendance_scope(
        db,
        principal,
        subject=subject,
        subject_id=subject_id,
        teacher_id=teacher_id,
        semester=semester,
        section=section,
    )
    records = (
        _filtered_attendance_query(
            db,
            scope=scope,
            search=search,
            attendance_date=attendance_date,
            start_date=start_date,
            end_date=end_date,
            department=department,
        )
        .order_by(AttendanceRecord.attendance_time.desc())
        .all()
    )

    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance Records"

    headers = [
        "Record ID",
        "Student ID",
        "Full Name",
        "Department",
        "Course",
        "Semester",
        "Section",
        "Subject",
        "Date",
        "Time (UTC)",
        "Status",
        "Confidence (%)",
        "Liveness Verified",
        "Marked By",
        "Teacher ID",
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1D4ED8", end_color="1D4ED8", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for rec in records:
        ws.append(
            [
                rec.id,
                rec.student.student_id,
                rec.student.full_name,
                rec.student.department,
                rec.student.course,
                rec.semester or rec.student.semester,
                rec.section or rec.student.section,
                rec.subject,
                rec.attendance_date.isoformat(),
                rec.attendance_time.strftime("%Y-%m-%d %H:%M:%S"),
                rec.status,
                round(rec.confidence_score * 100, 2),
                "Yes" if rec.liveness_verified else "No",
                rec.marked_by,
                rec.teacher.teacher_id if rec.teacher else "",
            ]
        )

    for column_cells in ws.columns:
        max_len = max(len(str(c.value or "")) for c in column_cells)
        ws.column_dimensions[column_cells[0].column_letter].width = min(max_len + 4, 38)

    summary_ws = wb.create_sheet(title="Student Summary (%)")
    summary_headers = [
        "Student ID",
        "Full Name",
        "Department",
        "Course",
        "Semester",
        "Section",
        "Sessions Attended",
        "Total Tracked Sessions",
        "Attendance (%)",
    ]
    summary_ws.append(summary_headers)
    for col_idx in range(1, len(summary_headers) + 1):
        cell = summary_ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    summaries = get_student_attendance_percentages(
        subject=subject,
        subject_id=subject_id,
        teacher_id=teacher_id,
        department=department,
        semester=semester,
        section=section,
        start_date=start_date,
        end_date=end_date,
        db=db,
        principal=principal,
    )
    for item in summaries:
        summary_ws.append(
            [
                item.student_id,
                item.full_name,
                item.department,
                item.course,
                item.semester,
                item.section,
                item.days_present,
                item.total_tracked_days,
                item.attendance_percentage,
            ]
        )

    for column_cells in summary_ws.columns:
        max_len = max(len(str(c.value or "")) for c in column_cells)
        summary_ws.column_dimensions[column_cells[0].column_letter].width = min(max_len + 4, 38)

    wb.active = 0

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"attendance_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{record_id}", response_model=AttendanceRecordOut)
def get_attendance_record(
    record_id: int,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    rec = (
        db.query(AttendanceRecord)
        .options(joinedload(AttendanceRecord.student), joinedload(AttendanceRecord.teacher))
        .filter(AttendanceRecord.id == record_id)
        .first()
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attendance record not found.",
        )
    if principal.role == "teacher" and principal.teacher is not None:
        authorized_ids = get_authorized_subject_ids(db, principal.teacher)
        if (
            rec.teacher_pk not in (principal.teacher.id, None)
            or rec.subject_id not in authorized_ids
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: attendance record belongs to another teacher or subject.",
            )
    return _serialize_record(rec)


@router.put("/{record_id}", response_model=AttendanceRecordOut)
def update_attendance_record(
    record_id: int,
    payload: AttendanceUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    """Admin-only modification of attendance status, semester, section, or subject."""
    rec = (
        db.query(AttendanceRecord)
        .options(joinedload(AttendanceRecord.student), joinedload(AttendanceRecord.teacher))
        .filter(AttendanceRecord.id == record_id)
        .first()
    )
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attendance record not found.",
        )

    changes = []
    if payload.status is not None and payload.status.strip():
        rec.status = payload.status.strip()
        changes.append(f"status={rec.status}")
    if payload.semester is not None and payload.semester.strip():
        rec.semester = payload.semester.strip()
        changes.append(f"semester={rec.semester}")
    if payload.section is not None and payload.section.strip():
        rec.section = canonicalize_section(payload.section, get_section_options(db))
        changes.append(f"section={rec.section}")
    if payload.subject_id is not None or (payload.subject and payload.subject.strip()):
        subj = resolve_subject_for_assignment(
            db, subject_id=payload.subject_id, subject_name=payload.subject
        )
        rec.subject_id = subj.id
        rec.subject = subj.name
        changes.append(f"subject={subj.name}")

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="UPDATE_ATTENDANCE",
        target_type="attendance",
        target_id=str(rec.id),
        subject_id=rec.subject_id,
        details=f"Modified attendance record #{rec.id} ({rec.student.student_id}): {', '.join(changes) if changes else 'updated'}",
    )
    db.commit()
    db.refresh(rec)
    return _serialize_record(rec)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attendance_record(
    record_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    rec = db.query(AttendanceRecord).filter(AttendanceRecord.id == record_id).first()
    if rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attendance record not found.",
        )
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="DELETE_ATTENDANCE",
        target_type="attendance",
        target_id=str(rec.id),
        subject_id=rec.subject_id,
        details=f"Deleted attendance record #{rec.id} (subject={rec.subject}, date={rec.attendance_date})",
    )
    db.delete(rec)
    db.commit()
