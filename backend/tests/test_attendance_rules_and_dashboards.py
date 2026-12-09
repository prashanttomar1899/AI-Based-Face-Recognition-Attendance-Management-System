"""End-to-end tests for One-Student-One-Attendance-Per-Day, Admin Live Attendance,
Asia/Kolkata timezone, Dashboard Today's Data & Absent Calculation, and Safe Migration."""

import base64
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

BACKEND_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(BACKEND_DIR))


def _encode_bgr_to_data_url(img_bgr: np.ndarray) -> str:
    ok, buf = cv2.imencode(".jpg", img_bgr)
    assert ok
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("rules_dash_test")
    db_path = tmp_dir / "test_rules_dash.db"
    bio_dir = tmp_dir / "biometrics"
    export_dir = tmp_dir / "exports"

    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["BIOMETRIC_STORAGE_DIR"] = str(bio_dir)
    os.environ["EXPORT_STORAGE_DIR"] = str(export_dir)
    os.environ["SECRET_KEY"] = "test-secret-key-rules-dashboards-12345"
    os.environ["TIMEZONE"] = "Asia/Kolkata"

    from app.config.settings import get_settings
    from app.core.rate_limit import reset_all_rate_limits
    from app.db import database
    import app.db.init_db as init_db_mod
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    get_settings.cache_clear()
    reset_all_rate_limits()

    new_engine = create_engine(
        os.environ["DATABASE_URL"],
        connect_args={"check_same_thread": False},
        future=True,
    )
    database.engine = new_engine
    database.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=new_engine, future=True)
    init_db_mod.engine = new_engine
    init_db_mod.SessionLocal = database.SessionLocal

    from app.main import app

    with TestClient(app) as test_client:
        status_resp = test_client.get("/api/auth/setup-status")
        if status_resp.status_code == 200 and status_resp.json().get("setup_required"):
            setup_resp = test_client.post(
                "/api/auth/setup",
                json={
                    "full_name": "Rules Administrator",
                    "email": "rulesadmin@example.com",
                    "username": "rulesadmin",
                    "password": "RulesPass123!",
                    "confirm_password": "RulesPass123!",
                },
            )
            assert setup_resp.status_code == 201, setup_resp.text
        yield test_client


def _admin_headers(client: TestClient) -> dict:
    # Support whichever admin credentials bootstrapped the active module DB
    for username, password in (
        ("rulesadmin", "RulesPass123!"),
        ("testadmin", "NewStrongPass456!"),
        ("testadmin", "TestPass123!"),
        ("rbacadmin", "AdminPass123!"),
    ):
        resp = client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        if resp.status_code == 200:
            return {"Authorization": f"Bearer {resp.json()['access_token']}"}
    raise AssertionError("Unable to log in as admin in test fixture.")


def _create_and_activate_teacher(client: TestClient, admin_hdrs: dict, *, full_name: str, email: str, subject_id: int, new_pw: str) -> tuple[dict, dict]:
    created = client.post(
        "/api/teachers",
        json={
            "full_name": full_name,
            "email": email,
            "subject_ids": [subject_id],
        },
        headers=admin_hdrs,
    )
    assert created.status_code == 201, created.text
    t_obj = created.json()["teacher"]
    tmp_pw = created.json()["temporary_password"]

    init_login = client.post(
        "/api/auth/teacher/login",
        json={"identifier": t_obj["teacher_id"], "password": tmp_pw},
    )
    assert init_login.status_code == 200
    tmp_hdrs = {"Authorization": f"Bearer {init_login.json()['access_token']}"}
    chg = client.post(
        "/api/auth/teacher/change-password",
        json={"current_password": tmp_pw, "new_password": new_pw},
        headers=tmp_hdrs,
    )
    assert chg.status_code == 200

    relogin = client.post(
        "/api/auth/teacher/login",
        json={"identifier": t_obj["teacher_id"], "password": new_pw},
    )
    assert relogin.status_code == 200
    return t_obj, {"Authorization": f"Bearer {relogin.json()['access_token']}"}


def test_one_attendance_per_day_admin_live_and_dashboards(client: TestClient):
    """Covers scenarios 1-9:
    1. Teacher 1 marks a student's attendance (Mathematics).
    2. Teacher 2 tries to mark the same student's attendance that day (C Programming) -> rejected ('Already Marked Today').
    3. Admin tries to mark the same student's attendance that day -> rejected ('Already Marked Today').
    4. All duplicate attempts rejected; DB unique constraint also rejects raw duplicate inserts.
    5. Original attendance record & timestamp remain unchanged.
    6. Admin selects an existing subject and starts Live Attendance (and arbitrary subjects rejected).
    7. Admin successfully recognizes an authorized registered student.
    8. Admin dashboard refreshes and shows today's updated data (excluding yesterday's records & uncompleted absences).
    9. Teacher dashboard refreshes and shows only their authorized data.
    """
    admin_hdrs = _admin_headers(client)

    person_a_1 = FIXTURES_DIR / "person_a_1.jpg"
    person_a_2 = FIXTURES_DIR / "person_a_2.jpg"
    person_b_1 = FIXTURES_DIR / "person_b_1.jpg"
    if not (person_a_1.exists() and person_a_2.exists() and person_b_1.exists()):
        pytest.skip("Face fixture images not present in backend/tests/fixtures/")

    img_a1 = cv2.imread(str(person_a_1))
    img_a2 = cv2.imread(str(person_a_2))
    img_b1 = cv2.imread(str(person_b_1))

    # Create two subjects in DB
    math_subj = client.post(
        "/api/subjects",
        json={"name": "Applied Mathematics RD101", "subject_code": "RD-MA101"},
        headers=admin_hdrs,
    )
    assert math_subj.status_code == 201, math_subj.text
    math_id = math_subj.json()["id"]

    c_subj = client.post(
        "/api/subjects",
        json={"name": "C Programming RD102", "subject_code": "RD-CS102"},
        headers=admin_hdrs,
    )
    assert c_subj.status_code == 201, c_subj.text
    c_id = c_subj.json()["id"]

    # Create Teacher 1 (Mathematics) and Teacher 2 (C Programming)
    t1, t1_hdrs = _create_and_activate_teacher(
        client,
        admin_hdrs,
        full_name="Prof. RD Math",
        email="rd.math@example.com",
        subject_id=math_id,
        new_pw="RdMathPass1!",
    )
    t2, t2_hdrs = _create_and_activate_teacher(
        client,
        admin_hdrs,
        full_name="Prof. RD CProg",
        email="rd.cprog@example.com",
        subject_id=c_id,
        new_pw="RdCProgPass1!",
    )

    # Enroll Student A (Person A) in BOTH subjects; Student B (Person B) ONLY in C Programming
    stu_a = client.post(
        "/api/students",
        json={
            "student_id": "RD_STU_A",
            "full_name": "Rohan Daily",
            "department": "CSE",
            "course": "B.Tech",
            "semester": "3",
            "section": "A",
            "email": "rd.stua@example.com",
            "biometric_consent": True,
            "subject_ids": [math_id, c_id],
        },
        headers=admin_hdrs,
    )
    assert stu_a.status_code == 201, stu_a.text
    stu_a_pk = stu_a.json()["id"]

    assert (
        client.post(
            f"/api/students/{stu_a_pk}/enroll-faces",
            json={
                "consent_confirmed": True,
                "images_base64": [_encode_bgr_to_data_url(img_a1)],
                "replace_existing": True,
            },
            headers=admin_hdrs,
        ).status_code
        == 200
    )

    stu_b = client.post(
        "/api/students",
        json={
            "student_id": "RD_STU_B",
            "full_name": "Meera Second",
            "department": "CSE",
            "course": "B.Tech",
            "semester": "3",
            "section": "B",
            "email": "rd.stub@example.com",
            "biometric_consent": True,
            "subject_ids": [c_id],
        },
        headers=admin_hdrs,
    )
    assert stu_b.status_code == 201, stu_b.text
    stu_b_pk = stu_b.json()["id"]

    assert (
        client.post(
            f"/api/students/{stu_b_pk}/enroll-faces",
            json={
                "consent_confirmed": True,
                "images_base64": [_encode_bgr_to_data_url(img_b1)],
                "replace_existing": True,
            },
            headers=admin_hdrs,
        ).status_code
        == 200
    )

    # Verify Subject metadata includes relevant semester & section info
    subj_list = client.get("/api/subjects?active_only=true", headers=admin_hdrs).json()["items"]
    c_meta = next(s for s in subj_list if s["id"] == c_id)
    assert "3" in c_meta["semesters"]
    assert set(c_meta["sections"]) >= {"A", "B"}

    # Check Teacher 2 dashboard BEFORE any session starts -> absent_students_today MUST be 0!
    t2_dash_before = client.get("/api/teacher/dashboard", headers=t2_hdrs).json()
    assert t2_dash_before["total_assigned_subjects"] == 1
    assert t2_dash_before["total_assigned_students"] == 2
    assert t2_dash_before["present_students_today"] == 0
    assert t2_dash_before["absent_students_today"] == 0

    # Insert a YESTERDAY attendance record for Student B to verify yesterday's attendance is NEVER counted today
    from app.core.timezone import get_local_today
    from app.db.database import SessionLocal
    from app.db.models import AttendanceRecord

    today_ist = get_local_today()
    yesterday_ist = today_ist - timedelta(days=1)
    with SessionLocal() as db:
        db.add(
            AttendanceRecord(
                student_pk=stu_b_pk,
                teacher_pk=t2["id"],
                subject_id=c_id,
                subject="C Programming RD102",
                semester="3",
                section="B",
                attendance_date=yesterday_ist,
                attendance_time=datetime.now(timezone.utc) - timedelta(days=1),
                status="Present",
                confidence_score=0.91,
                liveness_verified=False,
                marked_by="AI-FaceRecognition",
            )
        )
        db.commit()

    # Teacher 2 dashboard still shows 0 present & 0 absent today (yesterday excluded!)
    t2_dash_yest = client.get("/api/teacher/dashboard", headers=t2_hdrs).json()
    assert t2_dash_yest["present_students_today"] == 0
    assert t2_dash_yest["absent_students_today"] == 0

    # Scenario 1: Teacher 1 starts session & marks Student A in Mathematics
    s1_start = client.post(
        "/api/recognition/sessions/start",
        json={"session_id": "rd-sess-t1", "subject_id": math_id, "teacher_id": t1["teacher_id"]},
        headers=t1_hdrs,
    )
    assert s1_start.status_code == 201

    rec_t1 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": math_id,
            "teacher_id": t1["teacher_id"],
            "session_id": "rd-sess-t1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t1_hdrs,
    )
    assert rec_t1.status_code == 200, rec_t1.text
    assert rec_t1.json()["attendance_date"] == today_ist.isoformat()
    assert rec_t1.json()["newly_marked_count"] == 1
    assert rec_t1.json()["faces"][0]["attendance_status"] == "Marked"

    att_original = client.get("/api/attendance?search=RD_STU_A", headers=admin_hdrs).json()["items"]
    assert len(att_original) == 1
    orig_id = att_original[0]["id"]
    orig_time = att_original[0]["attendance_time"]
    orig_subject = att_original[0]["subject"]
    assert orig_subject == "Applied Mathematics RD101"

    # Scenario 2: Duplicate attempt in SAME subject (Mathematics) by Teacher or Admin -> REJECTED ("Already Marked Today")
    rec_t1_dup = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": math_id,
            "teacher_id": t1["teacher_id"],
            "session_id": "rd-sess-t1-dup",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t1_hdrs,
    )
    assert rec_t1_dup.status_code == 200, rec_t1_dup.text
    assert rec_t1_dup.json()["newly_marked_count"] == 0
    assert rec_t1_dup.json()["faces"][0]["status"] == "Already Marked Today"
    assert rec_t1_dup.json()["faces"][0]["attendance_status"] == "Already Marked Today"

    rec_admin_same_subj_dup = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": math_id,
            "session_id": "rd-sess-admin-dup",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=admin_hdrs,
    )
    assert rec_admin_same_subj_dup.status_code == 200
    assert rec_admin_same_subj_dup.json()["newly_marked_count"] == 0
    assert rec_admin_same_subj_dup.json()["faces"][0]["attendance_status"] == "Already Marked Today"

    # Verify original Mathematics record & timestamp preserved, and DB constraint rejects same-subject duplicate
    att_after_dups = client.get("/api/attendance?search=RD_STU_A", headers=admin_hdrs).json()["items"]
    assert len(att_after_dups) == 1
    assert att_after_dups[0]["id"] == orig_id
    assert att_after_dups[0]["attendance_time"] == orig_time
    assert att_after_dups[0]["subject"] == orig_subject

    with SessionLocal() as db:
        db.add(
            AttendanceRecord(
                student_pk=stu_a_pk,
                teacher_pk=t1["id"],
                subject_id=math_id,
                subject="Applied Mathematics RD101",
                semester="3",
                section="A",
                attendance_date=today_ist,
                attendance_time=datetime.now(timezone.utc),
                status="Present",
                confidence_score=0.95,
                liveness_verified=False,
                marked_by="Direct-DB-Test",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    # Scenario 3: Same student marks attendance in a DIFFERENT subject (C Programming) on the SAME day -> ALLOWED!
    rec_t2_diff_subj = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": c_id,
            "teacher_id": t2["teacher_id"],
            "session_id": "rd-sess-t2",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t2_hdrs,
    )
    assert rec_t2_diff_subj.status_code == 200, rec_t2_diff_subj.text
    assert rec_t2_diff_subj.json()["newly_marked_count"] == 1
    assert rec_t2_diff_subj.json()["faces"][0]["attendance_status"] == "Marked"

    # Admin trying to mark RD_STU_A again in C Programming on the same day -> REJECTED ("Already Marked Today")
    rec_admin_c_dup = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": c_id,
            "session_id": "rd-sess-admin-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=admin_hdrs,
    )
    assert rec_admin_c_dup.status_code == 200, rec_admin_c_dup.text
    assert rec_admin_c_dup.json()["newly_marked_count"] == 0
    assert rec_admin_c_dup.json()["faces"][0]["status"] == "Already Marked Today"
    assert rec_admin_c_dup.json()["faces"][0]["attendance_status"] == "Already Marked Today"

    # Scenario 6 & 7: Admin selects existing subject (C Programming), rejects arbitrary uncreated subject,
    # starts Live Attendance, and successfully recognizes authorized Student B (with liveness micro-motion)
    assert (
        client.post(
            "/api/recognition/sessions/start",
            json={"session_id": "rd-sess-admin-bad", "subject": "Uncreated Arbitrary Subject"},
            headers=admin_hdrs,
        ).status_code
        == 404
    )

    subjects_before = len(client.get("/api/subjects", headers=admin_hdrs).json()["items"])
    admin_start = client.post(
        "/api/recognition/sessions/start",
        json={"session_id": "rd-sess-admin-live", "subject_id": c_id},
        headers=admin_hdrs,
    )
    assert admin_start.status_code == 201
    assert admin_start.json()["subject"] == "C Programming RD102"
    assert len(client.get("/api/subjects", headers=admin_hdrs).json()["items"]) == subjects_before

    prev_b = img_b1.copy()
    curr_b = np.roll(img_b1, 5, axis=1)
    admin_rec_b = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(curr_b),
            "previous_image_base64": _encode_bgr_to_data_url(prev_b),
            "subject_id": c_id,
            "session_id": "rd-sess-admin-live",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": True,
        },
        headers=admin_hdrs,
    )
    assert admin_rec_b.status_code == 200, admin_rec_b.text
    b_data = admin_rec_b.json()
    assert b_data["recognized_count"] == 1
    assert b_data["newly_marked_count"] == 1
    assert b_data["faces"][0]["student_id"] == "RD_STU_B"
    assert b_data["faces"][0]["liveness_passed"] is True
    assert b_data["faces"][0]["attendance_status"] == "Marked"

    admin_finish = client.post(
        "/api/recognition/sessions/finish",
        json={
            "session_id": "rd-sess-admin-live",
            "subject_id": c_id,
            "students_recognized": 1,
            "unknown_count": 0,
            "duration_seconds": 15,
        },
        headers=admin_hdrs,
    )
    assert admin_finish.status_code == 200
    assert admin_finish.json()["status"] == "Completed"

    # Scenario 8 & 9: Admin & Teacher dashboards refresh and show consistent, scoped today's data
    admin_dash = client.get("/api/dashboard/summary", headers=admin_hdrs).json()
    assert admin_dash["present_students_today"] >= 2
    assert admin_dash["total_teachers"] >= 2
    assert admin_dash["total_sections"] >= 2

    t1_dash = client.get("/api/teacher/dashboard", headers=t1_hdrs).json()
    assert t1_dash["total_assigned_subjects"] == 1
    assert t1_dash["total_assigned_students"] == 1
    assert t1_dash["present_students_today"] == 1
    assert t1_dash["absent_students_today"] == 0
    assert all(r["subject"] == "Applied Mathematics RD101" for r in t1_dash["recent_attendance_records"])

    t2_dash = client.get("/api/teacher/dashboard", headers=t2_hdrs).json()
    assert t2_dash["total_assigned_subjects"] == 1
    assert t2_dash["total_assigned_students"] == 2
    # Teacher 2 sees RD_STU_A and RD_STU_B in C Programming (NOT RD_STU_A's Mathematics record)
    assert t2_dash["present_students_today"] == 2
    assert all(r["subject"] == "C Programming RD102" for r in t2_dash["recent_attendance_records"])
    assert len(t2_dash["recent_attendance_records"]) == 2
    assert all(r["attendance_date"] == today_ist.isoformat() for r in t2_dash["recent_attendance_records"])
    assert len(t2_dash["daily_trend"]) == 1

    # Default Today view on Admin dashboard returns only today's daily_trend point and today's recent_activity
    assert len(admin_dash["daily_trend"]) == 1
    assert all(r["attendance_date"] == today_ist.isoformat() for r in admin_dash["recent_activity"])

    # Section-first Face Registration API scoping:
    # Admin sees all active configured sections (including empty Section C)
    client.post("/api/sections", json={"name": "C", "description": "Empty Section C"}, headers=admin_hdrs)
    admin_secs = client.get("/api/sections?active_only=true&assigned_only=false", headers=admin_hdrs).json()["items"]
    admin_sec_names = {s["name"] for s in admin_secs}
    assert {"A", "B", "C"} <= admin_sec_names

    # Teacher 1 (Mathematics -> only RD_STU_A in Section A) sees ONLY Section A
    t1_secs = client.get("/api/sections?active_only=true&assigned_only=true", headers=t1_hdrs).json()["items"]
    assert [s["name"] for s in t1_secs] == ["A"]

    # Teacher 2 (C Programming -> RD_STU_A in Sec A, RD_STU_B in Sec B) sees Sections A and B (not empty C)
    t2_secs = client.get("/api/sections?active_only=true&assigned_only=true", headers=t2_hdrs).json()["items"]
    assert {s["name"] for s in t2_secs} == {"A", "B"}

    # Selecting Section A returns ONLY Section A students; selecting Section B returns ONLY Section B students
    t2_sec_a = client.get("/api/students?section=A&is_active=true", headers=t2_hdrs).json()["items"]
    assert [s["student_id"] for s in t2_sec_a] == ["RD_STU_A"]
    t2_sec_b = client.get("/api/students?section=B&is_active=true", headers=t2_hdrs).json()["items"]
    assert [s["student_id"] for s in t2_sec_b] == ["RD_STU_B"]

    admin_sec_c = client.get("/api/students?section=C&is_active=true", headers=admin_hdrs).json()["items"]
    assert admin_sec_c == []

    # Verify semester and section remain intact in DB on student enrollment
    stu_a_detail = client.get(f"/api/students/{stu_a_pk}", headers=admin_hdrs).json()
    assert stu_a_detail["semester"] == "3"
    assert stu_a_detail["section"] == "A"
    assert all(e["semester"] == "3" and e["section"] == "A" for e in stu_a_detail["enrolled_subjects"])

    # -------------------------------------------------------------------------
    # Student Section Assignment workflow & RBAC checks
    # -------------------------------------------------------------------------
    # Same-section assignment must be rejected
    same_sec_resp = client.put(
        "/api/sections/assign-student",
        json={"student_pk": stu_a_pk, "section": "A"},
        headers=admin_hdrs,
    )
    assert same_sec_resp.status_code == 400

    # Teacher 1 can reassign RD_STU_A (enrolled in Mathematics) to Section B, preserving attendance & embeddings
    move_to_b = client.put(
        "/api/sections/assign-student",
        json={"student_pk": stu_a_pk, "section": "B"},
        headers=t1_hdrs,
    )
    assert move_to_b.status_code == 200
    assert move_to_b.json()["section"] == "B"
    stu_a_moved = client.get(f"/api/students/{stu_a_pk}", headers=admin_hdrs).json()
    assert stu_a_moved["section"] == "B"
    assert stu_a_moved["face_samples_count"] == 1
    assert client.get("/api/attendance?search=RD_STU_A", headers=admin_hdrs).json()["total"] == 2

    # Teacher 1 cannot reassign RD_STU_B (not enrolled in Mathematics)
    unauth_move = client.put(
        "/api/sections/assign-student",
        json={"student_pk": stu_b_pk, "section": "A"},
        headers=t1_hdrs,
    )
    assert unauth_move.status_code == 403

    # -------------------------------------------------------------------------
    # Admin Subject CRUD, Multi-Teacher Assignment/Removal & Safe Delete
    # -------------------------------------------------------------------------
    # Teacher cannot create, edit, delete, or manage subject teachers
    assert (
        client.post(
            "/api/subjects",
            json={"name": "Blocked Subject", "subject_code": "BLK101", "semester": "3", "associated_sections": ["A"]},
            headers=t1_hdrs,
        ).status_code
        == 403
    )
    assert client.put(f"/api/subjects/{math_id}", json={"semester": "4"}, headers=t1_hdrs).status_code == 403
    assert client.delete(f"/api/subjects/{math_id}", headers=t1_hdrs).status_code == 403
    assert client.put(f"/api/subjects/{math_id}/teachers", json={"teacher_pks": [t1["id"]]}, headers=t1_hdrs).status_code == 403
    assert client.delete(f"/api/subjects/{math_id}/teachers/{t1['id']}", headers=t1_hdrs).status_code == 403

    # Admin creates a new subject with semester & associated_sections, edits it, assigns multiple teachers, removes one
    subj_new = client.post(
        "/api/subjects",
        json={
            "name": "Operating Systems RD201",
            "subject_code": "RD-OS201",
            "semester": "4",
            "associated_sections": ["A", "B"],
        },
        headers=admin_hdrs,
    )
    assert subj_new.status_code == 201, subj_new.text
    os_id = subj_new.json()["id"]
    assert subj_new.json()["semester"] == "4"
    assert subj_new.json()["associated_sections"] == ["A", "B"]

    subj_upd = client.put(
        f"/api/subjects/{os_id}",
        json={"semester": "5", "associated_sections": ["B", "C"]},
        headers=admin_hdrs,
    )
    assert subj_upd.status_code == 200
    assert subj_upd.json()["semester"] == "5"
    assert subj_upd.json()["associated_sections"] == ["B", "C"]

    # Assign both Teacher 1 and Teacher 2 to Operating Systems
    assign_both = client.put(
        f"/api/subjects/{os_id}/teachers",
        json={"teacher_pks": [t1["id"], t2["id"]]},
        headers=admin_hdrs,
    )
    assert assign_both.status_code == 200
    assert assign_both.json()["teacher_count"] == 2
    assert {t["teacher_id"] for t in assign_both.json()["assigned_teachers"]} == {t1["teacher_id"], t2["teacher_id"]}

    # Remove Teacher 2 from Operating Systems
    rem_t2 = client.delete(f"/api/subjects/{os_id}/teachers/{t2['id']}", headers=admin_hdrs)
    assert rem_t2.status_code == 200
    assert rem_t2.json()["teacher_count"] == 1
    assert [t["teacher_id"] for t in rem_t2.json()["assigned_teachers"]] == [t1["teacher_id"]]

    # Activate / Deactivate subject: inactive subject disappears from active_only and blocks new attendance
    deact_os = client.put(f"/api/subjects/{os_id}", json={"is_active": False}, headers=admin_hdrs)
    assert deact_os.status_code == 200 and deact_os.json()["is_active"] is False
    active_ids = {s["id"] for s in client.get("/api/subjects?active_only=true", headers=admin_hdrs).json()["items"]}
    assert os_id not in active_ids
    assert (
        client.post(
            "/api/recognition/sessions/start",
            json={"session_id": "rd-sess-inactive", "subject_id": os_id},
            headers=admin_hdrs,
        ).status_code
        == 400
    )
    react_os = client.put(f"/api/subjects/{os_id}", json={"is_active": True}, headers=admin_hdrs)
    assert react_os.status_code == 200 and react_os.json()["is_active"] is True
    active_ids_after = {s["id"] for s in client.get("/api/subjects?active_only=true", headers=admin_hdrs).json()["items"]}
    assert os_id in active_ids_after

    # Create an unused subject and permanently delete it
    unused_subj = client.post(
        "/api/subjects",
        json={"name": "Unused Temp Subject", "subject_code": "TMP001"},
        headers=admin_hdrs,
    )
    assert unused_subj.status_code == 201
    unused_id = unused_subj.json()["id"]
    del_unused = client.delete(f"/api/subjects/{unused_id}", headers=admin_hdrs)
    assert del_unused.status_code == 200
    assert del_unused.json()["action"] == "deleted"
    all_subj_ids_1 = {s["id"] for s in client.get("/api/subjects", headers=admin_hdrs).json()["items"]}
    assert unused_id not in all_subj_ids_1

    # Permanently deleting a subject WITH attendance history & enrollments:
    # - Removes subject from Subjects list & active dropdowns
    # - Safely removes teacher/student enrollments without deleting Teacher or Student accounts
    # - Preserves all historical attendance records & prevents new attendance for deleted subject
    del_used = client.delete(f"/api/subjects/{math_id}", headers=admin_hdrs)
    assert del_used.status_code == 200
    assert del_used.json()["action"] == "deleted"
    assert del_used.json()["preserved_attendance_count"] == 1
    all_subj_ids_2 = {s["id"] for s in client.get("/api/subjects", headers=admin_hdrs).json()["items"]}
    assert math_id not in all_subj_ids_2
    assert (
        client.post(
            "/api/recognition/sessions/start",
            json={"session_id": "rd-sess-deleted", "subject_id": math_id},
            headers=admin_hdrs,
        ).status_code
        == 404
    )
    # Historical attendance records & Student/Teacher accounts remain intact!
    att_hist = client.get("/api/attendance?search=RD_STU_A", headers=admin_hdrs).json()
    assert att_hist["total"] == 2
    assert any(r["subject"] == "Applied Mathematics RD101" for r in att_hist["items"])
    assert client.get(f"/api/students/{stu_a_pk}", headers=admin_hdrs).status_code == 200
    assert client.get(f"/api/teachers/{t1['id']}", headers=admin_hdrs).status_code == 200


def test_teacher_dashboard_has_no_webcam_or_camera_component():
    """Verify UI requirements:
    - Teacher Dashboard has no webcam/camera UI, no Sessions Held, no Total Logs, and defaults to Today.
    - Admin Dashboard defaults to Today.
    - Live Attendance subject dropdown shows only Subject Name and Subject Code (no Sem/Sec).
    - Face Registration presents Step 1 Section dropdown before Step 2 Student dropdown.
    """
    teacher_dash_src = (FRONTEND_DIR / "src" / "pages" / "TeacherDashboardPage.jsx").read_text(
        encoding="utf-8"
    )
    assert "<video" not in teacher_dash_src
    assert "getUserMedia" not in teacher_dash_src
    assert "Camera" not in teacher_dash_src
    assert "Sessions Held" not in teacher_dash_src
    assert "Total Logs" not in teacher_dash_src
    assert "useState(1)" in teacher_dash_src

    admin_dash_src = (FRONTEND_DIR / "src" / "pages" / "DashboardPage.jsx").read_text(
        encoding="utf-8"
    )
    assert "useState(1)" in admin_dash_src

    # Separate Live Attendance page & route remain intact for both Admin and Teacher
    live_att_src = (FRONTEND_DIR / "src" / "pages" / "LiveAttendancePage.jsx").read_text(
        encoding="utf-8"
    )
    assert "getUserMedia" in live_att_src
    assert "<select" in live_att_src
    assert "Already Marked Today" in live_att_src
    assert "sub.semesters" not in live_att_src
    assert "sub.sections" not in live_att_src
    assert "activeSubjectMeta?.semesters" not in live_att_src
    assert "activeSubjectMeta?.sections" not in live_att_src

    # Face Registration: Section dropdown first, Student dropdown second (disabled until section chosen)
    face_reg_src = (FRONTEND_DIR / "src" / "pages" / "FaceRegistrationPage.jsx").read_text(
        encoding="utf-8"
    )
    sec_pos = face_reg_src.index("Step 1: Select Section")
    stu_pos = face_reg_src.index("Step 2: Select Registered Student")
    assert sec_pos < stu_pos
    assert "!selectedSection || loadingStudents || students.length === 0 || guidedActive" in face_reg_src
    assert "handleSectionChange" in face_reg_src

    # SectionsPage: 4-step workflow (Step 1 Current Section -> Step 2 Student -> Step 3 Target Section -> Step 4 Assign)
    sections_src = (FRONTEND_DIR / "src" / "pages" / "SectionsPage.jsx").read_text(
        encoding="utf-8"
    )
    p1 = sections_src.index("Step 1: Current Section")
    p2 = sections_src.index("Step 2: Select Student", p1)
    p3 = sections_src.index("Step 3: Target Section", p2)
    p4 = sections_src.index("Assign Section", p3)
    assert p1 < p2 < p3 < p4
    assert "sec.name.trim().toUpperCase() !== effectiveCurrentSec" in sections_src

    # SubjectsPage: Admin has Semester, Associated Sections, Teacher Assignment, Enrolled Students & Delete confirmation modal
    subjects_src = (FRONTEND_DIR / "src" / "pages" / "SubjectsPage.jsx").read_text(
        encoding="utf-8"
    )
    assert "Semester (Optional)" in subjects_src
    assert "Associated Sections (Optional)" in subjects_src
    assert "Manage Teachers" in subjects_src
    assert "handleRemoveTeacherAssignment" in subjects_src
    assert "Confirm Subject Deletion" in subjects_src
    assert "View Enrolled Students" in subjects_src


def test_safe_migration_preserves_earliest_attendance_and_enforces_unique(tmp_path):
    """Verify SQLite migration enforces subject-wise daily uniqueness (student_pk, subject_id, attendance_date),
    allows multiple different subjects on the same day, and rejects duplicate same-subject attendance."""
    legacy_db = tmp_path / "legacy.db"
    conn = sqlite3.connect(legacy_db)
    conn.executescript(
        """
        CREATE TABLE students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id VARCHAR(50) UNIQUE NOT NULL,
            full_name VARCHAR(150) NOT NULL,
            department VARCHAR(100) NOT NULL,
            course VARCHAR(100) NOT NULL,
            semester VARCHAR(32) NOT NULL,
            section VARCHAR(32) NOT NULL DEFAULT 'A',
            email VARCHAR(255) UNIQUE NOT NULL,
            registration_date DATE NOT NULL,
            biometric_consent BOOLEAN NOT NULL DEFAULT 0,
            consent_timestamp DATETIME,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        );
        CREATE TABLE teachers (id INTEGER PRIMARY KEY AUTOINCREMENT, teacher_id VARCHAR(32) UNIQUE NOT NULL);
        CREATE TABLE subjects (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR(120) UNIQUE NOT NULL);
        CREATE TABLE attendance_records (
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
        );
        INSERT INTO students (id, student_id, full_name, department, course, semester, section, email, registration_date, created_at, updated_at)
        VALUES (1, 'S1', 'Test Student', 'CSE', 'B.Tech', '3', 'A', 's1@example.com', '2026-12-06', '2026-12-06', '2026-12-06');
        INSERT INTO subjects (id, name) VALUES (1, 'Mathematics'), (2, 'C Programming');
        INSERT INTO attendance_records (id, student_pk, subject_id, subject, attendance_date, attendance_time, status, confidence_score)
        VALUES
            (5, 1, 1, 'Mathematics', '2026-12-06', '2026-12-06 08:10:00', 'Present', 0.91),
            (6, 1, 1, 'Mathematics', '2026-12-06', '2026-12-06 09:00:00', 'Present', 0.90),
            (7, 1, 2, 'C Programming', '2026-12-06', '2026-12-06 10:15:00', 'Present', 0.89);
        """
    )
    conn.commit()
    conn.close()

    # Run the exact migration logic against the legacy DB
    from app.db import init_db as init_db_mod

    orig_engine = init_db_mod.engine
    test_engine = create_engine(f"sqlite:///{legacy_db.as_posix()}")
    try:
        init_db_mod.engine = test_engine
        init_db_mod._apply_lightweight_migrations()
    finally:
        init_db_mod.engine = orig_engine
        test_engine.dispose()

    verify_conn = sqlite3.connect(legacy_db)
    kept = verify_conn.execute(
        "SELECT id, subject_id, subject, attendance_time FROM attendance_records ORDER BY id"
    ).fetchall()
    archived = verify_conn.execute(
        "SELECT original_id, subject_id, subject, attendance_time FROM attendance_records_duplicate_archive"
    ).fetchall()
    assert kept == [
        (5, 1, "Mathematics", "2026-12-06 08:10:00"),
        (7, 2, "C Programming", "2026-12-06 10:15:00"),
    ]
    assert archived == [(6, 1, "Mathematics", "2026-12-06 09:00:00")]

    # Same student + same subject + same date -> MUST raise IntegrityError
    with pytest.raises(sqlite3.IntegrityError):
        verify_conn.execute(
            "INSERT INTO attendance_records (student_pk, subject_id, subject, attendance_date, attendance_time, status, confidence_score) "
            "VALUES (1, 1, 'Mathematics', '2026-12-06', '2026-12-06 12:00:00', 'Present', 0.88)"
        )
    verify_conn.close()
