"""Password hashing, JWT token handling, and strict server-side RBAC dependencies."""

import hashlib
import json
import re
import secrets
import string
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.config.settings import get_settings
from app.db.database import get_db
from app.db.models import Admin, AuthSession, Section, Subject, Teacher, TeacherAssignment, TeacherSubject

bearer_scheme = HTTPBearer(auto_error=False)

COMMON_WEAK_PASSWORDS = {
    "password",
    "password123",
    "12345678",
    "123456789",
    "qwerty123",
    "admin123",
    "admin@123",
    "changeme",
    "changeme123!",
    "letmein123",
    "welcome123",
}


@dataclass
class AuthPrincipal:
    role: str  # "admin" | "teacher"
    user_id: int
    identifier: str
    admin: Optional[Admin] = None
    teacher: Optional[Teacher] = None
    jti: Optional[str] = None


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def validate_password_strength(password: str) -> str:
    """Enforce strong password rules and reject common weak passwords."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if password.lower() in COMMON_WEAK_PASSWORDS:
        raise ValueError("Password is too common. Please choose a stronger password.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must include at least one number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must include at least one special character.")
    return password


def hash_reset_token(raw_token: str) -> str:
    """Hash a password reset token using SHA-256 before storing or querying."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_temporary_password(length: int = 12) -> str:
    """Generate a cryptographically secure temporary password meeting complexity rules."""
    upper = string.ascii_uppercase
    lower = string.ascii_lowercase
    digits = string.digits
    symbols = "!@#$%&*"
    all_chars = upper + lower + digits + symbols
    required = [
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(symbols),
    ]
    rest = [secrets.choice(all_chars) for _ in range(max(4, length - len(required)))]
    chars = required + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def create_access_token(
    subject: str,
    admin_id: Optional[int] = None,
    *,
    role: str = "admin",
    user_id: Optional[int] = None,
    teacher_pk: Optional[int] = None,
    teacher_id: Optional[str] = None,
    jti: Optional[str] = None,
    token_version: Optional[int] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    resolved_user_id = user_id if user_id is not None else (teacher_pk if role == "teacher" else admin_id)
    payload = {
        "sub": subject,
        "role": role,
        "user_id": resolved_user_id,
        "jti": jti or secrets.token_urlsafe(24),
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    if role == "admin" and admin_id is not None:
        payload["admin_id"] = admin_id
        if token_version is not None:
            payload["tv"] = token_version
    if role == "teacher":
        payload["teacher_pk"] = teacher_pk if teacher_pk is not None else resolved_user_id
        if teacher_id is not None:
            payload["teacher_id"] = teacher_id
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_auth_session(
    db: Session,
    *,
    role: str,
    user_id: int,
    expires_delta: Optional[timedelta] = None,
) -> tuple[str, datetime]:
    """Create and persist a fresh server-side session identifier (prevents session fixation)."""
    settings = get_settings()
    jti = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    db.add(
        AuthSession(
            jti=jti,
            role=role,
            user_id=user_id,
            expires_at=expires_at,
        )
    )
    db.flush()
    return jti, expires_at


def revoke_auth_session(db: Session, jti: Optional[str]) -> None:
    """Revoke a single tracked session by jti."""
    if not jti:
        return
    session_row = db.query(AuthSession).filter(AuthSession.jti == jti).first()
    if session_row and session_row.revoked_at is None:
        session_row.revoked_at = datetime.now(timezone.utc)


def revoke_all_user_sessions(db: Session, role: str, user_id: int) -> None:
    """Revoke all active tracked sessions for a given user."""
    now = datetime.now(timezone.utc)
    (
        db.query(AuthSession)
        .filter(
            AuthSession.role == role,
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
        .update({"revoked_at": now}, synchronize_session=False)
    )


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_current_user_allow_pw_change(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthPrincipal:
    """Authenticate either an Admin or a Teacher from Bearer JWT or HttpOnly session cookie."""
    settings = get_settings()
    raw_token = None
    if credentials is not None and credentials.credentials:
        raw_token = credentials.credentials
    else:
        cookie_token = request.cookies.get(settings.auth_cookie_name)
        if cookie_token:
            raw_token = cookie_token

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token or active session.",
        )

    payload = decode_access_token(raw_token)
    jti = payload.get("jti")
    if jti:
        session_row = db.query(AuthSession).filter(AuthSession.jti == jti).first()
        if session_row is not None:
            if session_row.revoked_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session has been logged out or revoked. Please log in again.",
                )
            if _as_utc(session_row.expires_at) <= datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session expired. Please log in again.",
                )

    role = payload.get("role")
    if role is None:
        role = "teacher" if payload.get("teacher_pk") else "admin"

    if role == "teacher":
        teacher_pk = payload.get("teacher_pk") or payload.get("user_id")
        if not teacher_pk:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload.",
            )
        teacher = db.query(Teacher).filter(Teacher.id == teacher_pk).first()
        if teacher is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Teacher account not found.",
            )
        if not teacher.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This teacher account has been deactivated. Contact the administrator.",
            )
        return AuthPrincipal(
            role="teacher",
            user_id=teacher.id,
            identifier=teacher.teacher_id,
            teacher=teacher,
            jti=jti,
        )

    if role == "admin":
        admin_id = payload.get("admin_id") or payload.get("user_id")
        if not admin_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload.",
            )
        admin = db.query(Admin).filter(Admin.id == admin_id, Admin.is_active.is_(True)).first()
        if admin is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Admin account not found or inactive.",
            )
        token_tv = payload.get("tv")
        if token_tv is not None and int(token_tv) != int(admin.token_version):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session invalidated. Please log in again.",
            )
        return AuthPrincipal(
            role="admin",
            user_id=admin.id,
            identifier=admin.username,
            admin=admin,
            jti=jti,
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid role in authentication token.",
    )


def get_current_user(
    principal: AuthPrincipal = Depends(get_current_user_allow_pw_change),
) -> AuthPrincipal:
    """Require authenticated user and block teachers who still have a pending password reset."""
    if principal.role == "teacher" and principal.teacher is not None:
        if principal.teacher.must_change_password:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Password change required on first login before accessing this resource.",
            )
    return principal


def get_current_admin(
    principal: AuthPrincipal = Depends(get_current_user),
) -> Admin:
    """Strictly require an authenticated Admin; reject Teachers with 403 Forbidden."""
    if principal.role != "admin" or principal.admin is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return principal.admin


def get_current_teacher(
    principal: AuthPrincipal = Depends(get_current_user),
) -> Teacher:
    """Strictly require an authenticated active Teacher who has changed temporary password."""
    if principal.role != "teacher" or principal.teacher is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher privileges required.",
        )
    return principal.teacher


def get_current_teacher_allow_pw_change(
    principal: AuthPrincipal = Depends(get_current_user_allow_pw_change),
) -> Teacher:
    """Allow an authenticated active Teacher even if must_change_password is True."""
    if principal.role != "teacher" or principal.teacher is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher privileges required.",
        )
    return principal.teacher


def get_active_teacher_subjects(db: Session, teacher: Teacher) -> list[TeacherSubject]:
    """Fetch all active subject links for a teacher."""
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
    if links:
        return links

    # Fallback check for legacy TeacherAssignment rows created outside /api/teachers
    legacy = (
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
    if legacy:
        for row in legacy:
            ts = TeacherSubject(
                teacher_pk=teacher.id,
                subject_id=row.subject_id,
                is_active=True,
                assigned_at=row.assigned_at,
            )
            db.add(ts)
        db.flush()
        return (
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
    return []


def get_authorized_subject_ids(db: Session, teacher: Teacher) -> set[int]:
    """Return set of active Subject IDs assigned to this teacher."""
    return {link.subject_id for link in get_active_teacher_subjects(db, teacher)}


def authorize_teacher_subject(
    db: Session,
    teacher: Teacher,
    subject_id: Optional[int] = None,
    subject_name: Optional[str] = None,
) -> Subject:
    """Resolve and strictly authorize a single assigned subject for a teacher."""
    links = get_active_teacher_subjects(db, teacher)
    if not links:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active subject assignment found for your account. Contact Administrator.",
        )

    if subject_id is not None:
        matched = next((lnk.subject for lnk in links if lnk.subject_id == subject_id), None)
        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You are not authorized to access subject ID {subject_id}.",
            )
        return matched

    clean_name = (subject_name or "").strip()
    if clean_name:
        matched = next(
            (lnk.subject for lnk in links if lnk.subject.name.strip().lower() == clean_name.lower()),
            None,
        )
        if matched is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You are not authorized to access subject '{clean_name}'.",
            )
        return matched

    if len(links) == 1:
        return links[0].subject

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="You have multiple assigned subjects. Please select a subject_id.",
    )


def get_active_teacher_assignment(db: Session, teacher: Teacher) -> TeacherSubject:
    """Backward-compatible helper returning the primary active subject link for a teacher."""
    links = get_active_teacher_subjects(db, teacher)
    if not links:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active subject assignment found for your account. Contact Administrator.",
        )
    return links[0]


def get_authorized_sections_for_teacher(
    db: Session,
    teacher: Teacher,
    subject_id: Optional[int] = None,
) -> set[str]:
    """Return uppercase names of sections authorized for this teacher."""
    from app.api.deps import get_section_options

    links = get_active_teacher_subjects(db, teacher)
    if not links:
        return set()

    if subject_id is not None:
        links = [lnk for lnk in links if lnk.subject_id == subject_id]
        if not links:
            return set()

    all_db_sections = db.query(Section.name, Section.is_active).all()
    active_upper = {
        row[0].strip().upper()
        for row in all_db_sections
        if row[0] and row[0].strip() and row[1]
    }
    inactive_upper = {
        row[0].strip().upper()
        for row in all_db_sections
        if row[0] and row[0].strip() and not row[1]
    }
    configured_upper = {
        str(opt).strip().upper()
        for opt in get_section_options(db)
        if str(opt).strip()
    }
    available_upper = (active_upper | configured_upper) - inactive_upper
    if not available_upper:
        return set()

    allowed_upper: set[str] = set()
    for lnk in links:
        subj = lnk.subject
        if subj is None:
            continue
        raw_assoc: list[str] = []
        if subj.associated_sections:
            try:
                parsed = json.loads(subj.associated_sections)
                if isinstance(parsed, list):
                    raw_assoc = [str(s).strip().upper() for s in parsed if str(s).strip()]
            except json.JSONDecodeError:
                raw_assoc = []
        if raw_assoc:
            for sec_u in raw_assoc:
                if sec_u in available_upper:
                    allowed_upper.add(sec_u)
        else:
            allowed_upper.update(available_upper)

    return allowed_upper
