"""Admin and Teacher dashboard analytics and KPI summary routes."""

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.security import (
    get_active_teacher_subjects,
    get_current_admin,
    get_current_teacher,
)
from app.core.timezone import get_local_today, local_day_utc_bounds
from app.db.database import get_db
from app.db.models import (
    Admin,
    AttendanceRecord,
    AttendanceSession,
    FaceEmbedding,
    RecognitionLog,
    Section,
    Student,
    StudentSubject,
    Subject,
    Teacher,
    TeacherSubject,
)
from app.schemas.attendance import (
    AIStatsSummary,
    AttendanceRecordOut,
    DailyAttendancePoint,
    DashboardSummaryResponse,
    DepartmentStat,
    SectionAttendanceStat,
    SemesterAttendanceStat,
    SubjectAttendanceStat,
    TeacherAttendanceStat,
    TeacherDashboardResponse,
)

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])
teacher_router = APIRouter(prefix="/api/teacher", tags=["Teacher Portal"])


def _to_record_out(r: AttendanceRecord) -> AttendanceRecordOut:
    return AttendanceRecordOut(
        id=r.id,
        student_pk=r.student_pk,
        student_id=r.student.student_id,
        full_name=r.student.full_name,
        department=r.student.department,
        course=r.student.course,
        semester=r.semester or r.student.semester,
        section=r.section or r.student.section,
        teacher_pk=r.teacher_pk,
        teacher_id=r.teacher.teacher_id if r.teacher else None,
        teacher_name=r.teacher.full_name if r.teacher else None,
        subject_id=r.subject_id,
        subject=r.subject,
        session_id=r.session_id,
        attendance_date=r.attendance_date,
        attendance_time=r.attendance_time,
        status=r.status,
        confidence_score=r.confidence_score,
        liveness_verified=r.liveness_verified,
        marked_by=r.marked_by,
    )


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    days: int = Query(1, ge=1, le=30),
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    today = get_local_today()
    start_day = today - timedelta(days=days - 1)

    active_students = db.query(Student).filter(Student.is_active.is_(True)).all()
    total_students = len(active_students)

    enrolled_student_pks = {
        row[0] for row in db.query(FaceEmbedding.student_pk).distinct().all()
    }
    enrolled_students = sum(1 for st in active_students if st.id in enrolled_student_pks)
    total_embeddings = (
        db.query(func.count(FaceEmbedding.id))
        .join(Student, FaceEmbedding.student_pk == Student.id)
        .filter(Student.is_active.is_(True))
        .scalar()
        or 0
    )
    total_attendance_all_time = db.query(func.count(AttendanceRecord.id)).scalar() or 0
    total_sections = db.query(func.count(Section.id)).filter(Section.is_active.is_(True)).scalar() or 0

    total_logs = db.query(func.count(RecognitionLog.id)).scalar() or 0
    known_matches = (
        db.query(func.count(RecognitionLog.id))
        .filter(RecognitionLog.is_unknown.is_(False))
        .scalar()
        or 0
    )
    unknown_detections_all = (
        db.query(func.count(RecognitionLog.id))
        .filter(RecognitionLog.is_unknown.is_(True))
        .scalar()
        or 0
    )
    liveness_failures = (
        db.query(func.count(RecognitionLog.id))
        .filter(RecognitionLog.outcome == "Liveness Failed")
        .scalar()
        or 0
    )
    avg_latency_ms = db.query(func.avg(RecognitionLog.processing_time_ms)).scalar() or 0.0
    ai_stats = AIStatsSummary(
        total_logs=int(total_logs),
        known_matches=int(known_matches),
        unknown_detections=int(unknown_detections_all),
        liveness_failures=int(liveness_failures),
        avg_latency_ms=round(float(avg_latency_ms), 2),
    )

    today_records = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.attendance_date == today)
        .all()
    )
    total_attendance_today = len(today_records)
    present_student_pks_today = {r.student_pk for r in today_records}
    present_students_today = sum(
        1 for st in active_students if st.id in present_student_pks_today
    )
    attendance_percentage_today = (
        round((present_students_today / total_students) * 100, 1)
        if total_students > 0
        else 0.0
    )

    today_start_utc, _ = local_day_utc_bounds(today)
    unknown_detections_today = (
        db.query(RecognitionLog)
        .filter(
            RecognitionLog.is_unknown.is_(True),
            RecognitionLog.timestamp >= today_start_utc,
        )
        .count()
    )

    recent_rows = (
        db.query(AttendanceRecord)
        .options(joinedload(AttendanceRecord.student), joinedload(AttendanceRecord.teacher))
        .filter(
            AttendanceRecord.attendance_date >= start_day,
            AttendanceRecord.attendance_date <= today,
        )
        .order_by(AttendanceRecord.attendance_time.desc())
        .limit(8)
        .all()
    )
    recent_activity = [_to_record_out(r) for r in recent_rows]

    dept_totals: dict[str, int] = {}
    dept_present: dict[str, int] = {}
    sem_totals: dict[str, int] = {}
    sem_present: dict[str, int] = {}
    sec_totals: dict[str, int] = {}
    sec_present: dict[str, int] = {}

    for st in active_students:
        dept_totals[st.department] = dept_totals.get(st.department, 0) + 1
        sem_key = st.semester.strip() or "N/A"
        sec_key = st.section.strip() or "A"
        sem_totals[sem_key] = sem_totals.get(sem_key, 0) + 1
        sec_totals[sec_key] = sec_totals.get(sec_key, 0) + 1
        if st.id in present_student_pks_today:
            dept_present[st.department] = dept_present.get(st.department, 0) + 1
            sem_present[sem_key] = sem_present.get(sem_key, 0) + 1
            sec_present[sec_key] = sec_present.get(sec_key, 0) + 1

    department_stats = []
    for dept in sorted(dept_totals.keys()):
        tot = dept_totals[dept]
        pres = dept_present.get(dept, 0)
        rate = round((pres / tot) * 100, 1) if tot > 0 else 0.0
        department_stats.append(
            DepartmentStat(
                department=dept,
                total_students=tot,
                present_today=pres,
                attendance_rate=rate,
            )
        )

    semester_wise_attendance = []
    for sem in sorted(sem_totals.keys()):
        tot = sem_totals[sem]
        pres = sem_present.get(sem, 0)
        rate = round((pres / tot) * 100, 1) if tot > 0 else 0.0
        semester_wise_attendance.append(
            SemesterAttendanceStat(
                semester=sem,
                total_students=tot,
                present_today=pres,
                attendance_rate=rate,
            )
        )

    section_wise_attendance = []
    for sec in sorted(sec_totals.keys()):
        tot = sec_totals[sec]
        pres = sec_present.get(sec, 0)
        rate = round((pres / tot) * 100, 1) if tot > 0 else 0.0
        section_wise_attendance.append(
            SectionAttendanceStat(
                section=sec,
                total_students=tot,
                present_today=pres,
                attendance_rate=rate,
            )
        )

    # Teacher & Subject monitoring metrics
    all_teachers = db.query(Teacher).order_by(Teacher.teacher_id.asc()).all()
    total_teachers = len(all_teachers)
    active_teachers = sum(1 for t in all_teachers if t.is_active)

    all_subjects = db.query(Subject).filter(Subject.is_active.is_(True)).order_by(Subject.name.asc()).all()
    total_subjects = len(all_subjects)

    active_links = (
        db.query(TeacherSubject)
        .join(Subject, Subject.id == TeacherSubject.subject_id)
        .options(joinedload(TeacherSubject.subject), joinedload(TeacherSubject.teacher))
        .filter(TeacherSubject.is_active.is_(True), Subject.is_active.is_(True))
        .order_by(TeacherSubject.assigned_at.asc(), TeacherSubject.id.asc())
        .all()
    )
    links_by_teacher: dict[int, list[TeacherSubject]] = {}
    links_by_subject: dict[int, list[TeacherSubject]] = {}
    for lnk in active_links:
        links_by_teacher.setdefault(lnk.teacher_pk, []).append(lnk)
        links_by_subject.setdefault(lnk.subject_id, []).append(lnk)

    teacher_total_records = dict(
        db.query(AttendanceRecord.teacher_pk, func.count(AttendanceRecord.id))
        .filter(AttendanceRecord.teacher_pk.isnot(None))
        .group_by(AttendanceRecord.teacher_pk)
        .all()
    )
    teacher_today_present = dict(
        db.query(AttendanceRecord.teacher_pk, func.count(func.distinct(AttendanceRecord.student_pk)))
        .filter(
            AttendanceRecord.teacher_pk.isnot(None),
            AttendanceRecord.attendance_date == today,
        )
        .group_by(AttendanceRecord.teacher_pk)
        .all()
    )

    subject_enrolled_rows = (
        db.query(
            StudentSubject.subject_id,
            StudentSubject.student_pk,
            StudentSubject.semester,
            StudentSubject.section,
            Student.semester,
            Student.section,
        )
        .join(Student, StudentSubject.student_pk == Student.id)
        .filter(StudentSubject.is_active.is_(True), Student.is_active.is_(True))
        .all()
    )
    subject_student_sets: dict[int, set[int]] = {}
    subject_semesters: dict[int, set[str]] = {}
    subject_sections: dict[int, set[str]] = {}
    for sid, spk, ss_sem, ss_sec, st_sem, st_sec in subject_enrolled_rows:
        subject_student_sets.setdefault(sid, set()).add(spk)
        sem_val = (ss_sem or st_sem or "").strip()
        sec_val = (ss_sec or st_sec or "").strip()
        if sem_val:
            subject_semesters.setdefault(sid, set()).add(sem_val)
        if sec_val:
            subject_sections.setdefault(sid, set()).add(sec_val)
    subject_enrolled_counts = {sid: len(pks) for sid, pks in subject_student_sets.items()}

    active_student_pks = {st.id for st in active_students}
    subject_present_sets_today: dict[int, set[int]] = {}
    for rec in today_records:
        if rec.subject_id is not None and rec.student_pk in active_student_pks:
            subject_present_sets_today.setdefault(rec.subject_id, set()).add(rec.student_pk)

    completed_sessions_today = (
        db.query(AttendanceSession)
        .filter(
            AttendanceSession.attendance_date == today,
            AttendanceSession.status == "Completed",
        )
        .all()
    )
    completed_subject_ids_today: set[int] = set()
    admin_completed_today = False
    for sess in completed_sessions_today:
        if sess.subject_id is not None:
            completed_subject_ids_today.add(sess.subject_id)
        if sess.teacher_pk is None:
            admin_completed_today = True

    if not completed_sessions_today:
        absent_students_today = 0
    elif admin_completed_today:
        absent_students_today = len(active_student_pks - present_student_pks_today)
    else:
        teacher_absent_pks: set[int] = set()
        for sid in completed_subject_ids_today:
            enrolled_for_sid = subject_student_sets.get(sid, set())
            present_for_sid = subject_present_sets_today.get(sid, set())
            teacher_absent_pks.update(enrolled_for_sid - present_for_sid)
        absent_students_today = len(teacher_absent_pks)

    teacher_wise_attendance = []
    for t in all_teachers:
        t_links = links_by_teacher.get(t.id, [])
        subj_names = [lnk.subject.name for lnk in t_links if lnk.subject]
        primary_sid = t_links[0].subject_id if t_links else None
        subj_label = ", ".join(subj_names) if subj_names else "Unassigned"
        distinct_stu_pks: set[int] = set()
        for lnk in t_links:
            distinct_stu_pks.update(subject_student_sets.get(lnk.subject_id, set()))
        assigned_count = len(distinct_stu_pks)
        pres = int(teacher_today_present.get(t.id, 0))
        tot_recs = int(teacher_total_records.get(t.id, 0))
        rate = round((pres / assigned_count) * 100, 1) if assigned_count > 0 else 0.0
        teacher_wise_attendance.append(
            TeacherAttendanceStat(
                teacher_pk=t.id,
                teacher_id=t.teacher_id,
                teacher_name=t.full_name,
                subject_id=primary_sid,
                subject_name=subj_label,
                subject_names=subj_names,
                assigned_subjects_count=len(subj_names),
                is_active=t.is_active,
                total_students=assigned_count,
                present_today=pres,
                total_records=tot_recs,
                attendance_rate=rate,
            )
        )

    subject_total_records = dict(
        db.query(AttendanceRecord.subject_id, func.count(AttendanceRecord.id))
        .filter(AttendanceRecord.subject_id.isnot(None))
        .group_by(AttendanceRecord.subject_id)
        .all()
    )
    subject_today_present = dict(
        db.query(AttendanceRecord.subject_id, func.count(func.distinct(AttendanceRecord.student_pk)))
        .filter(
            AttendanceRecord.subject_id.isnot(None),
            AttendanceRecord.attendance_date == today,
        )
        .group_by(AttendanceRecord.subject_id)
        .all()
    )

    subject_wise_attendance = []
    for subj in all_subjects:
        sub_links = links_by_subject.get(subj.id, [])
        teacher_names = ", ".join(
            lnk.teacher.full_name for lnk in sub_links if lnk.teacher is not None
        ) or None
        if subj.id in subject_enrolled_counts:
            subj_students = int(subject_enrolled_counts[subj.id])
        elif not sub_links:
            subj_students = total_students
        else:
            subj_students = 0

        pres = int(subject_today_present.get(subj.id, 0))
        tot_recs = int(subject_total_records.get(subj.id, 0))
        rate = round((pres / subj_students) * 100, 1) if subj_students > 0 else 0.0
        if subj.id in completed_subject_ids_today or admin_completed_today:
            if subj.id in subject_student_sets:
                abs_subj = len(subject_student_sets[subj.id] - present_student_pks_today)
            else:
                abs_subj = max(subj_students - pres, 0)
        else:
            abs_subj = 0
        subject_wise_attendance.append(
            SubjectAttendanceStat(
                subject_id=subj.id,
                subject_name=subj.name,
                subject_code=subj.subject_code,
                teacher_name=teacher_names,
                total_students=subj_students,
                present_today=pres,
                absent_today=abs_subj,
                total_records=tot_recs,
                attendance_rate=rate,
                semesters=sorted(subject_semesters.get(subj.id, set())),
                sections=sorted(subject_sections.get(subj.id, set())),
            )
        )

    daily_rows = (
        db.query(
            AttendanceRecord.attendance_date,
            func.count(func.distinct(AttendanceRecord.student_pk)),
        )
        .filter(AttendanceRecord.attendance_date >= start_day)
        .group_by(AttendanceRecord.attendance_date)
        .all()
    )
    daily_map = {d: int(c) for d, c in daily_rows}

    completed_range_sessions = (
        db.query(AttendanceSession)
        .filter(
            AttendanceSession.attendance_date >= start_day,
            AttendanceSession.attendance_date <= today,
            AttendanceSession.status == "Completed",
        )
        .all()
    )
    completed_by_day: dict[date, list[AttendanceSession]] = {}
    for sess in completed_range_sessions:
        completed_by_day.setdefault(sess.attendance_date, []).append(sess)

    daily_trend = []
    for offset in range(days):
        day_cursor = start_day + timedelta(days=offset)
        pres = daily_map.get(day_cursor, 0)
        day_sessions = completed_by_day.get(day_cursor, [])
        if day_sessions:
            day_expected: set[int] = set()
            for sess in day_sessions:
                if sess.teacher_pk is None:
                    day_expected.update(active_student_pks)
                elif sess.subject_id is not None:
                    day_expected.update(subject_student_sets.get(sess.subject_id, set()))
            abs_count = max(len(day_expected) - pres, 0)
        else:
            abs_count = 0
        rate = round((pres / total_students) * 100, 1) if total_students > 0 else 0.0
        daily_trend.append(
            DailyAttendancePoint(
                date=day_cursor.isoformat(),
                present_count=pres,
                absent_count=abs_count,
                rate=rate,
            )
        )

    return DashboardSummaryResponse(
        total_students=total_students,
        enrolled_students=enrolled_students,
        total_embeddings=int(total_embeddings),
        total_attendance_all_time=int(total_attendance_all_time),
        total_attendance_today=total_attendance_today,
        present_students_today=present_students_today,
        absent_students_today=absent_students_today,
        attendance_percentage_today=attendance_percentage_today,
        unknown_detections_today=unknown_detections_today,
        recent_activity=recent_activity,
        department_stats=department_stats,
        daily_trend=daily_trend,
        total_teachers=total_teachers,
        active_teachers=active_teachers,
        total_subjects=total_subjects,
        total_sections=int(total_sections),
        ai_recognition_stats=ai_stats,
        teacher_wise_attendance=teacher_wise_attendance,
        subject_wise_attendance=subject_wise_attendance,
        semester_wise_attendance=semester_wise_attendance,
        section_wise_attendance=section_wise_attendance,
    )


def _compute_teacher_subject_stats(
    db: Session,
    current_teacher: Teacher,
    links: List[TeacherSubject],
    today: date,
) -> List[SubjectAttendanceStat]:
    subject_ids = [lnk.subject_id for lnk in links if lnk.subject is not None]
    completed_subject_ids_today = (
        {
            row[0]
            for row in db.query(AttendanceSession.subject_id)
            .filter(
                AttendanceSession.attendance_date == today,
                AttendanceSession.status == "Completed",
                AttendanceSession.subject_id.in_(subject_ids),
                (AttendanceSession.teacher_pk == current_teacher.id)
                | (AttendanceSession.teacher_pk.is_(None)),
            )
            .all()
            if row[0] is not None
        }
        if subject_ids
        else set()
    )

    stats: List[SubjectAttendanceStat] = []
    for lnk in links:
        if lnk.subject is None:
            continue
        sid = lnk.subject_id
        subj = lnk.subject
        enrollment_rows = (
            db.query(
                StudentSubject.student_pk,
                StudentSubject.semester,
                StudentSubject.section,
                Student.semester,
                Student.section,
            )
            .join(Student, StudentSubject.student_pk == Student.id)
            .filter(
                StudentSubject.subject_id == sid,
                StudentSubject.is_active.is_(True),
                Student.is_active.is_(True),
            )
            .all()
        )
        stu_pks = {row[0] for row in enrollment_rows}
        semesters = sorted(
            {
                (row[1] or row[3] or "").strip()
                for row in enrollment_rows
                if (row[1] or row[3] or "").strip()
            }
        )
        sections = sorted(
            {
                (row[2] or row[4] or "").strip()
                for row in enrollment_rows
                if (row[2] or row[4] or "").strip()
            }
        )
        total_stu = len(stu_pks)
        present_pks_subj = (
            {
                row[0]
                for row in db.query(AttendanceRecord.student_pk)
                .filter(
                    (AttendanceRecord.teacher_pk == current_teacher.id)
                    | (AttendanceRecord.teacher_pk.is_(None)),
                    AttendanceRecord.subject_id == sid,
                    AttendanceRecord.attendance_date == today,
                    AttendanceRecord.student_pk.in_(stu_pks),
                )
                .all()
            }
            if stu_pks
            else set()
        )
        present_today = len(present_pks_subj)
        absent_today = (
            len(stu_pks - present_pks_subj)
            if sid in completed_subject_ids_today
            else 0
        )
        tot_recs = (
            db.query(func.count(AttendanceRecord.id))
            .filter(
                (AttendanceRecord.teacher_pk == current_teacher.id)
                | (AttendanceRecord.teacher_pk.is_(None)),
                AttendanceRecord.subject_id == sid,
            )
            .scalar()
            or 0
        )
        rate = round((present_today / total_stu) * 100, 1) if total_stu > 0 else 0.0
        stats.append(
            SubjectAttendanceStat(
                subject_id=sid,
                subject_name=subj.name,
                subject_code=subj.subject_code,
                teacher_name=current_teacher.full_name,
                total_students=total_stu,
                present_today=int(present_today),
                absent_today=int(absent_today),
                total_records=int(tot_recs),
                attendance_rate=rate,
                semesters=semesters,
                sections=sections,
            )
        )
    return stats


@teacher_router.get("/subjects", response_model=List[SubjectAttendanceStat])
def get_teacher_assigned_subjects(
    db: Session = Depends(get_db),
    current_teacher: Teacher = Depends(get_current_teacher),
):
    """Return ONLY the logged-in teacher's assigned subjects with scoped student counts & stats."""
    links = get_active_teacher_subjects(db, current_teacher)
    return _compute_teacher_subject_stats(db, current_teacher, links, get_local_today())


@teacher_router.get("/dashboard", response_model=TeacherDashboardResponse)
def get_teacher_dashboard(
    days: int = Query(1, ge=1, le=30),
    teacher_id: Optional[str] = Query(None),
    subject_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_teacher: Teacher = Depends(get_current_teacher),
):
    """Strictly isolated Teacher Dashboard returning only the logged-in teacher's assigned data."""
    if teacher_id and teacher_id.strip().upper() != current_teacher.teacher_id.upper():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: cannot view another teacher's dashboard.",
        )

    links = get_active_teacher_subjects(db, current_teacher)
    authorized_ids = {lnk.subject_id for lnk in links}
    if subject_id is not None:
        if subject_id not in authorized_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot view another teacher's subject dashboard.",
            )
        scoped_ids = {subject_id}
    else:
        scoped_ids = authorized_ids

    today = get_local_today()
    subject_stats = _compute_teacher_subject_stats(db, current_teacher, links, today)

    if not scoped_ids:
        return TeacherDashboardResponse(
            teacher_id=current_teacher.teacher_id,
            full_name=current_teacher.full_name,
            email=current_teacher.email,
            assigned_subject_id=None,
            assigned_subject_name="No Subjects Assigned",
            assigned_subject_code=None,
            total_assigned_subjects=0,
            assigned_subjects=[],
            total_assigned_students=0,
            enrolled_assigned_students=0,
            total_embeddings=0,
            present_students_today=0,
            absent_students_today=0,
            attendance_percentage_today=0.0,
            total_sessions_held=0,
            total_attendance_records=0,
            recent_attendance_records=[],
            daily_trend=[],
        )

    assigned_students = (
        db.query(Student)
        .join(
            StudentSubject,
            (StudentSubject.student_pk == Student.id)
            & (StudentSubject.subject_id.in_(scoped_ids))
            & (StudentSubject.is_active.is_(True)),
        )
        .filter(Student.is_active.is_(True))
        .distinct()
        .all()
    )
    total_assigned = len(assigned_students)
    assigned_pks = {s.id for s in assigned_students}

    enrolled_pks = {
        row[0]
        for row in db.query(FaceEmbedding.student_pk)
        .filter(FaceEmbedding.student_pk.in_(assigned_pks) if assigned_pks else False)
        .distinct()
        .all()
    } if assigned_pks else set()
    enrolled_assigned = len(enrolled_pks)
    total_embeddings = (
        db.query(func.count(FaceEmbedding.id))
        .filter(FaceEmbedding.student_pk.in_(assigned_pks))
        .scalar()
        or 0
    ) if assigned_pks else 0

    today_records = (
        db.query(AttendanceRecord)
        .filter(
            (AttendanceRecord.teacher_pk == current_teacher.id)
            | (AttendanceRecord.teacher_pk.is_(None)),
            AttendanceRecord.subject_id.in_(scoped_ids),
            AttendanceRecord.attendance_date == today,
        )
        .all()
    )
    present_pks_today = {r.student_pk for r in today_records if r.student_pk in assigned_pks}
    present_today = len(present_pks_today)

    # Only calculate absent students for officially completed sessions today
    completed_sessions_today = (
        db.query(AttendanceSession)
        .filter(
            AttendanceSession.attendance_date == today,
            AttendanceSession.status == "Completed",
            AttendanceSession.subject_id.in_(scoped_ids),
            (AttendanceSession.teacher_pk == current_teacher.id)
            | (AttendanceSession.teacher_pk.is_(None)),
        )
        .all()
    )
    if completed_sessions_today:
        completed_subject_ids = {
            s.subject_id for s in completed_sessions_today if s.subject_id is not None
        }
        absent_pks_today: set[int] = set()
        for sid in completed_subject_ids:
            enrolled_sid = {
                row[0]
                for row in db.query(StudentSubject.student_pk)
                .join(Student, StudentSubject.student_pk == Student.id)
                .filter(
                    StudentSubject.subject_id == sid,
                    StudentSubject.is_active.is_(True),
                    Student.is_active.is_(True),
                )
                .all()
            }
            present_sid = {
                r.student_pk for r in today_records if r.subject_id == sid
            }
            absent_pks_today.update(enrolled_sid - present_sid)
        absent_today = len(absent_pks_today)
    else:
        absent_today = 0

    pct_today = round((present_today / total_assigned) * 100, 1) if total_assigned > 0 else 0.0

    total_records = (
        db.query(func.count(AttendanceRecord.id))
        .filter(
            (AttendanceRecord.teacher_pk == current_teacher.id)
            | (AttendanceRecord.teacher_pk.is_(None)),
            AttendanceRecord.subject_id.in_(scoped_ids),
        )
        .scalar()
        or 0
    )

    total_sessions_held = (
        db.query(func.count(AttendanceSession.id))
        .filter(
            (AttendanceSession.teacher_pk == current_teacher.id)
            | (AttendanceSession.teacher_pk.is_(None)),
            AttendanceSession.subject_id.in_(scoped_ids),
        )
        .scalar()
        or 0
    )

    start_day = today - timedelta(days=days - 1)
    recent_rows = (
        db.query(AttendanceRecord)
        .options(joinedload(AttendanceRecord.student), joinedload(AttendanceRecord.teacher))
        .filter(
            (AttendanceRecord.teacher_pk == current_teacher.id)
            | (AttendanceRecord.teacher_pk.is_(None)),
            AttendanceRecord.subject_id.in_(scoped_ids),
            AttendanceRecord.attendance_date >= start_day,
            AttendanceRecord.attendance_date <= today,
        )
        .order_by(AttendanceRecord.attendance_time.desc())
        .limit(10)
        .all()
    )

    daily_rows = (
        db.query(
            AttendanceRecord.attendance_date,
            func.count(func.distinct(AttendanceRecord.student_pk)),
        )
        .filter(
            (AttendanceRecord.teacher_pk == current_teacher.id)
            | (AttendanceRecord.teacher_pk.is_(None)),
            AttendanceRecord.subject_id.in_(scoped_ids),
            AttendanceRecord.attendance_date >= start_day,
        )
        .group_by(AttendanceRecord.attendance_date)
        .all()
    )
    daily_map = {d: int(c) for d, c in daily_rows}
    completed_range_dates = {
        row[0]
        for row in db.query(AttendanceSession.attendance_date)
        .filter(
            AttendanceSession.attendance_date >= start_day,
            AttendanceSession.attendance_date <= today,
            AttendanceSession.status == "Completed",
            AttendanceSession.subject_id.in_(scoped_ids),
            (AttendanceSession.teacher_pk == current_teacher.id)
            | (AttendanceSession.teacher_pk.is_(None)),
        )
        .distinct()
        .all()
    }
    daily_trend = []
    for offset in range(days):
        day_cursor = start_day + timedelta(days=offset)
        pres = daily_map.get(day_cursor, 0)
        abs_cnt = (
            max(total_assigned - pres, 0)
            if day_cursor in completed_range_dates
            else 0
        )
        rate = round((pres / total_assigned) * 100, 1) if total_assigned > 0 else 0.0
        daily_trend.append(
            DailyAttendancePoint(
                date=day_cursor.isoformat(),
                present_count=pres,
                absent_count=abs_cnt,
                rate=rate,
            )
        )

    primary_link = links[0] if links else None
    return TeacherDashboardResponse(
        teacher_id=current_teacher.teacher_id,
        full_name=current_teacher.full_name,
        email=current_teacher.email,
        assigned_subject_id=primary_link.subject_id if primary_link else None,
        assigned_subject_name=primary_link.subject.name if (primary_link and primary_link.subject) else "",
        assigned_subject_code=primary_link.subject.subject_code if (primary_link and primary_link.subject) else None,
        total_assigned_subjects=len(subject_stats),
        assigned_subjects=subject_stats,
        total_assigned_students=total_assigned,
        enrolled_assigned_students=enrolled_assigned,
        total_embeddings=int(total_embeddings),
        present_students_today=present_today,
        absent_students_today=absent_today,
        attendance_percentage_today=pct_today,
        total_sessions_held=int(total_sessions_held),
        total_attendance_records=int(total_records),
        recent_attendance_records=[_to_record_out(r) for r in recent_rows],
        daily_trend=daily_trend,
    )
