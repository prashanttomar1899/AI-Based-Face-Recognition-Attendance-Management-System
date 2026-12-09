"""Shared API dependencies and runtime configuration helpers."""

import json
import re
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config.settings import get_settings
from app.db.models import AuditLog, Section, Subject, SystemSetting, Teacher, TeacherAssignment, TeacherSubject
from app.schemas.teacher import TeacherAssignmentOut, TeacherOut

SECTION_OPTIONS_KEY = "section_options"


def normalize_section_options(options: List[str]) -> List[str]:
    """Strip whitespace, validate lengths, and deduplicate section options preserving order."""
    cleaned: List[str] = []
    seen_upper: set[str] = set()
    for raw in options:
        item = str(raw).strip()
        if not item:
            continue
        if len(item) > 32:
            raise ValueError(f"Section option '{item}' exceeds 32 characters.")
        key = item.upper()
        if key not in seen_upper:
            seen_upper.add(key)
            cleaned.append(item)
    return cleaned


def ensure_section_exists(db: Session, section_name: str) -> Optional[Section]:
    """Create (or reactivate) a Section row when a student is registered/updated with that section."""
    clean = (section_name or "").strip()
    if not clean:
        return None
    existing = (
        db.query(Section)
        .filter(func.upper(Section.name) == clean.upper())
        .first()
    )
    if existing is not None:
        if not existing.is_active:
            existing.is_active = True
            db.flush()
        return existing
    sec = Section(name=clean, is_active=True)
    db.add(sec)
    db.flush()
    return sec


def sync_sections_system_setting(
    db: Session,
    *,
    added_name: Optional[str] = None,
    renamed_from: Optional[str] = None,
    renamed_to: Optional[str] = None,
    removed_name: Optional[str] = None,
) -> List[str]:
    """Keep SystemSetting('section_options') synchronized with section CRUD without wiping presets on empty DB."""
    row = db.query(SystemSetting).filter(SystemSetting.key == SECTION_OPTIONS_KEY).first()
    current_options: List[str] = []
    if row is not None and row.value:
        try:
            loaded = json.loads(row.value)
            if isinstance(loaded, list):
                current_options = normalize_section_options([str(x) for x in loaded])
        except json.JSONDecodeError:
            current_options = []
    if not current_options:
        current_options = list(get_settings().default_section_list)

    if renamed_from and renamed_to:
        updated = []
        replaced = False
        for item in current_options:
            if item.upper() == renamed_from.strip().upper():
                updated.append(renamed_to.strip())
                replaced = True
            else:
                updated.append(item)
        if not replaced:
            updated.append(renamed_to.strip())
        current_options = normalize_section_options(updated)

    if added_name:
        clean_add = added_name.strip()
        if clean_add and not any(x.upper() == clean_add.upper() for x in current_options):
            current_options.append(clean_add)

    if removed_name:
        clean_rem = removed_name.strip().upper()
        current_options = [x for x in current_options if x.upper() != clean_rem]

    serialized = json.dumps(current_options)
    if row is None:
        db.add(SystemSetting(key=SECTION_OPTIONS_KEY, value=serialized))
    else:
        row.value = serialized
    return current_options


def get_section_options(db: Session) -> List[str]:
    """Read configurable student section dropdown options preserving Admin ordering."""
    active_sections = (
        db.query(Section.name)
        .filter(Section.is_active.is_(True))
        .order_by(Section.id.asc())
        .all()
    )
    active_names = [r[0] for r in active_sections]
    active_upper_map = {name.strip().upper(): name for name in active_names}

    defaults = get_settings().default_section_list
    row = db.query(SystemSetting).filter(SystemSetting.key == SECTION_OPTIONS_KEY).first()
    if row is not None and row.value:
        raw_val = row.value.strip()
        parsed: List[str] = []
        if raw_val.startswith("["):
            try:
                loaded = json.loads(raw_val)
                if isinstance(loaded, list):
                    parsed = [str(x) for x in loaded]
            except json.JSONDecodeError:
                parsed = []
        else:
            parsed = [part.strip() for part in raw_val.split(",")]
        normalized = normalize_section_options(parsed)
        if active_names:
            # Merge active DB sections with configured dropdown presets in configured order
            combined = list(normalized)
            seen = {x.upper() for x in combined}
            for extra in active_names:
                if extra.upper() not in seen:
                    combined.append(extra)
                    seen.add(extra.upper())
            return [active_upper_map.get(item.upper(), item) for item in combined]
        if normalized:
            return normalized

    if active_names:
        return active_names
    return list(defaults)


def save_section_options(db: Session, options: List[str]) -> List[str]:
    """Persist configurable student section options to both Section table and SystemSetting."""
    normalized = normalize_section_options(options)
    if not normalized:
        raise ValueError("At least one valid section option is required.")

    existing = {s.name.strip().upper(): s for s in db.query(Section).all()}
    desired_upper = {opt.upper(): opt for opt in normalized}

    for sec in existing.values():
        if sec.name.strip().upper() not in desired_upper:
            sec.is_active = False

    for opt in normalized:
        upper = opt.upper()
        if upper in existing:
            existing[upper].name = opt
            existing[upper].is_active = True
        else:
            db.add(Section(name=opt, is_active=True))

    serialized = json.dumps(normalized)
    row = db.query(SystemSetting).filter(SystemSetting.key == SECTION_OPTIONS_KEY).first()
    if row is None:
        db.add(SystemSetting(key=SECTION_OPTIONS_KEY, value=serialized))
    else:
        row.value = serialized
    db.commit()
    return normalized


def canonicalize_section(raw_section: str, configured_options: List[str]) -> str:
    """Match input section case-insensitively to configured option casing when present."""
    clean = raw_section.strip()
    lookup = {opt.upper(): opt for opt in configured_options}
    matched = lookup.get(clean.upper())
    if matched is not None:
        return matched
    return clean.upper() if len(clean) == 1 else clean


def get_runtime_ai_settings(db: Session) -> dict:
    """Read persisted AI settings with fallback to environment defaults."""
    defaults = get_settings()
    rows = {row.key: row.value for row in db.query(SystemSetting).all()}

    try:
        similarity_threshold = float(
            rows.get("similarity_threshold", defaults.cosine_similarity_threshold)
        )
    except ValueError:
        similarity_threshold = defaults.cosine_similarity_threshold

    liveness_raw = rows.get("liveness_enabled", str(defaults.liveness_default_enabled))
    liveness_enabled = str(liveness_raw).strip().lower() in {"1", "true", "yes", "on"}

    try:
        min_face_size_px = int(rows.get("min_face_size_px", defaults.min_face_size_px))
    except ValueError:
        min_face_size_px = defaults.min_face_size_px

    try:
        consecutive_frames_required = int(
            rows.get("consecutive_frames_required", defaults.consecutive_frames_required)
        )
    except ValueError:
        consecutive_frames_required = defaults.consecutive_frames_required

    return {
        "similarity_threshold": similarity_threshold,
        "liveness_enabled": liveness_enabled,
        "min_face_size_px": min_face_size_px,
        "consecutive_frames_required": max(1, min(10, consecutive_frames_required)),
    }


def serialize_teacher(db: Session, teacher: Teacher) -> TeacherOut:
    """Serialize a Teacher ORM model along with all active assigned subjects."""
    links = (
        db.query(TeacherSubject)
        .join(Subject, Subject.id == TeacherSubject.subject_id)
        .options(joinedload(TeacherSubject.subject))
        .filter(
            TeacherSubject.teacher_pk == teacher.id,
            TeacherSubject.is_active.is_(True),
            Subject.is_active.is_(True),
        )
        .order_by(TeacherSubject.assigned_at.asc(), TeacherSubject.id.asc())
        .all()
    )
    assigned_out: List[TeacherAssignmentOut] = []
    for lnk in links:
        if lnk.subject is not None:
            assigned_out.append(
                TeacherAssignmentOut(
                    id=lnk.id,
                    subject_id=lnk.subject_id,
                    subject_name=lnk.subject.name,
                    subject_code=lnk.subject.subject_code,
                    is_active=lnk.is_active,
                    assigned_at=lnk.assigned_at,
                )
            )

    if not assigned_out:
        legacy_assignments = (
            db.query(TeacherAssignment)
            .join(Subject, Subject.id == TeacherAssignment.subject_id)
            .options(joinedload(TeacherAssignment.subject))
            .filter(
                TeacherAssignment.teacher_pk == teacher.id,
                TeacherAssignment.is_active.is_(True),
                Subject.is_active.is_(True),
            )
            .all()
        )
        for la in legacy_assignments:
            if la.subject is not None:
                assigned_out.append(
                    TeacherAssignmentOut(
                        id=la.id,
                        subject_id=la.subject_id,
                        subject_name=la.subject.name,
                        subject_code=la.subject.subject_code,
                        is_active=la.is_active,
                        assigned_at=la.assigned_at,
                    )
                )

    return TeacherOut(
        id=teacher.id,
        teacher_id=teacher.teacher_id,
        full_name=teacher.full_name,
        email=teacher.email,
        role=teacher.role,
        is_active=teacher.is_active,
        must_change_password=teacher.must_change_password,
        created_at=teacher.created_at,
        updated_at=teacher.updated_at,
        assignment=assigned_out[0] if assigned_out else None,
        assigned_subjects=assigned_out,
    )


def generate_next_teacher_id(db: Session) -> str:
    """Generate the next unique auto-incremented Teacher ID (e.g., TCH-0001)."""
    existing_ids = [row[0] for row in db.query(Teacher.teacher_id).all()]
    max_num = 0
    for tid in existing_ids:
        match = re.match(r"^TCH[-_]?(\d+)$", str(tid).strip().upper())
        if match:
            max_num = max(max_num, int(match.group(1)))
    candidate_num = max_num + 1
    while True:
        candidate = f"TCH-{candidate_num:04d}"
        exists = db.query(Teacher.id).filter(func.upper(Teacher.teacher_id) == candidate).first()
        if not exists:
            return candidate
        candidate_num += 1


def resolve_subject_for_assignment(
    db: Session,
    subject_id: Optional[int],
    subject_name: Optional[str],
    subject_code: Optional[str] = None,
) -> Subject:
    """Resolve an active Subject by ID or find/create by name for teacher assignment."""
    if subject_id is not None:
        subj = db.query(Subject).filter(Subject.id == subject_id).first()
        if subj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Subject with ID {subject_id} not found.",
            )
        if not subj.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Subject '{subj.name}' is inactive.",
            )
        return subj

    clean_name = (subject_name or "").strip()
    if len(clean_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid subject name or subject_id is required.",
        )

    existing = (
        db.query(Subject)
        .filter(func.lower(Subject.name) == clean_name.lower())
        .first()
    )
    if existing is not None:
        if not existing.is_active:
            existing.is_active = True
            db.flush()
        return existing

    clean_code = subject_code.strip().upper() if subject_code and subject_code.strip() else None
    if clean_code:
        code_conflict = (
            db.query(Subject)
            .filter(func.upper(Subject.subject_code) == clean_code)
            .first()
        )
        if code_conflict is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Subject code '{clean_code}' is already used by '{code_conflict.name}'.",
            )

    new_subj = Subject(
        name=clean_name,
        subject_code=clean_code,
        is_active=True,
    )
    db.add(new_subj)
    db.flush()
    return new_subj


def record_audit_log(
    db: Session,
    *,
    actor_role: str,
    actor_id: str,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    subject_id: Optional[int] = None,
    details: Optional[str] = None,
) -> None:
    """Append an audit entry in the current DB transaction for Admin oversight."""
    db.add(
        AuditLog(
            actor_role=actor_role,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            subject_id=subject_id,
            details=details,
        )
    )

