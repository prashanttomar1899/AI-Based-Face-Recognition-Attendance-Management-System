"""Database initialization, lightweight column migrations, and default admin/settings seeding."""

import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.db.database import Base, SessionLocal, engine
from app.db.models import (
    AttendanceRecord,
    Section,
    Student,
    StudentSection,
    StudentSubject,
    Subject,
    SystemSetting,
    TeacherAssignment,
    TeacherSubject,
)


def _apply_lightweight_migrations() -> None:
    """Safely add new columns and indexes to existing SQLite tables if missing."""
    with engine.begin() as conn:
        if engine.dialect.name == "sqlite":
            admin_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(admins)")).fetchall()
            }
            if admin_cols and "token_version" not in admin_cols:
                conn.execute(
                    text("ALTER TABLE admins ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1")
                )

            emb_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(face_embeddings)")).fetchall()
            }
            if emb_cols and "pose_direction" not in emb_cols:
                conn.execute(
                    text("ALTER TABLE face_embeddings ADD COLUMN pose_direction VARCHAR(16)")
                )

            student_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(students)")).fetchall()
            }
            if student_cols and "section" not in student_cols:
                conn.execute(
                    text("ALTER TABLE students ADD COLUMN section VARCHAR(16) NOT NULL DEFAULT 'A'")
                )

            subj_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(subjects)")).fetchall()
            }
            if subj_cols:
                if "semester" not in subj_cols:
                    conn.execute(
                        text("ALTER TABLE subjects ADD COLUMN semester VARCHAR(32)")
                    )
                if "associated_sections" not in subj_cols:
                    conn.execute(
                        text("ALTER TABLE subjects ADD COLUMN associated_sections TEXT")
                    )

            att_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(attendance_records)")).fetchall()
            }
            if att_cols:
                if "teacher_pk" not in att_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_records ADD COLUMN teacher_pk INTEGER REFERENCES teachers(id) ON DELETE SET NULL")
                    )
                if "subject_id" not in att_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_records ADD COLUMN subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL")
                    )
                if "semester" not in att_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_records ADD COLUMN semester VARCHAR(32) NOT NULL DEFAULT ''")
                    )
                if "section" not in att_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_records ADD COLUMN section VARCHAR(32) NOT NULL DEFAULT 'A'")
                    )

            rec_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(recognition_logs)")).fetchall()
            }
            if rec_cols:
                if "teacher_pk" not in rec_cols:
                    conn.execute(
                        text("ALTER TABLE recognition_logs ADD COLUMN teacher_pk INTEGER REFERENCES teachers(id) ON DELETE SET NULL")
                    )
                if "subject_id" not in rec_cols:
                    conn.execute(
                        text("ALTER TABLE recognition_logs ADD COLUMN subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL")
                    )

            sess_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(attendance_sessions)")).fetchall()
            }
            if sess_cols:
                if "teacher_pk" not in sess_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_sessions ADD COLUMN teacher_pk INTEGER REFERENCES teachers(id) ON DELETE SET NULL")
                    )
                if "subject_id" not in sess_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_sessions ADD COLUMN subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL")
                    )
                if "semester" not in sess_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_sessions ADD COLUMN semester VARCHAR(32)")
                    )
                if "section" not in sess_cols:
                    conn.execute(
                        text("ALTER TABLE attendance_sessions ADD COLUMN section VARCHAR(32)")
                    )

            # Migrate teacher_assignments to drop semester and section columns if still present
            ta_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(teacher_assignments)")).fetchall()
            }
            if ta_cols and ("semester" in ta_cols or "section" in ta_cols):
                conn.execute(text("DROP INDEX IF EXISTS uq_active_teacher_assignment"))
                conn.execute(
                    text(
                        """
                        CREATE TABLE teacher_assignments_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            teacher_pk INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
                            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE RESTRICT,
                            is_active BOOLEAN NOT NULL DEFAULT 1,
                            assigned_at DATETIME NOT NULL,
                            unassigned_at DATETIME
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO teacher_assignments_new (id, teacher_pk, subject_id, is_active, assigned_at, unassigned_at)
                        SELECT id, teacher_pk, subject_id, is_active, assigned_at, unassigned_at
                        FROM teacher_assignments
                        """
                    )
                )
                conn.execute(text("DROP TABLE teacher_assignments"))
                conn.execute(text("ALTER TABLE teacher_assignments_new RENAME TO teacher_assignments"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_teacher_assignments_id ON teacher_assignments (id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_teacher_assignments_teacher_pk ON teacher_assignments (teacher_pk)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_teacher_assignments_subject_id ON teacher_assignments (subject_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_teacher_assignments_is_active ON teacher_assignments (is_active)"))

            # Drop legacy single-assignment unique index so teachers can hold multiple subjects
            conn.execute(text("DROP INDEX IF EXISTS uq_active_teacher_assignment"))

            # Migrate student_subjects to include semester & section columns
            ss_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(student_subjects)")).fetchall()
            }
            if ss_cols:
                if "semester" not in ss_cols:
                    conn.execute(
                        text("ALTER TABLE student_subjects ADD COLUMN semester VARCHAR(32) NOT NULL DEFAULT ''")
                    )
                if "section" not in ss_cols:
                    conn.execute(
                        text("ALTER TABLE student_subjects ADD COLUMN section VARCHAR(32) NOT NULL DEFAULT 'A'")
                    )

            # Drop legacy per-session unique indexes if present
            conn.execute(text("DROP INDEX IF EXISTS uq_attendance_student_subject_session"))
            conn.execute(text("DROP INDEX IF EXISTS uq_attendance_student_subject_name_session"))
            conn.execute(text("DROP INDEX IF EXISTS uq_attendance_student_subject_date_nosess"))

            # Migrate attendance_records to subject-wise daily rule:
            # ONE STUDENT = ONE SUBJECT = ONE ATTENDANCE PER DAY
            # Rebuild if session_id is missing or legacy table-level uq_attendance_student_date exists
            att_master_row = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type='table' AND name='attendance_records'")
            ).fetchone()
            att_sql = (att_master_row[0] or "") if att_master_row else ""
            if att_cols and ("session_id" not in att_cols or "uq_attendance_student_date" in att_sql):
                select_session_expr = "session_id" if "session_id" in att_cols else "NULL"
                # Archive any duplicate (student_pk, subject_id/subject, attendance_date) rows before indexing
                conn.execute(
                    text(
                        """
                        CREATE TABLE IF NOT EXISTS attendance_records_duplicate_archive (
                            original_id INTEGER,
                            student_pk INTEGER NOT NULL,
                            teacher_pk INTEGER,
                            subject_id INTEGER,
                            session_id VARCHAR(64),
                            subject VARCHAR(120) NOT NULL,
                            semester VARCHAR(32) NOT NULL DEFAULT '',
                            section VARCHAR(32) NOT NULL DEFAULT 'A',
                            attendance_date DATE NOT NULL,
                            attendance_time DATETIME NOT NULL,
                            status VARCHAR(32) NOT NULL DEFAULT 'Present',
                            confidence_score FLOAT NOT NULL,
                            liveness_verified BOOLEAN NOT NULL DEFAULT 0,
                            marked_by VARCHAR(64) NOT NULL DEFAULT 'AI-FaceRecognition',
                            archived_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        f"""
                        INSERT INTO attendance_records_duplicate_archive (
                            original_id, student_pk, teacher_pk, subject_id, session_id, subject,
                            semester, section, attendance_date, attendance_time,
                            status, confidence_score, liveness_verified, marked_by
                        )
                        SELECT
                            id, student_pk, teacher_pk, subject_id, {select_session_expr}, subject,
                            semester, section, attendance_date, attendance_time,
                            status, confidence_score, liveness_verified, marked_by
                        FROM (
                            SELECT
                                *,
                                ROW_NUMBER() OVER (
                                    PARTITION BY student_pk, COALESCE(CAST(subject_id AS TEXT), subject), attendance_date
                                    ORDER BY attendance_time ASC, id ASC
                                ) AS rn
                            FROM attendance_records
                        ) ranked
                        WHERE rn > 1
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TABLE attendance_records_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            student_pk INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                            teacher_pk INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
                            subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
                            session_id VARCHAR(64),
                            subject VARCHAR(120) NOT NULL,
                            semester VARCHAR(32) NOT NULL DEFAULT '',
                            section VARCHAR(32) NOT NULL DEFAULT 'A',
                            attendance_date DATE NOT NULL,
                            attendance_time DATETIME NOT NULL,
                            status VARCHAR(32) NOT NULL DEFAULT 'Present',
                            confidence_score FLOAT NOT NULL,
                            liveness_verified BOOLEAN NOT NULL DEFAULT 0,
                            marked_by VARCHAR(64) NOT NULL DEFAULT 'AI-FaceRecognition'
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        f"""
                        INSERT INTO attendance_records_new (
                            id, student_pk, teacher_pk, subject_id, session_id, subject,
                            semester, section, attendance_date, attendance_time,
                            status, confidence_score, liveness_verified, marked_by
                        )
                        SELECT
                            id, student_pk, teacher_pk, subject_id, {select_session_expr}, subject,
                            semester, section, attendance_date, attendance_time,
                            status, confidence_score, liveness_verified, marked_by
                        FROM (
                            SELECT
                                *,
                                ROW_NUMBER() OVER (
                                    PARTITION BY student_pk, COALESCE(CAST(subject_id AS TEXT), subject), attendance_date
                                    ORDER BY attendance_time ASC, id ASC
                                ) AS rn
                            FROM attendance_records
                        ) ranked
                        WHERE rn = 1
                        """
                    )
                )
                conn.execute(text("DROP TABLE attendance_records"))
                conn.execute(text("ALTER TABLE attendance_records_new RENAME TO attendance_records"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_id ON attendance_records (id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_student_pk ON attendance_records (student_pk)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_teacher_pk ON attendance_records (teacher_pk)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_subject_id ON attendance_records (subject_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_session_id ON attendance_records (session_id)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_subject ON attendance_records (subject)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_semester ON attendance_records (semester)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_section ON attendance_records (section)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_attendance_records_attendance_date ON attendance_records (attendance_date)"))

                # Restore any previously archived cross-subject attendance rows that do not conflict with (student_pk, subject_id, attendance_date)
                arch_exists = conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table' AND name='attendance_records_duplicate_archive'")
                ).fetchone()
                if arch_exists:
                    arch_rows = conn.execute(
                        text(
                            """
                            SELECT original_id, student_pk, teacher_pk, subject_id, session_id, subject,
                                   semester, section, attendance_date, attendance_time,
                                   status, confidence_score, liveness_verified, marked_by
                            FROM attendance_records_duplicate_archive
                            ORDER BY attendance_time ASC, original_id ASC
                            """
                        )
                    ).fetchall()
                    for row in arch_rows:
                        orig_id, spk, tpk, sid, sess_id, subj_name, sem, sec, att_dt, att_tm, st_val, conf, live_v, mk_by = row
                        if sid is not None:
                            conflict = conn.execute(
                                text(
                                    "SELECT 1 FROM attendance_records WHERE student_pk = :spk AND subject_id = :sid AND attendance_date = :dt"
                                ),
                                {"spk": spk, "sid": sid, "dt": att_dt},
                            ).fetchone()
                        else:
                            conflict = conn.execute(
                                text(
                                    "SELECT 1 FROM attendance_records WHERE student_pk = :spk AND subject_id IS NULL AND subject = :subj AND attendance_date = :dt"
                                ),
                                {"spk": spk, "subj": subj_name, "dt": att_dt},
                            ).fetchone()
                        if conflict is None:
                            conn.execute(
                                text(
                                    """
                                    INSERT INTO attendance_records (
                                        student_pk, teacher_pk, subject_id, session_id, subject,
                                        semester, section, attendance_date, attendance_time,
                                        status, confidence_score, liveness_verified, marked_by
                                    )
                                    VALUES (
                                        :spk, :tpk, :sid, :sess_id, :subj,
                                        :sem, :sec, :dt, :tm,
                                        :st, :conf, :live, :mk
                                    )
                                    """
                                ),
                                {
                                    "spk": spk,
                                    "tpk": tpk,
                                    "sid": sid,
                                    "sess_id": sess_id,
                                    "subj": subj_name,
                                    "sem": sem,
                                    "sec": sec,
                                    "dt": att_dt,
                                    "tm": att_tm,
                                    "st": st_val,
                                    "conf": conf,
                                    "live": live_v,
                                    "mk": mk_by,
                                },
                            )
                            conn.execute(
                                text("DELETE FROM attendance_records_duplicate_archive WHERE original_id = :oid AND student_pk = :spk AND attendance_date = :dt"),
                                {"oid": orig_id, "spk": spk, "dt": att_dt},
                            )

            if att_cols or att_master_row:
                has_subj_idx = conn.execute(
                    text("SELECT 1 FROM sqlite_master WHERE type='index' AND name='uq_attendance_student_subject_date'")
                ).fetchone()
                if not has_subj_idx and att_cols:
                    select_session_expr = "session_id" if "session_id" in att_cols else "NULL"
                    conn.execute(
                        text(
                            """
                            CREATE TABLE IF NOT EXISTS attendance_records_duplicate_archive (
                                original_id INTEGER,
                                student_pk INTEGER NOT NULL,
                                teacher_pk INTEGER,
                                subject_id INTEGER,
                                session_id VARCHAR(64),
                                subject VARCHAR(120) NOT NULL,
                                semester VARCHAR(32) NOT NULL DEFAULT '',
                                section VARCHAR(32) NOT NULL DEFAULT 'A',
                                attendance_date DATE NOT NULL,
                                attendance_time DATETIME NOT NULL,
                                status VARCHAR(32) NOT NULL DEFAULT 'Present',
                                confidence_score FLOAT NOT NULL,
                                liveness_verified BOOLEAN NOT NULL DEFAULT 0,
                                marked_by VARCHAR(64) NOT NULL DEFAULT 'AI-FaceRecognition',
                                archived_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                            )
                            """
                        )
                    )
                    conn.execute(
                        text(
                            f"""
                            INSERT INTO attendance_records_duplicate_archive (
                                original_id, student_pk, teacher_pk, subject_id, session_id, subject,
                                semester, section, attendance_date, attendance_time,
                                status, confidence_score, liveness_verified, marked_by
                            )
                            SELECT
                                id, student_pk, teacher_pk, subject_id, {select_session_expr}, subject,
                                semester, section, attendance_date, attendance_time,
                                status, confidence_score, liveness_verified, marked_by
                            FROM (
                                SELECT
                                    *,
                                    ROW_NUMBER() OVER (
                                        PARTITION BY student_pk, CASE WHEN subject_id IS NOT NULL THEN 'id:' || CAST(subject_id AS TEXT) ELSE 'name:' || subject END, attendance_date
                                        ORDER BY attendance_time ASC, id ASC
                                    ) AS rn
                                FROM attendance_records
                            ) ranked
                            WHERE rn > 1
                            """
                        )
                    )
                    conn.execute(
                        text(
                            """
                            DELETE FROM attendance_records
                            WHERE id IN (
                                SELECT id FROM (
                                    SELECT
                                        id,
                                        ROW_NUMBER() OVER (
                                            PARTITION BY student_pk, CASE WHEN subject_id IS NOT NULL THEN 'id:' || CAST(subject_id AS TEXT) ELSE 'name:' || subject END, attendance_date
                                            ORDER BY attendance_time ASC, id ASC
                                        ) AS rn
                                    FROM attendance_records
                                ) ranked
                                WHERE rn > 1
                            )
                            """
                        )
                    )
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_student_subject_date "
                        "ON attendance_records (student_pk, subject_id, attendance_date) "
                        "WHERE subject_id IS NOT NULL"
                    )
                )
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_student_subject_name_date "
                        "ON attendance_records (student_pk, subject, attendance_date) "
                        "WHERE subject_id IS NULL"
                    )
                )


def init_database(db: Session | None = None) -> None:
    """Create all tables and seed initial admin account and runtime defaults."""
    settings = get_settings()
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    _apply_lightweight_migrations()

    own_session = db is None
    if own_session:
        db = SessionLocal()

    try:
        defaults = {
            "similarity_threshold": str(settings.cosine_similarity_threshold),
            "liveness_enabled": str(settings.liveness_default_enabled).lower(),
            "min_face_size_px": str(settings.min_face_size_px),
            "consecutive_frames_required": str(settings.consecutive_frames_required),
            "section_options": json.dumps(settings.default_section_list),
        }
        for key, val in defaults.items():
            if db.query(SystemSetting).filter(SystemSetting.key == key).first() is None:
                db.add(SystemSetting(key=key, value=val))

        # Backfill sections table ONLY from existing students (do not auto-create default A..F sections until Admin creates one or a student uses one)
        existing_sections = {s.name.strip().upper(): s for s in db.query(Section).all()}
        student_sec_names = [
            row[0].strip()
            for row in db.query(Student.section).distinct().all()
            if row[0] and row[0].strip()
        ]
        for sec_name in student_sec_names:
            upper_key = sec_name.upper()
            if upper_key not in existing_sections:
                sec_obj = Section(name=sec_name, is_active=True)
                db.add(sec_obj)
                existing_sections[upper_key] = sec_obj

        # Backfill teacher_subjects from legacy active teacher_assignments
        existing_ts = {
            (row[0], row[1])
            for row in db.query(TeacherSubject.teacher_pk, TeacherSubject.subject_id).all()
        }
        for ta in db.query(TeacherAssignment).filter(TeacherAssignment.is_active == True).all():
            if (ta.teacher_pk, ta.subject_id) not in existing_ts:
                db.add(
                    TeacherSubject(
                        teacher_pk=ta.teacher_pk,
                        subject_id=ta.subject_id,
                        is_active=True,
                        assigned_at=ta.assigned_at,
                    )
                )
                existing_ts.add((ta.teacher_pk, ta.subject_id))

        # Backfill student_sections and student_subjects semester/section
        student_map = {s.id: s for s in db.query(Student).all()}
        existing_memberships = {
            row[0] for row in db.query(StudentSection.student_pk).all()
        }
        for student in student_map.values():
            if student.id not in existing_memberships:
                db.add(
                    StudentSection(
                        student_pk=student.id,
                        semester=student.semester,
                        section=student.section,
                    )
                )
        for ss in db.query(StudentSubject).all():
            st = student_map.get(ss.student_pk)
            if st:
                if not ss.semester:
                    ss.semester = st.semester
                if not ss.section:
                    ss.section = st.section

        # Backfill semester/section/subject_id on legacy attendance records
        legacy_records = db.query(AttendanceRecord).all()
        if legacy_records:
            subject_map = {s.name.strip().lower(): s for s in db.query(Subject).all()}
            for rec in legacy_records:
                st = student_map.get(rec.student_pk)
                if st and not rec.semester:
                    rec.semester = st.semester
                    rec.section = st.section
                if rec.subject_id is None and rec.subject:
                    subj_key = rec.subject.strip().lower()
                    subj = subject_map.get(subj_key)
                    if subj is None:
                        subj = Subject(name=rec.subject.strip(), is_active=True)
                        db.add(subj)
                        db.flush()
                        subject_map[subj_key] = subj
                    rec.subject_id = subj.id

            # Backfill student_subjects from existing attendance records where no enrollment row exists
            existing_enrollments = {
                (row[0], row[1])
                for row in db.query(StudentSubject.student_pk, StudentSubject.subject_id).all()
            }
            for rec in legacy_records:
                if rec.student_pk and rec.subject_id and (rec.student_pk, rec.subject_id) not in existing_enrollments:
                    st = student_map.get(rec.student_pk)
                    db.add(
                        StudentSubject(
                            student_pk=rec.student_pk,
                            subject_id=rec.subject_id,
                            semester=st.semester if st else rec.semester,
                            section=st.section if st else rec.section,
                            enrolled_by="system-migration",
                            is_active=True,
                        )
                    )
                    existing_enrollments.add((rec.student_pk, rec.subject_id))

        db.commit()
    finally:
        if own_session:
            db.close()
