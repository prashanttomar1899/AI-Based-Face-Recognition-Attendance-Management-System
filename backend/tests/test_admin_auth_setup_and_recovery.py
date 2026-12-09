"""Comprehensive security tests for First-Time Admin Setup, Single-Admin Enforcement,
Login Rate Limiting, Session Revocation, Forgot/Reset Password, and Owner CLI Recovery."""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def isolated_env(tmp_path):
    """Create a completely fresh SQLite DB and settings for each test."""
    db_path = tmp_path / "auth_sec_test.db"
    bio_dir = tmp_path / "biometrics"
    export_dir = tmp_path / "exports"

    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["BIOMETRIC_STORAGE_DIR"] = str(bio_dir)
    os.environ["EXPORT_STORAGE_DIR"] = str(export_dir)
    os.environ["SECRET_KEY"] = "test-secret-key-auth-security-suite-1234567890"
    os.environ["SMTP_HOST"] = ""
    os.environ["SMTP_FROM"] = ""
    os.environ["FRONTEND_BASE_URL"] = "http://localhost:5173"

    from app.config.settings import get_settings
    from app.core.rate_limit import reset_all_rate_limits
    from app.db import database

    get_settings.cache_clear()
    reset_all_rate_limits()

    # Rebind SQLAlchemy engine/SessionLocal to the fresh per-test SQLite file
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    new_engine = create_engine(
        os.environ["DATABASE_URL"],
        connect_args={"check_same_thread": False},
        future=True,
    )
    database.engine = new_engine
    database.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=new_engine, future=True)

    import app.db.init_db as init_db_mod
    import app.cli_reset_admin_password as cli_mod

    init_db_mod.engine = new_engine
    init_db_mod.SessionLocal = database.SessionLocal
    cli_mod.SessionLocal = database.SessionLocal

    from app.main import app

    with TestClient(app) as client:
        yield client, database.SessionLocal


def test_first_time_setup_and_single_admin_enforcement(isolated_env):
    client, _ = isolated_env

    # 1. Fresh DB has no admin
    status_resp = client.get("/api/auth/setup-status")
    assert status_resp.status_code == 200
    assert status_resp.json() == {"setup_required": True, "admin_exists": False}

    # 2. Validation checks (password mismatch / weak password)
    bad_pw = client.post(
        "/api/auth/setup",
        json={
            "full_name": "College Admin",
            "email": "admin@college.edu",
            "username": "college_admin",
            "password": "password",
            "confirm_password": "password",
        },
    )
    assert bad_pw.status_code == 422

    mismatch = client.post(
        "/api/auth/setup",
        json={
            "full_name": "College Admin",
            "email": "admin@college.edu",
            "username": "college_admin",
            "password": "StrongPassword1!",
            "confirm_password": "DifferentPassword1!",
        },
    )
    assert mismatch.status_code == 422

    # 3. Successful first Admin registration
    ok = client.post(
        "/api/auth/setup",
        json={
            "full_name": "College Admin",
            "email": "admin@college.edu",
            "username": "college_admin",
            "password": "StrongPassword1!",
            "confirm_password": "StrongPassword1!",
        },
    )
    assert ok.status_code == 201, ok.text

    # 4. Setup is now permanently marked complete
    status_after = client.get("/api/auth/setup-status")
    assert status_after.status_code == 200
    assert status_after.json() == {"setup_required": False, "admin_exists": True}

    # 5. Second Admin registration attempt via direct API call is rejected (403)
    second = client.post(
        "/api/auth/setup",
        json={
            "full_name": "Second Admin",
            "email": "attacker@college.edu",
            "username": "second_admin",
            "password": "StrongPassword2!",
            "confirm_password": "StrongPassword2!",
        },
    )
    assert second.status_code == 403


def test_login_generic_errors_rate_limiting_and_logout_revocation(isolated_env):
    client, _ = isolated_env

    client.post(
        "/api/auth/setup",
        json={
            "full_name": "College Admin",
            "email": "admin@college.edu",
            "username": "college_admin",
            "password": "StrongPassword1!",
            "confirm_password": "StrongPassword1!",
        },
    )

    # Generic error for unknown user vs wrong password
    unknown_resp = client.post(
        "/api/auth/login",
        json={"username": "nonexistent", "password": "StrongPassword1!"},
    )
    wrong_pw_resp = client.post(
        "/api/auth/login",
        json={"username": "college_admin", "password": "WrongPassword1!"},
    )
    assert unknown_resp.status_code == 401
    assert wrong_pw_resp.status_code == 401
    assert unknown_resp.json()["detail"] == wrong_pw_resp.json()["detail"]

    # Rate limit after 5 failed attempts for same identifier
    for _ in range(4):
        client.post(
            "/api/auth/login",
            json={"username": "college_admin", "password": "WrongPassword1!"},
        )
    locked = client.post(
        "/api/auth/login",
        json={"username": "college_admin", "password": "StrongPassword1!"},
    )
    assert locked.status_code == 429

    # Clear rate limits and verify login + logout invalidates session
    from app.core.rate_limit import reset_all_rate_limits

    reset_all_rate_limits()
    login_ok = client.post(
        "/api/auth/login",
        json={"username": "college_admin", "password": "StrongPassword1!"},
    )
    assert login_ok.status_code == 200
    token = login_ok.json()["access_token"]
    hdrs = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/auth/me", headers=hdrs).status_code == 200

    # Logout revokes session server-side
    logout_resp = client.post("/api/auth/logout", headers=hdrs)
    assert logout_resp.status_code == 200
    assert client.get("/api/auth/me", headers=hdrs).status_code == 401


def test_forgot_password_smtp_missing_and_full_reset_flow(isolated_env):
    client, SessionLocal = isolated_env

    client.post(
        "/api/auth/setup",
        json={
            "full_name": "College Admin",
            "email": "admin@college.edu",
            "username": "college_admin",
            "password": "OldPassword1!",
            "confirm_password": "OldPassword1!",
        },
    )

    # Login first to verify session invalidation after password reset
    login_res = client.post(
        "/api/auth/login",
        json={"username": "college_admin", "password": "OldPassword1!"},
    )
    assert login_res.status_code == 200
    old_hdrs = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 1. Missing SMTP configuration returns helpful message (not pretending email was sent)
    no_smtp = client.post("/api/auth/forgot-password", json={"email": "admin@college.edu"})
    assert no_smtp.status_code == 200
    assert no_smtp.json()["smtp_configured"] is False
    assert no_smtp.json()["email_sent"] is False
    assert "not configured" in no_smtp.json()["message"].lower()

    # 2. Configure SMTP and capture reset URL via mocked send_password_reset_email
    os.environ["SMTP_HOST"] = "smtp.example.com"
    os.environ["SMTP_FROM"] = "noreply@example.com"
    from app.config.settings import get_settings

    get_settings.cache_clear()

    captured_links = []

    def fake_send_email(recipient_email: str, reset_url: str, admin_name: str):
        captured_links.append((recipient_email, reset_url, admin_name))

    with patch("app.api.auth.send_password_reset_email", side_effect=fake_send_email):
        # Unregistered email returns same generic message and sends no email
        unreg = client.post("/api/auth/forgot-password", json={"email": "nobody@college.edu"})
        assert unreg.status_code == 200
        assert unreg.json()["smtp_configured"] is True
        assert len(captured_links) == 0

        # Registered email triggers reset email
        reg = client.post("/api/auth/forgot-password", json={"email": "admin@college.edu"})
        assert reg.status_code == 200
        assert reg.json()["smtp_configured"] is True
        assert len(captured_links) == 1

    reset_url = captured_links[0][1]
    raw_token = reset_url.split("token=")[-1]

    # Verify token endpoint accepts valid token
    assert client.get(f"/api/auth/reset-password/verify?token={raw_token}").status_code == 200

    # Reset password
    reset_ok = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "BrandNewPassword1!",
            "confirm_password": "BrandNewPassword1!",
        },
    )
    assert reset_ok.status_code == 200

    # Reused token is rejected
    reuse = client.post(
        "/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "AnotherPassword1!",
            "confirm_password": "AnotherPassword1!",
        },
    )
    assert reuse.status_code == 400

    # Old session is invalidated
    assert client.get("/api/auth/me", headers=old_hdrs).status_code == 401

    # Old password stops working; new password works
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "college_admin", "password": "OldPassword1!"},
        ).status_code
        == 401
    )
    new_login = client.post(
        "/api/auth/login",
        json={"username": "college_admin", "password": "BrandNewPassword1!"},
    )
    assert new_login.status_code == 200

    # Expired token test
    from app.core.security import hash_reset_token
    from app.db.models import Admin, PasswordResetToken

    db = SessionLocal()
    try:
        admin = db.query(Admin).first()
        expired_raw = "expired-test-token-value-1234567890"
        db.add(
            PasswordResetToken(
                admin_id=admin.id,
                token_hash=hash_reset_token(expired_raw),
                expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
            )
        )
        db.commit()
    finally:
        db.close()

    assert client.get(f"/api/auth/reset-password/verify?token={expired_raw}").status_code == 400


def test_owner_cli_password_recovery_and_session_invalidation(isolated_env):
    client, _ = isolated_env

    client.post(
        "/api/auth/setup",
        json={
            "full_name": "College Admin",
            "email": "admin@college.edu",
            "username": "college_admin",
            "password": "InitialPassword1!",
            "confirm_password": "InitialPassword1!",
        },
    )

    login_res = client.post(
        "/api/auth/login",
        json={"username": "college_admin", "password": "InitialPassword1!"},
    )
    assert login_res.status_code == 200
    old_hdrs = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    from app.cli_reset_admin_password import reset_admin_password_cli

    with patch("getpass.getpass", side_effect=["CliResetPass99!", "CliResetPass99!"]):
        rc = reset_admin_password_cli("college_admin")
        assert rc == 0

    # Existing session invalidated
    assert client.get("/api/auth/me", headers=old_hdrs).status_code == 401
    # New password works
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "college_admin", "password": "CliResetPass99!"},
        ).status_code
        == 200
    )
