"""Admin setup, Admin/Teacher authentication, session management, and password recovery routes."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Union

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import record_audit_log, serialize_teacher
from app.config.settings import get_settings
from app.core.email import is_smtp_configured, send_password_reset_email
from app.core.rate_limit import (
    check_login_rate_limit,
    clear_login_failures,
    record_failed_login,
)
from app.core.security import (
    AuthPrincipal,
    create_access_token,
    create_auth_session,
    get_current_admin,
    get_current_teacher_allow_pw_change,
    get_current_user_allow_pw_change,
    hash_password,
    hash_reset_token,
    revoke_all_user_sessions,
    revoke_auth_session,
    verify_password,
)
from app.db.database import get_db
from app.db.models import Admin, PasswordResetToken, SystemSetting, Teacher
from app.schemas.auth import (
    AdminOut,
    AdminProfileUpdate,
    AdminSetupRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    PasswordChangeRequest,
    ResetPasswordRequest,
    SetupStatusResponse,
    TeacherLoginRequest,
    TeacherTokenResponse,
    TokenResponse,
)
from app.schemas.teacher import TeacherOut

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

SETUP_COMPLETED_KEY = "initial_setup_completed"


def _set_session_cookie(response: Response, token: str, remember_me: bool, expire_minutes: int) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
        max_age=expire_minutes * 60 if remember_me else None,
    )


def _clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.auth_cookie_name,
        path="/",
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
    )


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.get("/setup-status", response_model=SetupStatusResponse)
def get_setup_status(db: Session = Depends(get_db)):
    """Check whether the single initial Admin account has been created."""
    admin_exists = db.query(Admin.id).first() is not None
    return SetupStatusResponse(
        setup_required=not admin_exists,
        admin_exists=admin_exists,
    )


@router.post("/setup", status_code=status.HTTP_201_CREATED)
def setup_initial_admin(payload: AdminSetupRequest, db: Session = Depends(get_db)):
    """Create the single initial Admin account on a fresh installation.

    Permanently disabled once any Admin exists. Uses an atomic transaction lock
    to prevent concurrent requests from creating multiple Admin accounts.
    """
    clean_username = payload.username.strip()
    clean_email = payload.email.strip().lower()
    clean_name = payload.full_name.strip()

    try:
        # Acquire immediate write lock on SQLite to serialize concurrent setup attempts
        if db.bind is not None and db.bind.dialect.name == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))

        if db.query(Admin.id).first() is not None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Initial admin setup has already been completed.",
            )

        existing_conflict = (
            db.query(Admin.id)
            .filter(
                (func.lower(Admin.username) == clean_username.lower())
                | (func.lower(Admin.email) == clean_email)
            )
            .first()
        )
        if existing_conflict is not None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username or email is already registered.",
            )

        admin = Admin(
            username=clean_username,
            email=clean_email,
            full_name=clean_name,
            password_hash=hash_password(payload.password),
            role="admin",
            is_active=True,
            token_version=1,
        )
        db.add(admin)
        db.flush()

        setting_row = (
            db.query(SystemSetting).filter(SystemSetting.key == SETUP_COMPLETED_KEY).first()
        )
        if setting_row is None:
            db.add(SystemSetting(key=SETUP_COMPLETED_KEY, value="true"))
        else:
            setting_row.value = "true"

        record_audit_log(
            db,
            actor_role="admin",
            actor_id=admin.username,
            action="INITIAL_ADMIN_SETUP",
            target_type="admin",
            target_id=admin.username,
            details="First-time initial administrator account created",
        )
        db.commit()
        db.refresh(admin)
    except HTTPException:
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admin setup conflict. An administrator account may already exist.",
        ) from exc

    return {
        "message": "Initial administrator account created successfully. Please sign in.",
        "admin": AdminOut.model_validate(admin),
    }


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    username_or_email = payload.username.strip()
    check_login_rate_limit(request, username_or_email)

    admin = (
        db.query(Admin)
        .filter(
            (func.lower(Admin.username) == username_or_email.lower())
            | (func.lower(Admin.email) == username_or_email.lower())
        )
        .first()
    )
    if admin is None or not verify_password(payload.password, admin.password_hash):
        record_failed_login(request, username_or_email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )
    if not admin.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This admin account is disabled.",
        )

    clear_login_failures(request, username_or_email)
    settings = get_settings()
    expire_minutes = settings.access_token_expire_minutes
    expires_delta = timedelta(minutes=expire_minutes)

    jti, _ = create_auth_session(
        db, role="admin", user_id=admin.id, expires_delta=expires_delta
    )
    token = create_access_token(
        subject=admin.username,
        admin_id=admin.id,
        role="admin",
        user_id=admin.id,
        jti=jti,
        token_version=admin.token_version,
        expires_delta=expires_delta,
    )
    db.commit()

    _set_session_cookie(response, token, payload.remember_me, expire_minutes)

    return TokenResponse(
        access_token=token,
        expires_in_minutes=expire_minutes,
        role="admin",
        admin=AdminOut.model_validate(admin),
    )


@router.post("/teacher/login", response_model=TeacherTokenResponse)
def teacher_login(
    payload: TeacherLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Authenticate an Admin-registered teacher using Teacher ID or Email."""
    clean_id = payload.identifier.strip()
    check_login_rate_limit(request, clean_id)

    teacher = (
        db.query(Teacher)
        .filter(
            (func.upper(Teacher.teacher_id) == clean_id.upper())
            | (func.lower(Teacher.email) == clean_id.lower())
        )
        .first()
    )
    if teacher is None or not verify_password(payload.password, teacher.password_hash):
        record_failed_login(request, clean_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Teacher ID/email or password.",
        )
    if not teacher.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your teacher account has been deactivated. Contact the administrator.",
        )

    clear_login_failures(request, clean_id)
    teacher_out = serialize_teacher(db, teacher)

    settings = get_settings()
    expire_minutes = settings.access_token_expire_minutes
    expires_delta = timedelta(minutes=expire_minutes)
    jti, _ = create_auth_session(
        db, role="teacher", user_id=teacher.id, expires_delta=expires_delta
    )
    token = create_access_token(
        subject=teacher.teacher_id,
        role="teacher",
        user_id=teacher.id,
        teacher_pk=teacher.id,
        teacher_id=teacher.teacher_id,
        jti=jti,
        expires_delta=expires_delta,
    )
    db.commit()

    _set_session_cookie(response, token, payload.remember_me, expire_minutes)

    return TeacherTokenResponse(
        access_token=token,
        expires_in_minutes=expire_minutes,
        role="teacher",
        must_change_password=teacher.must_change_password,
        teacher=teacher_out,
    )


@router.post("/teacher/change-password")
def teacher_change_password(
    payload: PasswordChangeRequest,
    db: Session = Depends(get_db),
    current_teacher: Teacher = Depends(get_current_teacher_allow_pw_change),
):
    """Allow an authenticated teacher to update their password and clear first-login flag."""
    if not verify_password(payload.current_password, current_teacher.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password.",
        )
    current_teacher.password_hash = hash_password(payload.new_password)
    current_teacher.must_change_password = False
    record_audit_log(
        db,
        actor_role="teacher",
        actor_id=current_teacher.teacher_id,
        action="CHANGE_PASSWORD",
        target_type="teacher",
        target_id=current_teacher.teacher_id,
        details="Teacher updated personal password",
    )
    db.commit()
    db.refresh(current_teacher)
    return {
        "message": "Password updated successfully.",
        "teacher": serialize_teacher(db, current_teacher),
    }


@router.post("/logout")
def logout(
    response: Response,
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user_allow_pw_change),
):
    """Revoke server-side session and clear HttpOnly session cookie."""
    revoke_auth_session(db, principal.jti)
    db.commit()
    _clear_session_cookie(response)
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=Union[AdminOut, TeacherOut])
def get_profile(
    db: Session = Depends(get_db),
    principal: AuthPrincipal = Depends(get_current_user_allow_pw_change),
):
    if principal.role == "teacher" and principal.teacher is not None:
        return serialize_teacher(db, principal.teacher)
    return AdminOut.model_validate(principal.admin)


@router.put("/profile", response_model=AdminOut)
def update_profile(
    payload: AdminProfileUpdate,
    db: Session = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    clean_email = payload.email.strip().lower()
    email_conflict = (
        db.query(Admin)
        .filter(func.lower(Admin.email) == clean_email, Admin.id != current_admin.id)
        .first()
    )
    if email_conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another admin account already uses this email address.",
        )
    current_admin.full_name = payload.full_name.strip()
    current_admin.email = clean_email
    db.commit()
    db.refresh(current_admin)
    return AdminOut.model_validate(current_admin)


@router.post("/change-password")
def change_password(
    payload: PasswordChangeRequest,
    db: Session = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    if not verify_password(payload.current_password, current_admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password.",
        )
    current_admin.password_hash = hash_password(payload.new_password)
    current_admin.token_version += 1
    revoke_all_user_sessions(db, "admin", current_admin.id)
    db.commit()
    return {"message": "Password updated successfully. Please sign in again."}


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    """Initiate Admin password recovery via single-use, hashed, 15-minute reset token."""
    if not is_smtp_configured():
        return ForgotPasswordResponse(
            email_sent=False,
            smtp_configured=False,
            message=(
                "Email recovery is not configured on this server. "
                "Use the owner-assisted local recovery CLI (python -m app.cli_reset_admin_password) "
                "with authorized server access to reset the Administrator password."
            ),
        )

    settings = get_settings()
    clean_email = payload.email.strip().lower()
    admin = (
        db.query(Admin)
        .filter(func.lower(Admin.email) == clean_email, Admin.is_active.is_(True))
        .first()
    )

    if admin is not None:
        now = datetime.now(timezone.utc)
        # Invalidate any previously issued unused reset tokens for this Admin
        (
            db.query(PasswordResetToken)
            .filter(
                PasswordResetToken.admin_id == admin.id,
                PasswordResetToken.used_at.is_(None),
            )
            .update({"used_at": now}, synchronize_session=False)
        )

        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_reset_token(raw_token)
        expires_at = now + timedelta(minutes=settings.password_reset_expire_minutes)
        db.add(
            PasswordResetToken(
                admin_id=admin.id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )
        db.commit()

        base_url = settings.frontend_base_url.rstrip("/")
        reset_url = f"{base_url}/reset-password?token={raw_token}"
        try:
            send_password_reset_email(admin.email, reset_url, admin.full_name)
        except RuntimeError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to send password reset email right now. Please check SMTP configuration or use local CLI recovery.",
            )

    return ForgotPasswordResponse(
        email_sent=True,
        smtp_configured=True,
        message=(
            "If an administrator account matches that email address, a password reset link has been sent."
        ),
    )


@router.get("/reset-password/verify")
def verify_reset_token(
    token: str = Query(..., min_length=16, max_length=256),
    db: Session = Depends(get_db),
):
    """Verify whether a password reset token is valid, unused, and unexpired."""
    token_hash = hash_reset_token(token.strip())
    record = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .first()
    )
    now = datetime.now(timezone.utc)
    if (
        record is None
        or record.used_at is not None
        or _as_utc(record.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid, expired, or has already been used.",
        )
    return {"valid": True}


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Complete Admin password reset using a valid single-use reset token."""
    token_hash = hash_reset_token(payload.token.strip())
    record = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .first()
    )
    now = datetime.now(timezone.utc)
    if (
        record is None
        or record.used_at is not None
        or _as_utc(record.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid, expired, or has already been used.",
        )

    admin = db.query(Admin).filter(Admin.id == record.admin_id, Admin.is_active.is_(True)).first()
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator account not found or inactive.",
        )

    admin.password_hash = hash_password(payload.new_password)
    admin.token_version += 1
    record.used_at = now
    revoke_all_user_sessions(db, "admin", admin.id)

    record_audit_log(
        db,
        actor_role="admin",
        actor_id=admin.username,
        action="PASSWORD_RESET",
        target_type="admin",
        target_id=admin.username,
        details="Admin password reset via single-use recovery token",
    )
    db.commit()
    _clear_session_cookie(response)
    return {"message": "Password has been reset successfully. You can now sign in."}
