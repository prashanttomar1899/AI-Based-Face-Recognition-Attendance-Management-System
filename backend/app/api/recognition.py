"""Live face recognition, automatic attendance marking, logs, and AI settings routes."""

import threading
import time
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.ai.embedder import bytes_to_embedding
from app.ai.engine import EnrolledSampleItem, get_face_engine
from app.api.deps import (
    get_runtime_ai_settings,
    record_audit_log,
    resolve_subject_for_assignment,
)
from app.config.settings import get_settings
from app.core.security import (
    AuthPrincipal,
    authorize_teacher_subject,
    get_authorized_subject_ids,
    get_current_admin,
    get_current_user,
)
from app.core.timezone import get_local_today, local_day_utc_bounds
from app.db.database import get_db
from app.db.models import (
    Admin,
    AttendanceRecord,
    AttendanceSession,
    FaceEmbedding,
    RecognitionLog,
    Student,
    StudentSubject,
    Subject,
    SystemSetting,
    Teacher,
)
from app.schemas.attendance import (
    AttendanceSessionOut,
    DetectedFaceResult,
    LiveRecognizeRequest,
    LiveRecognizeResponse,
    SessionFinishRequest,
    SessionStartRequest,
)
from app.schemas.logs import (
    PerformanceMetricsOut,
    RecognitionLogListResponse,
    RecognitionLogOut,
    SystemSettingsUpdate,
)

router = APIRouter(prefix="/api/recognition", tags=["AI Recognition"])


class _SessionStreakTracker:
    """Thread-safe consecutive-frame identity confirmation tracker for live camera sessions."""

    def __init__(self, ttl_seconds: float = 7200.0):
        self._lock = threading.Lock()
        self._ttl = ttl_seconds
        # key -> {"streaks": {student_pk: int}, "marked": set[int], "nonmatch_ts": {outcome: float}, "updated_at": float}
        self._sessions: Dict[Tuple[str, str, str], dict] = {}

    def _cleanup(self, now: float) -> None:
        expired = [k for k, v in self._sessions.items() if now - v["updated_at"] > self._ttl]
        for k in expired:
            del self._sessions[k]

    def update_frame(
        self,
        actor_key: str,
        subject: str,
        session_id: str,
        matched_student_pks: Set[int],
    ) -> Dict[int, int]:
        now = time.monotonic()
        key = (actor_key, subject, session_id)
        with self._lock:
            self._cleanup(now)
            state = self._sessions.setdefault(
                key, {"streaks": {}, "marked": set(), "nonmatch_ts": {}, "updated_at": now}
            )
            state["updated_at"] = now
            streaks: Dict[int, int] = state["streaks"]

            for sid in list(streaks.keys()):
                if sid not in matched_student_pks:
                    streaks[sid] = 0

            result_streaks: Dict[int, int] = {}
            for sid in matched_student_pks:
                streaks[sid] = streaks.get(sid, 0) + 1
                result_streaks[sid] = streaks[sid]
            return result_streaks

    def record_marked(
        self, actor_key: str, subject: str, session_id: str, student_pk: int
    ) -> int:
        key = (actor_key, subject, session_id)
        with self._lock:
            state = self._sessions.setdefault(
                key, {"streaks": {}, "marked": set(), "nonmatch_ts": {}, "updated_at": time.monotonic()}
            )
            state["marked"].add(student_pk)
            return len(state["marked"])

    def should_log_nonmatch(
        self, actor_key: str, subject: str, session_id: str, outcome: str, cooldown_sec: float = 3.0
    ) -> bool:
        now = time.monotonic()
        key = (actor_key, subject, session_id)
        with self._lock:
            state = self._sessions.setdefault(
                key, {"streaks": {}, "marked": set(), "nonmatch_ts": {}, "updated_at": now}
            )
            ts_map: Dict[str, float] = state.setdefault("nonmatch_ts", {})
            last_ts = ts_map.get(outcome, 0.0)
            if now - last_ts >= cooldown_sec:
                ts_map[outcome] = now
                return True
            return False

    def get_marked_count(self, actor_key: str, subject: str, session_id: str) -> int:
        key = (actor_key, subject, session_id)
        with self._lock:
            state = self._sessions.get(key)
            return len(state["marked"]) if state else 0

    def clear_session(self, actor_key: str, subject: str, session_id: str) -> None:
        key = (actor_key, subject, session_id)
        with self._lock:
            self._sessions.pop(key, None)


_streak_tracker = _SessionStreakTracker()


def _resolve_recognition_context(
    db: Session,
    principal: AuthPrincipal,
    subject_str: Optional[str],
    subject_id: Optional[int],
    teacher_id: Optional[str],
) -> dict:
    """Resolve and strictly authorize subject, teacher, semester, and section context."""
    if principal.role == "teacher" and principal.teacher is not None:
        teacher = principal.teacher
        if teacher_id and teacher_id.strip().upper() != teacher.teacher_id.upper():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot start or mark attendance for another teacher.",
            )

        authorized_subject = authorize_teacher_subject(
            db,
            teacher,
            subject_id=subject_id,
            subject_name=subject_str,
        )

        return {
            "is_teacher": True,
            "teacher_pk": teacher.id,
            "teacher_id": teacher.teacher_id,
            "subject_id": authorized_subject.id,
            "subject_name": authorized_subject.name,
            "actor_key": f"teacher:{teacher.id}",
            "actor_label": f"AI-FaceRecognition ({teacher.teacher_id})",
            "created_by": teacher.teacher_id,
        }

    # Admin context: full access; must select an existing active Subject (never create duplicates during attendance)
    clean_subject = (subject_str or "").strip()
    if subject_id is not None:
        subj = resolve_subject_for_assignment(db, subject_id=subject_id, subject_name=None)
    else:
        if len(clean_subject) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please select a valid existing subject.",
            )
        subj = (
            db.query(Subject)
            .filter(func.lower(func.trim(Subject.name)) == clean_subject.lower())
            .first()
        )
        if subj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Subject '{clean_subject}' not found. Please create it in Subject Management first.",
            )
        if not subj.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Subject '{subj.name}' is inactive.",
            )
    admin = principal.admin
    return {
        "is_teacher": False,
        "teacher_pk": None,
        "teacher_id": None,
        "subject_id": subj.id,
        "subject_name": subj.name,
        "actor_key": f"admin:{admin.id}",
        "actor_label": "AI-FaceRecognition",
        "created_by": admin.username,
    }


@router.post("/sessions/start", response_model=AttendanceSessionOut, status_code=status.HTTP_201_CREATED)
def start_attendance_session(
    payload: SessionStartRequest,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Create and persist an active live attendance session."""
    ctx = _resolve_recognition_context(
        db, principal, payload.subject, payload.subject_id, payload.teacher_id
    )
    clean_sid = payload.session_id.strip()
    existing = (
        db.query(AttendanceSession)
        .filter(AttendanceSession.session_id == clean_sid)
        .first()
    )
    if existing is not None:
        if principal.role == "teacher" and existing.teacher_pk != ctx["teacher_pk"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: session belongs to another teacher.",
            )
        return AttendanceSessionOut.model_validate(existing)

    stu_query = db.query(func.count(Student.id)).filter(Student.is_active.is_(True))
    if ctx["is_teacher"]:
        stu_query = stu_query.join(
            StudentSubject,
            (StudentSubject.student_pk == Student.id)
            & (StudentSubject.subject_id == ctx["subject_id"])
            & (StudentSubject.is_active.is_(True)),
        )
    total_students = stu_query.scalar() or 0

    session_row = AttendanceSession(
        session_id=clean_sid,
        teacher_pk=ctx["teacher_pk"],
        subject_id=ctx["subject_id"],
        subject=ctx["subject_name"],
        attendance_date=get_local_today(),
        started_at=datetime.now(timezone.utc),
        total_registered_students=int(total_students),
        status="Active",
        created_by=ctx["created_by"],
    )
    db.add(session_row)
    if ctx["is_teacher"] and ctx["teacher_id"]:
        record_audit_log(
            db,
            actor_role="teacher",
            actor_id=ctx["teacher_id"],
            action="START_ATTENDANCE_SESSION",
            target_type="session",
            target_id=clean_sid,
            subject_id=ctx["subject_id"],
            details=f"Started attendance session for {ctx['subject_name']}",
        )
    db.commit()
    db.refresh(session_row)
    return AttendanceSessionOut.model_validate(session_row)


@router.post("/sessions/finish", response_model=AttendanceSessionOut)
def finish_attendance_session(
    payload: SessionFinishRequest,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """Finalize and persist attendance session summary, releasing active session streaks."""
    ctx = _resolve_recognition_context(
        db, principal, payload.subject, payload.subject_id, payload.teacher_id
    )
    clean_sid = payload.session_id.strip()
    clean_subject = ctx["subject_name"]
    now_utc = datetime.now(timezone.utc)
    today = get_local_today()

    session_row = (
        db.query(AttendanceSession)
        .filter(AttendanceSession.session_id == clean_sid)
        .first()
    )
    if session_row is not None and principal.role == "teacher" and session_row.teacher_pk != ctx["teacher_pk"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: cannot finalize another teacher's attendance session.",
        )

    stu_query = db.query(func.count(Student.id)).filter(Student.is_active.is_(True))
    present_query = (
        db.query(func.count(func.distinct(AttendanceRecord.student_pk)))
        .join(Student, AttendanceRecord.student_pk == Student.id)
        .filter(
            Student.is_active.is_(True),
            AttendanceRecord.subject_id == ctx["subject_id"],
            AttendanceRecord.attendance_date == today,
        )
    )

    if ctx["is_teacher"]:
        stu_query = stu_query.join(
            StudentSubject,
            (StudentSubject.student_pk == Student.id)
            & (StudentSubject.subject_id == ctx["subject_id"])
            & (StudentSubject.is_active.is_(True)),
        )
        present_query = present_query.join(
            StudentSubject,
            (StudentSubject.student_pk == Student.id)
            & (StudentSubject.subject_id == ctx["subject_id"])
            & (StudentSubject.is_active.is_(True)),
        )

    total_students = stu_query.scalar() or 0
    present_count = present_query.scalar() or 0
    absent_count = max(int(total_students) - int(present_count), 0)

    if session_row is None:
        duration_sec = int(payload.duration_seconds or 0)
        session_row = AttendanceSession(
            session_id=clean_sid,
            teacher_pk=ctx["teacher_pk"],
            subject_id=ctx["subject_id"],
            subject=clean_subject,
            attendance_date=today,
            started_at=now_utc,
            ended_at=now_utc,
            duration_seconds=duration_sec,
            total_registered_students=int(total_students),
            students_recognized=max(payload.students_recognized, int(present_count)),
            present_count=int(present_count),
            absent_count=absent_count,
            unknown_count=payload.unknown_count,
            status="Completed",
            created_by=ctx["created_by"],
        )
        db.add(session_row)
    else:
        started_at = session_row.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        computed_duration = max(int((now_utc - started_at).total_seconds()), 0)
        session_row.ended_at = now_utc
        session_row.duration_seconds = (
            int(payload.duration_seconds)
            if payload.duration_seconds is not None
            else computed_duration
        )
        session_row.total_registered_students = int(total_students)
        session_row.students_recognized = max(payload.students_recognized, int(present_count))
        session_row.present_count = int(present_count)
        session_row.absent_count = absent_count
        session_row.unknown_count = payload.unknown_count
        session_row.status = "Completed"

    db.commit()
    db.refresh(session_row)

    _streak_tracker.clear_session(ctx["actor_key"], clean_subject, clean_sid)

    return AttendanceSessionOut.model_validate(session_row)


@router.post("/recognize", response_model=LiveRecognizeResponse)
def recognize_and_mark_attendance(
    payload: LiveRecognizeRequest,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    ctx = _resolve_recognition_context(
        db, principal, payload.subject, payload.subject_id, payload.teacher_id
    )
    ai_cfg = get_runtime_ai_settings(db)
    similarity_threshold = ai_cfg["similarity_threshold"]
    min_face_size_px = ai_cfg["min_face_size_px"]
    require_liveness = (
        payload.require_liveness
        if payload.require_liveness is not None
        else ai_cfg["liveness_enabled"]
    )
    required_frames = (
        payload.confirm_frames
        if payload.confirm_frames is not None
        else (
            ai_cfg["consecutive_frames_required"]
            if payload.session_id
            else 1
        )
    )

    emb_query = (
        db.query(FaceEmbedding)
        .join(Student, FaceEmbedding.student_pk == Student.id)
        .options(joinedload(FaceEmbedding.student))
        .filter(Student.is_active.is_(True), Student.biometric_consent.is_(True))
    )
    # Strict subject-based teacher isolation: only load embeddings for students actively enrolled in this teacher's subject
    if ctx["is_teacher"]:
        emb_query = emb_query.join(
            StudentSubject,
            (StudentSubject.student_pk == Student.id)
            & (StudentSubject.subject_id == ctx["subject_id"])
            & (StudentSubject.is_active.is_(True)),
        )
    stored_embeddings = emb_query.all()

    enrolled_items: List[EnrolledSampleItem] = []
    student_lookup: Dict[int, Student] = {}
    for emb_row in stored_embeddings:
        try:
            vec = bytes_to_embedding(emb_row.embedding_vector, emb_row.embedding_dim).copy()
        except ValueError:
            continue
        if not np.all(np.isfinite(vec)):
            continue
        norm = float(np.linalg.norm(vec))
        if norm <= 1e-8:
            continue
        if abs(norm - 1.0) > 1e-4:
            vec = (vec / norm).astype(np.float32)
        student_lookup[emb_row.student.id] = emb_row.student
        enrolled_items.append(
            EnrolledSampleItem(
                student_pk=emb_row.student.id,
                student_id=emb_row.student.student_id,
                full_name=emb_row.student.full_name,
                department=emb_row.student.department,
                section=emb_row.student.section,
                embedding=vec,
            )
        )

    engine = get_face_engine()
    try:
        rec_output = engine.recognize_frame(
            image_base64=payload.image_base64,
            enrolled_items=enrolled_items,
            similarity_threshold=similarity_threshold,
            min_face_size_px=min_face_size_px,
            require_liveness=require_liveness,
            previous_image_base64=payload.previous_image_base64,
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)) from err

    today = get_local_today()
    clean_subject = ctx["subject_name"]
    recognized_count = 0
    unknown_count = 0
    newly_marked_count = 0
    face_results: List[DetectedFaceResult] = []

    matched_pks_in_frame = {
        f.student_pk for f in rec_output.faces if f.matched and f.student_pk is not None
    }
    session_streaks: Dict[int, int] = {}
    if payload.session_id:
        session_streaks = _streak_tracker.update_frame(
            actor_key=ctx["actor_key"],
            subject=clean_subject,
            session_id=payload.session_id,
            matched_student_pks=matched_pks_in_frame,
        )

    for face in rec_output.faces:
        attendance_marked = False
        attendance_status = "Skipped"
        face_status = face.status
        consecutive_hits = 1

        if face.matched and face.student_pk is not None:
            recognized_count += 1
            consecutive_hits = (
                session_streaks.get(face.student_pk, 1) if payload.session_id else 1
            )
            matched_student = student_lookup.get(face.student_pk)

            if payload.auto_mark:
                # Strict rule: ONE STUDENT = ONE SUBJECT = ONE ATTENDANCE PER DAY
                existing = (
                    db.query(AttendanceRecord)
                    .filter(
                        AttendanceRecord.student_pk == face.student_pk,
                        AttendanceRecord.subject_id == ctx["subject_id"],
                        AttendanceRecord.attendance_date == today,
                    )
                    .first()
                )

                if existing is not None:
                    attendance_status = "Already Marked Today"
                    face_status = "Already Marked Today"
                    if payload.session_id and existing.session_id == payload.session_id:
                        _streak_tracker.record_marked(
                            ctx["actor_key"], clean_subject, payload.session_id, face.student_pk
                        )
                elif consecutive_hits < required_frames:
                    face_status = "Verifying"
                    attendance_status = f"Verifying ({consecutive_hits}/{required_frames})"
                else:
                    record = AttendanceRecord(
                        student_pk=face.student_pk,
                        teacher_pk=ctx["teacher_pk"],
                        subject_id=ctx["subject_id"],
                        session_id=payload.session_id,
                        subject=clean_subject,
                        semester=(matched_student.semester if matched_student else ""),
                        section=(matched_student.section if matched_student else "A"),
                        attendance_date=today,
                        attendance_time=datetime.now(timezone.utc),
                        status="Present",
                        confidence_score=face.confidence,
                        liveness_verified=bool(face.liveness_checked and face.liveness_passed),
                        marked_by=ctx["actor_label"],
                    )
                    try:
                        with db.begin_nested():
                            db.add(record)
                            db.flush()
                        attendance_marked = True
                        attendance_status = "Marked"
                        face_status = "Recognized"
                        newly_marked_count += 1
                        if payload.session_id:
                            _streak_tracker.record_marked(
                                ctx["actor_key"], clean_subject, payload.session_id, face.student_pk
                            )
                    except IntegrityError:
                        attendance_status = "Already Marked Today"
                        face_status = "Already Marked Today"
        else:
            unknown_count += 1
            consecutive_hits = 0

        should_write_log = True
        if face_status in ("Already Marked", "Already Marked Today"):
            # Prevent repeated Already Marked Today log entries in the database
            should_write_log = False
        elif face_status == "Verifying":
            should_write_log = False
        elif not face.matched and payload.session_id:
            should_write_log = _streak_tracker.should_log_nonmatch(
                ctx["actor_key"], clean_subject, payload.session_id, face_status
            )

        if should_write_log:
            db.add(
                RecognitionLog(
                    teacher_pk=ctx["teacher_pk"],
                    subject_id=ctx["subject_id"],
                    subject=clean_subject,
                    matched_student_pk=face.student_pk,
                    matched_student_id=face.student_id,
                    matched_student_name=face.full_name,
                    is_unknown=not face.matched,
                    similarity_score=face.confidence,
                    liveness_checked=face.liveness_checked,
                    liveness_passed=face.liveness_passed,
                    processing_time_ms=rec_output.processing_time_ms,
                    outcome=face_status,
                    notes=face.liveness_details or attendance_status,
                )
            )

        face_results.append(
            DetectedFaceResult(
                bbox=list(face.bbox),
                matched=face.matched,
                student_pk=face.student_pk,
                student_id=face.student_id,
                full_name=face.full_name,
                department=face.department,
                section=face.section,
                confidence=face.confidence,
                distance=face.distance,
                status=face_status,
                attendance_marked=attendance_marked,
                attendance_status=attendance_status,
                consecutive_hits=consecutive_hits,
                required_frames=required_frames,
                liveness_checked=face.liveness_checked,
                liveness_passed=face.liveness_passed,
                liveness_details=face.liveness_details,
            )
        )

    if rec_output.faces:
        db.commit()

    active_session_marked_count = (
        _streak_tracker.get_marked_count(ctx["actor_key"], clean_subject, payload.session_id)
        if payload.session_id
        else newly_marked_count
    )

    return LiveRecognizeResponse(
        subject=clean_subject,
        attendance_date=today,
        faces_detected=len(face_results),
        recognized_count=recognized_count,
        unknown_count=unknown_count,
        newly_marked_count=newly_marked_count,
        required_consecutive_frames=required_frames,
        active_session_marked_count=active_session_marked_count,
        processing_time_ms=rec_output.processing_time_ms,
        detector_backend=rec_output.detector_backend,
        model_name=rec_output.model_name,
        similarity_threshold=similarity_threshold,
        frame_width=rec_output.frame_width,
        frame_height=rec_output.frame_height,
        faces=face_results,
    )


def _serialize_log(log: RecognitionLog) -> RecognitionLogOut:
    return RecognitionLogOut(
        id=log.id,
        timestamp=log.timestamp,
        subject_id=log.subject_id,
        subject=log.subject,
        teacher_id=log.teacher.teacher_id if log.teacher else None,
        teacher_name=log.teacher.full_name if log.teacher else None,
        matched_student_id=log.matched_student_id,
        matched_student_name=log.matched_student_name,
        is_unknown=log.is_unknown,
        similarity_score=log.similarity_score,
        liveness_checked=log.liveness_checked,
        liveness_passed=log.liveness_passed,
        processing_time_ms=log.processing_time_ms,
        outcome=log.outcome,
        notes=log.notes,
    )


@router.get("/logs", response_model=RecognitionLogListResponse)
def list_recognition_logs(
    is_unknown: Optional[bool] = Query(None),
    log_date: Optional[date] = Query(None),
    subject_id: Optional[int] = Query(None),
    subject: Optional[str] = Query(None),
    teacher_id: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    """List recognition logs with filters; Teachers see only their own assigned subjects' logs."""
    query = db.query(RecognitionLog).options(joinedload(RecognitionLog.teacher))

    if principal.role == "teacher" and principal.teacher is not None:
        teacher = principal.teacher
        if teacher_id and teacher_id.strip().upper() != teacher.teacher_id.upper():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: cannot view another teacher's recognition logs.",
            )
        authorized_ids = get_authorized_subject_ids(db, teacher)
        if not authorized_ids:
            return RecognitionLogListResponse(items=[], total=0)
        if subject_id is not None or (subject and subject.strip()):
            target_subj = authorize_teacher_subject(db, teacher, subject_id=subject_id, subject_name=subject)
            query = query.filter(RecognitionLog.subject_id == target_subj.id)
        else:
            query = query.filter(RecognitionLog.subject_id.in_(authorized_ids))
        query = query.filter(
            (RecognitionLog.teacher_pk == teacher.id) | (RecognitionLog.teacher_pk.is_(None))
        )
    else:
        if subject_id is not None:
            query = query.filter(RecognitionLog.subject_id == subject_id)
        if subject and subject.strip():
            query = query.filter(RecognitionLog.subject.ilike(f"%{subject.strip()}%"))
        if teacher_id and teacher_id.strip():
            t_row = (
                db.query(Teacher)
                .filter(func.upper(Teacher.teacher_id) == teacher_id.strip().upper())
                .first()
            )
            if t_row is None:
                return RecognitionLogListResponse(items=[], total=0)
            query = query.filter(RecognitionLog.teacher_pk == t_row.id)

    if is_unknown is not None:
        query = query.filter(RecognitionLog.is_unknown.is_(is_unknown))
    if outcome and outcome.strip():
        query = query.filter(func.lower(RecognitionLog.outcome) == outcome.strip().lower())
    if log_date is not None:
        start_utc, end_utc = local_day_utc_bounds(log_date)
        query = query.filter(
            RecognitionLog.timestamp >= start_utc,
            RecognitionLog.timestamp <= end_utc,
        )

    total = query.count()
    items = (
        query.order_by(RecognitionLog.timestamp.desc()).offset(offset).limit(limit).all()
    )
    return RecognitionLogListResponse(
        items=[_serialize_log(item) for item in items],
        total=total,
    )


@router.delete("/logs/{log_id}")
def delete_recognition_log(
    log_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    """Admin-only deletion of a single recognition log entry."""
    row = db.query(RecognitionLog).filter(RecognitionLog.id == log_id).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recognition log not found.")
    db.delete(row)
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="DELETE_RECOGNITION_LOG",
        target_type="recognition_log",
        target_id=str(log_id),
        details=f"Deleted recognition log #{log_id}",
    )
    db.commit()
    return {"message": f"Recognition log #{log_id} deleted."}


@router.delete("/logs")
def clear_recognition_logs(
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    """Admin-only bulk clear of all recognition logs (attendance records remain untouched)."""
    deleted_count = db.query(RecognitionLog).delete()
    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="CLEAR_RECOGNITION_LOGS",
        target_type="recognition_log",
        target_id="ALL",
        details=f"Cleared {deleted_count} recognition log entries",
    )
    db.commit()
    return {"message": f"Cleared {deleted_count} recognition log entries.", "deleted_count": deleted_count}


@router.get("/performance", response_model=PerformanceMetricsOut)
def get_recognition_performance(
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user),
):
    settings = get_settings()
    ai_cfg = get_runtime_ai_settings(db)

    if principal.role == "teacher" and principal.teacher is not None:
        authorized_ids = get_authorized_subject_ids(db, principal.teacher)
        log_q = db.query(RecognitionLog).filter(
            RecognitionLog.subject_id.in_(authorized_ids) if authorized_ids else False,
            (RecognitionLog.teacher_pk == principal.teacher.id) | (RecognitionLog.teacher_pk.is_(None)),
        )
        total_logs = log_q.count()
        avg_ms = log_q.with_entities(func.avg(RecognitionLog.processing_time_ms)).scalar() or 0.0
        known_count = log_q.filter(RecognitionLog.is_unknown.is_(False)).count()
        unknown_count = log_q.filter(RecognitionLog.is_unknown.is_(True)).count()

        enrolled_stu_subq = (
            db.query(StudentSubject.student_pk)
            .filter(
                StudentSubject.subject_id.in_(authorized_ids) if authorized_ids else False,
                StudentSubject.is_active.is_(True),
            )
            .distinct()
        )
        embeddings_count = (
            db.query(func.count(FaceEmbedding.id))
            .filter(FaceEmbedding.student_pk.in_(enrolled_stu_subq))
            .scalar()
            or 0
        )
        enrolled_students_count = (
            db.query(func.count(func.distinct(FaceEmbedding.student_pk)))
            .filter(FaceEmbedding.student_pk.in_(enrolled_stu_subq))
            .scalar()
            or 0
        )
    else:
        total_logs = db.query(func.count(RecognitionLog.id)).scalar() or 0
        avg_ms = db.query(func.avg(RecognitionLog.processing_time_ms)).scalar() or 0.0
        known_count = (
            db.query(func.count(RecognitionLog.id))
            .filter(RecognitionLog.is_unknown.is_(False))
            .scalar()
            or 0
        )
        unknown_count = (
            db.query(func.count(RecognitionLog.id))
            .filter(RecognitionLog.is_unknown.is_(True))
            .scalar()
            or 0
        )
        embeddings_count = (
            db.query(func.count(FaceEmbedding.id))
            .join(Student, FaceEmbedding.student_pk == Student.id)
            .filter(Student.is_active.is_(True))
            .scalar()
            or 0
        )
        enrolled_students_count = (
            db.query(func.count(func.distinct(FaceEmbedding.student_pk)))
            .join(Student, FaceEmbedding.student_pk == Student.id)
            .filter(Student.is_active.is_(True))
            .scalar()
            or 0
        )

    return PerformanceMetricsOut(
        detector_backend=settings.face_detector_backend,
        recognition_model=settings.face_recognition_model,
        embedding_dimension=512,
        similarity_threshold=ai_cfg["similarity_threshold"],
        liveness_enabled=ai_cfg["liveness_enabled"],
        total_recognitions_logged=int(total_logs),
        avg_processing_time_ms=round(float(avg_ms), 2),
        known_match_count=int(known_count),
        unknown_detection_count=int(unknown_count),
        enrolled_embeddings_count=int(embeddings_count),
        enrolled_students_count=int(enrolled_students_count),
    )


@router.get("/settings")
def get_ai_settings(
    db: Session = Depends(get_db),
    _principal: AuthPrincipal = Depends(get_current_user),
):
    return get_runtime_ai_settings(db)


@router.put("/settings")
def update_ai_settings(
    payload: SystemSettingsUpdate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    updates = {
        "similarity_threshold": str(round(payload.similarity_threshold, 3)),
        "liveness_enabled": str(payload.liveness_enabled).lower(),
        "min_face_size_px": str(payload.min_face_size_px),
        "consecutive_frames_required": str(payload.consecutive_frames_required),
    }
    for key, value in updates.items():
        row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if row is None:
            db.add(SystemSetting(key=key, value=value))
        else:
            row.value = value
    db.commit()
    return get_runtime_ai_settings(db)
