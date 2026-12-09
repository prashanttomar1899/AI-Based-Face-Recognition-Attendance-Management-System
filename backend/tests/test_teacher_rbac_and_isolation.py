"""Security, isolation, and permission tests for Admin-controlled Teacher Management and RBAC."""

import base64
import io
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

BACKEND_DIR = Path(__file__).resolve().parents[1]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(BACKEND_DIR))


def _encode_bgr_to_data_url(img_bgr: np.ndarray) -> str:
    ok, buf = cv2.imencode(".jpg", img_bgr)
    assert ok
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp_dir = tmp_path_factory.mktemp("teacher_rbac_test")
    db_path = tmp_dir / "test_teacher_rbac.db"
    bio_dir = tmp_dir / "biometrics"
    export_dir = tmp_dir / "exports"

    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["BIOMETRIC_STORAGE_DIR"] = str(bio_dir)
    os.environ["EXPORT_STORAGE_DIR"] = str(export_dir)
    os.environ["SECRET_KEY"] = "test-secret-key-teacher-rbac-isolation-12345"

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
                    "full_name": "RBAC Administrator",
                    "email": "rbacadmin@example.com",
                    "username": "rbacadmin",
                    "password": "AdminPass123!",
                    "confirm_password": "AdminPass123!",
                },
            )
            assert setup_resp.status_code == 201, setup_resp.text
        yield test_client


def _admin_headers(client: TestClient) -> dict:
    for username, password in (
        ("rbacadmin", "AdminPass123!"),
        ("rulesadmin", "RulesPass123!"),
        ("testadmin", "NewStrongPass456!"),
        ("testadmin", "TestPass123!"),
    ):
        resp = client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        if resp.status_code == 200:
            return {"Authorization": f"Bearer {resp.json()['access_token']}"}
    raise AssertionError("Unable to log in as admin in test fixture.")


def _teacher_login(client: TestClient, identifier: str, password: str):
    return client.post(
        "/api/auth/teacher/login",
        json={"identifier": identifier, "password": password},
    )


def test_teacher_registration_subject_student_management_and_strict_isolation(client: TestClient):
    admin_hdrs = _admin_headers(client)

    person_a_1 = FIXTURES_DIR / "person_a_1.jpg"
    person_a_2 = FIXTURES_DIR / "person_a_2.jpg"
    person_b_1 = FIXTURES_DIR / "person_b_1.jpg"
    if not (person_a_1.exists() and person_a_2.exists() and person_b_1.exists()):
        pytest.skip("Face fixture images not present in backend/tests/fixtures/")

    img_a1 = cv2.imread(str(person_a_1))
    img_a2 = cv2.imread(str(person_a_2))
    img_b1 = cv2.imread(str(person_b_1))

    # -------------------------------------------------------------------------
    # 1. Verify no public teacher signup route exists; Admin-only registration
    # -------------------------------------------------------------------------
    client.cookies.clear()
    assert client.post("/api/auth/teacher/register", json={}).status_code in (404, 405)
    assert client.post("/api/teachers", json={"full_name": "Unauth User", "email": "unauth@example.com"}).status_code == 401

    next_id_preview = client.get("/api/teachers/next-id", headers=admin_hdrs)
    assert next_id_preview.status_code == 200, next_id_preview.text
    preview_json = next_id_preview.json()
    assert preview_json["next_teacher_id"] == "TCH-0001"
    assert len(preview_json["suggested_temporary_password"]) >= 8

    # Register Teacher 1 WITHOUT semester or section (Section A requirement)
    t1_create = client.post(
        "/api/teachers",
        json={
            "full_name": "Prof. C Teacher",
            "email": "teacher1@example.com",
            "subject_name": "C Programming",
            "subject_code": "CS101",
            "temporary_password": preview_json["suggested_temporary_password"],
        },
        headers=admin_hdrs,
    )
    assert t1_create.status_code == 201, t1_create.text
    t1_data = t1_create.json()
    t1 = t1_data["teacher"]
    t1_temp_pw = t1_data["temporary_password"]
    assert t1["teacher_id"] == "TCH-0001"
    assert t1["must_change_password"] is True
    assert t1["assignment"]["subject_name"] == "C Programming"
    assert "semester" not in t1["assignment"]
    assert "section" not in t1["assignment"]
    assert t1_temp_pw == preview_json["suggested_temporary_password"]

    # Duplicate email rejected
    dup_email = client.post(
        "/api/teachers",
        json={
            "full_name": "Duplicate Email",
            "email": "TEACHER1@example.com",
            "subject_name": "Physics",
        },
        headers=admin_hdrs,
    )
    assert dup_email.status_code == 409

    # Register Teacher 2 (Mathematics) without semester/section
    t2_create = client.post(
        "/api/teachers",
        json={
            "full_name": "Prof. Math Teacher",
            "email": "teacher2@example.com",
            "subject_name": "Mathematics",
            "subject_code": "MA201",
        },
        headers=admin_hdrs,
    )
    assert t2_create.status_code == 201, t2_create.text
    t2_data = t2_create.json()
    t2 = t2_data["teacher"]
    t2_temp_pw = t2_data["temporary_password"]
    assert t2["teacher_id"] == "TCH-0002"
    assert t2["assignment"]["subject_name"] == "Mathematics"

    # -------------------------------------------------------------------------
    # 2. First-login forced password change
    # -------------------------------------------------------------------------
    t1_login_resp = _teacher_login(client, t1["teacher_id"], t1_temp_pw)
    assert t1_login_resp.status_code == 200, t1_login_resp.text
    assert t1_login_resp.json()["must_change_password"] is True
    t1_hdrs = {"Authorization": f"Bearer {t1_login_resp.json()['access_token']}"}

    # Blocked before password change
    assert client.get("/api/teacher/dashboard", headers=t1_hdrs).status_code == 403
    assert client.get("/api/students", headers=t1_hdrs).status_code == 403
    assert client.get("/api/attendance", headers=t1_hdrs).status_code == 403

    t1_pw_chg = client.post(
        "/api/auth/teacher/change-password",
        json={"current_password": t1_temp_pw, "new_password": "Teacher1NewPass!"},
        headers=t1_hdrs,
    )
    assert t1_pw_chg.status_code == 200, t1_pw_chg.text
    assert t1_pw_chg.json()["teacher"]["must_change_password"] is False

    t2_login_resp = _teacher_login(client, "teacher2@example.com", t2_temp_pw)
    assert t2_login_resp.status_code == 200
    t2_hdrs = {"Authorization": f"Bearer {t2_login_resp.json()['access_token']}"}
    assert (
        client.post(
            "/api/auth/teacher/change-password",
            json={"current_password": t2_temp_pw, "new_password": "Teacher2NewPass!"},
            headers=t2_hdrs,
        ).status_code
        == 200
    )

    # -------------------------------------------------------------------------
    # 3. Teacher adds students to their own subject & registers faces
    # -------------------------------------------------------------------------
    # Teacher 1 creates Student A in Sem 6 Sec A (automatically enrolled in C Programming)
    s1_resp = client.post(
        "/api/students",
        json={
            "student_id": "STU_A1",
            "full_name": "Alice CSE",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "6",
            "section": "A",
            "email": "alice.cse@example.com",
            "biometric_consent": True,
        },
        headers=t1_hdrs,
    )
    assert s1_resp.status_code == 201, s1_resp.text
    stu_a = s1_resp.json()
    stu_a_pk = stu_a["id"]
    assert len(stu_a["enrolled_subjects"]) == 1
    assert stu_a["enrolled_subjects"][0]["subject_name"] == "C Programming"

    # Teacher 1 enrolls Student A's face and checks pose endpoint permission
    pose_chk = client.post(
        "/api/students/check-pose",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a1),
            "target_direction": "FRONT",
        },
        headers=t1_hdrs,
    )
    assert pose_chk.status_code == 200, pose_chk.text

    assert (
        client.post(
            f"/api/students/{stu_a_pk}/enroll-faces",
            json={
                "consent_confirmed": True,
                "images_base64": [_encode_bgr_to_data_url(img_a1)],
                "replace_existing": True,
            },
            headers=t1_hdrs,
        ).status_code
        == 200
    )

    # Teacher 1 edits Student A's details
    s1_edit = client.put(
        f"/api/students/{stu_a_pk}",
        json={"full_name": "Alice CSE Updated", "semester": "6", "section": "A"},
        headers=t1_hdrs,
    )
    assert s1_edit.status_code == 200, s1_edit.text
    assert s1_edit.json()["full_name"] == "Alice CSE Updated"

    # Teacher 1 cannot inject subject_ids or deactivate student globally via PUT
    assert (
        client.put(
            f"/api/students/{stu_a_pk}",
            json={"subject_ids": [t2["assignment"]["subject_id"]]},
            headers=t1_hdrs,
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/students/{stu_a_pk}",
            json={"is_active": False},
            headers=t1_hdrs,
        ).status_code
        == 403
    )

    # Teacher 1 can search and filter freely by semester & section
    assert client.get("/api/students?search=Alice&semester=6&section=A", headers=t1_hdrs).json()["total"] == 1
    assert client.get("/api/students?semester=4&section=B", headers=t1_hdrs).json()["total"] == 0

    # Teacher 2 creates Student B in Sem 4 Sec B (enrolled in Mathematics)
    s2_resp = client.post(
        "/api/students",
        json={
            "student_id": "STU_B1",
            "full_name": "Bob Math",
            "department": "Mathematics",
            "course": "B.Sc Math",
            "semester": "4",
            "section": "B",
            "email": "bob.math@example.com",
            "biometric_consent": True,
        },
        headers=t2_hdrs,
    )
    assert s2_resp.status_code == 201, s2_resp.text
    stu_b_pk = s2_resp.json()["id"]

    assert (
        client.post(
            f"/api/students/{stu_b_pk}/enroll-faces",
            json={
                "consent_confirmed": True,
                "images_base64": [_encode_bgr_to_data_url(img_b1)],
                "replace_existing": True,
            },
            headers=t2_hdrs,
        ).status_code
        == 200
    )

    # -------------------------------------------------------------------------
    # 4. Multi-subject enrollment WITHOUT duplicating student profile
    # -------------------------------------------------------------------------
    # Wrong email probe rejected cleanly (404) & mismatched subject_id rejected (403)
    assert (
        client.post(
            "/api/students/enroll-existing",
            json={"student_id": "STU_A1", "email": "wrong@example.com"},
            headers=t2_hdrs,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/students/enroll-existing",
            json={
                "student_id": "STU_A1",
                "email": "alice.cse@example.com",
                "subject_id": t1["assignment"]["subject_id"],
            },
            headers=t2_hdrs,
        ).status_code
        == 403
    )

    # Teacher 2 enrolls existing Student A (matching student_id + email) into Mathematics
    enroll_a_math = client.post(
        "/api/students/enroll-existing",
        json={"student_id": "STU_A1", "email": "alice.cse@example.com"},
        headers=t2_hdrs,
    )
    assert enroll_a_math.status_code == 200, enroll_a_math.text
    assert enroll_a_math.json()["id"] == stu_a_pk  # Exact same Student PK, no duplicate!

    # Admin confirms there are still ONLY 2 student profiles, and STU_A1 belongs to both subjects
    admin_students = client.get("/api/students", headers=admin_hdrs).json()
    assert admin_students["total"] == 2
    admin_stu_a = next(s for s in admin_students["items"] if s["student_id"] == "STU_A1")
    admin_sub_names = {s["subject_name"] for s in admin_stu_a["enrolled_subjects"]}
    assert admin_sub_names == {"C Programming", "Mathematics"}

    # -------------------------------------------------------------------------
    # 5. Strict cross-subject student isolation (Teacher 1 cannot manage STU_B1)
    # -------------------------------------------------------------------------
    t1_list = client.get("/api/students", headers=t1_hdrs).json()
    assert [s["student_id"] for s in t1_list["items"]] == ["STU_A1"]

    assert client.get(f"/api/students/{stu_b_pk}", headers=t1_hdrs).status_code == 403
    assert client.put(f"/api/students/{stu_b_pk}", json={"full_name": "Tamper"}, headers=t1_hdrs).status_code == 403
    assert client.delete(f"/api/students/{stu_b_pk}", headers=t1_hdrs).status_code == 403
    assert (
        client.post(
            f"/api/students/{stu_b_pk}/enroll-faces",
            json={"consent_confirmed": True, "images_base64": [_encode_bgr_to_data_url(img_b1)]},
            headers=t1_hdrs,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/students/{stu_b_pk}/biometrics", headers=t1_hdrs).status_code == 403

    # -------------------------------------------------------------------------
    # 6. Attendance marking & recognition isolation
    # -------------------------------------------------------------------------
    # Teacher 1 marks attendance for Student A in C Programming
    rec_t1 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject": "C Programming",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t1_hdrs,
    )
    assert rec_t1.status_code == 200, rec_t1.text
    assert rec_t1.json()["newly_marked_count"] == 1
    assert rec_t1.json()["faces"][0]["student_id"] == "STU_A1"

    # Teacher 1 scanning Student B (only in Mathematics) must NOT recognize Student B
    rec_t1_cross = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_b1),
            "subject": "C Programming",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t1_hdrs,
    )
    assert rec_t1_cross.status_code == 200
    assert rec_t1_cross.json()["recognized_count"] == 0
    assert rec_t1_cross.json()["unknown_count"] >= 1

    # Teacher 2 marks attendance for Student B in Mathematics
    rec_t2 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_b1),
            "subject": "Mathematics",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t2_hdrs,
    )
    assert rec_t2.status_code == 200, rec_t2.text
    assert rec_t2.json()["newly_marked_count"] == 1
    assert rec_t2.json()["faces"][0]["student_id"] == "STU_B1"

    all_att = client.get("/api/attendance", headers=admin_hdrs).json()["items"]
    t2_att_record = next(r for r in all_att if r["student_id"] == "STU_B1")
    t1_att_record = next(r for r in all_att if r["student_id"] == "STU_A1")
    assert t1_att_record["teacher_id"] == "TCH-0001"
    assert t2_att_record["teacher_id"] == "TCH-0002"

    # Attendance isolation + IDOR + exports
    t1_att_list = client.get("/api/attendance", headers=t1_hdrs).json()
    assert t1_att_list["total"] == 1
    assert t1_att_list["items"][0]["subject"] == "C Programming"
    assert client.get(f"/api/attendance/{t2_att_record['id']}", headers=t1_hdrs).status_code == 403
    assert client.get(f"/api/attendance/{t1_att_record['id']}", headers=t1_hdrs).status_code == 200

    t1_csv = client.get("/api/attendance/export/csv", headers=t1_hdrs)
    assert t1_csv.status_code == 200
    assert "STU_A1" in t1_csv.text
    assert "STU_B1" not in t1_csv.text

    t1_xlsx = client.get("/api/attendance/export/excel", headers=t1_hdrs)
    assert t1_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(t1_xlsx.content))
    ws_vals = list(wb.active.iter_rows(values_only=True))
    assert len(ws_vals) == 2
    assert ws_vals[1][1] == "STU_A1"

    # -------------------------------------------------------------------------
    # 7. Subject & Admin RBAC checks + teacher_id spoofing rejection
    # -------------------------------------------------------------------------
    assert client.put(f"/api/teachers/{t1['id']}", json={"subject_name": "Mathematics"}, headers=t1_hdrs).status_code == 403
    assert client.post("/api/recognition/sessions/start", json={"session_id": "tamper-1", "subject": "Mathematics"}, headers=t1_hdrs).status_code == 403
    assert (
        client.post(
            "/api/recognition/recognize",
            json={
                "image_base64": _encode_bgr_to_data_url(img_a2),
                "subject": "Mathematics",
                "subject_id": t2["assignment"]["subject_id"],
            },
            headers=t1_hdrs,
        ).status_code
        == 403
    )
    assert client.get("/api/attendance?subject=Mathematics", headers=t1_hdrs).status_code == 403
    assert client.get("/api/dashboard/summary", headers=t1_hdrs).status_code == 403
    assert client.get("/api/teachers", headers=t1_hdrs).status_code == 403
    assert client.get("/api/teachers/audit-logs", headers=t1_hdrs).status_code == 403
    assert client.post("/api/teachers", json={}, headers=t1_hdrs).status_code == 403
    assert client.get("/api/subjects", headers=t1_hdrs).status_code == 403
    assert client.delete(f"/api/attendance/{t1_att_record['id']}", headers=t1_hdrs).status_code == 403
    assert client.put(f"/api/attendance/{t1_att_record['id']}", json={"status": "Absent"}, headers=t1_hdrs).status_code == 403
    # Teacher can read ONLY their own scoped recognition logs, cannot delete or view another teacher/subject logs
    t1_logs = client.get("/api/recognition/logs", headers=t1_hdrs)
    assert t1_logs.status_code == 200
    assert all(item["subject"] == "C Programming" for item in t1_logs.json()["items"])
    assert client.get("/api/recognition/logs?subject=Mathematics", headers=t1_hdrs).status_code == 403
    assert client.get("/api/recognition/logs?teacher_id=TCH-0002", headers=t1_hdrs).status_code == 403
    assert client.delete("/api/recognition/logs", headers=t1_hdrs).status_code == 403
    assert client.put("/api/auth/profile", json={"full_name": "Nope", "email": "nope@example.com"}, headers=t1_hdrs).status_code == 403

    # Spoofed teacher_id rejected
    assert client.get("/api/teacher/dashboard?teacher_id=TCH-0002", headers=t1_hdrs).status_code == 403
    assert client.get("/api/attendance?teacher_id=TCH-0002", headers=t1_hdrs).status_code == 403
    assert client.get("/api/students?teacher_id=TCH-0002", headers=t1_hdrs).status_code == 403

    # -------------------------------------------------------------------------
    # 8. Teacher removes Student A from C Programming -> profile & attendance history preserved!
    # -------------------------------------------------------------------------
    remove_resp = client.delete(f"/api/students/{stu_a_pk}", headers=t1_hdrs)
    assert remove_resp.status_code == 204

    # Teacher 1 can no longer view/manage Student A
    assert client.get("/api/students", headers=t1_hdrs).json()["total"] == 0
    assert client.get(f"/api/students/{stu_a_pk}", headers=t1_hdrs).status_code == 403

    # Student A still exists and stays actively enrolled in Teacher 2's Mathematics!
    t2_stu_a = client.get(f"/api/students/{stu_a_pk}", headers=t2_hdrs)
    assert t2_stu_a.status_code == 200
    assert t2_stu_a.json()["enrolled_subjects"][0]["subject_name"] == "Mathematics"

    # Historical attendance record for Student A in C Programming is PRESERVED!
    t1_history_after = client.get("/api/attendance", headers=t1_hdrs).json()
    assert t1_history_after["total"] == 1
    assert t1_history_after["items"][0]["student_id"] == "STU_A1"

    # Admin dashboard, monitoring & audit logs
    admin_dash = client.get("/api/dashboard/summary", headers=admin_hdrs)
    assert admin_dash.status_code == 200
    dash_json = admin_dash.json()
    assert dash_json["total_teachers"] == 2
    assert dash_json["total_students"] == 2
    assert len(dash_json["teacher_wise_attendance"]) == 2
    assert len(dash_json["subject_wise_attendance"]) >= 2

    t1_dash = client.get("/api/teacher/dashboard", headers=t1_hdrs)
    assert t1_dash.status_code == 200
    d1 = t1_dash.json()
    assert d1["assigned_subject_name"] == "C Programming"
    assert d1["total_assigned_students"] == 0  # STU_A1 was removed from subject
    assert len(d1["recent_attendance_records"]) == 1  # History preserved!

    audit_resp = client.get("/api/teachers/audit-logs", headers=admin_hdrs)
    assert audit_resp.status_code == 200
    audit_actions = {item["action"] for item in audit_resp.json()["items"]}
    assert "CREATE_TEACHER" in audit_actions
    assert "ADD_STUDENT" in audit_actions
    assert "UPDATE_STUDENT" in audit_actions
    assert "ENROLL_STUDENT_FACES" in audit_actions
    assert "ENROLL_EXISTING_STUDENT" in audit_actions
    assert "REMOVE_STUDENT_FROM_SUBJECT" in audit_actions

    # -------------------------------------------------------------------------
    # 9. Admin lifecycle: Deactivate/Activate/Reset Password/Change Teacher Subject
    # -------------------------------------------------------------------------
    deact = client.post(f"/api/teachers/{t2['id']}/deactivate", headers=admin_hdrs)
    assert deact.status_code == 200 and deact.json()["is_active"] is False
    assert client.get("/api/teacher/dashboard", headers=t2_hdrs).status_code == 403
    assert _teacher_login(client, "TCH-0002", "Teacher2NewPass!").status_code == 403

    assert client.post(f"/api/teachers/{t2['id']}/activate", headers=admin_hdrs).status_code == 200
    reset = client.post(f"/api/teachers/{t2['id']}/reset-password", headers=admin_hdrs)
    assert reset.status_code == 200
    relogin = _teacher_login(client, "TCH-0002", reset.json()["temporary_password"])
    assert relogin.status_code == 200 and relogin.json()["must_change_password"] is True

    edit_t1 = client.put(
        f"/api/teachers/{t1['id']}",
        json={"subject_name": "Data Structures"},
        headers=admin_hdrs,
    )
    assert edit_t1.status_code == 200
    assert edit_t1.json()["assignment"]["subject_name"] == "Data Structures"


def test_multi_subject_sections_session_attendance_and_admin_crud(client: TestClient):
    admin_hdrs = _admin_headers(client)

    person_a_1 = FIXTURES_DIR / "person_a_1.jpg"
    person_a_2 = FIXTURES_DIR / "person_a_2.jpg"
    if not (person_a_1.exists() and person_a_2.exists()):
        pytest.skip("Face fixture images not present in backend/tests/fixtures/")
    img_a1 = cv2.imread(str(person_a_1))
    img_a2 = cv2.imread(str(person_a_2))

    # 1. Admin Subject CRUD + multi-subject Teacher creation (no semester/section)
    s_cpp = client.post(
        "/api/subjects",
        json={"name": "C++ Programming", "subject_code": "CS102"},
        headers=admin_hdrs,
    )
    assert s_cpp.status_code == 201, s_cpp.text
    s_algo = client.post(
        "/api/subjects",
        json={"name": "Algorithms", "subject_code": "CS301"},
        headers=admin_hdrs,
    )
    assert s_algo.status_code == 201, s_algo.text
    cpp_id = s_cpp.json()["id"]
    algo_id = s_algo.json()["id"]

    t_multi_create = client.post(
        "/api/teachers",
        json={
            "full_name": "Dr. Multi Subject",
            "email": "multisubj@example.com",
            "subject_ids": [cpp_id, algo_id],
        },
        headers=admin_hdrs,
    )
    assert t_multi_create.status_code == 201, t_multi_create.text
    t_multi = t_multi_create.json()["teacher"]
    assert len(t_multi["assigned_subjects"]) == 2
    t_multi_tid = t_multi["teacher_id"]
    t_multi_login = _teacher_login(
        client, t_multi_tid, t_multi_create.json()["temporary_password"]
    )
    assert t_multi_login.status_code == 200
    t_multi_tmp_hdrs = {"Authorization": f"Bearer {t_multi_login.json()['access_token']}"}
    assert (
        client.post(
            "/api/auth/teacher/change-password",
            json={
                "current_password": t_multi_create.json()["temporary_password"],
                "new_password": "MultiPassChange1!",
            },
            headers=t_multi_tmp_hdrs,
        ).status_code
        == 200
    )
    t_multi_relogin = _teacher_login(client, t_multi_tid, "MultiPassChange1!")
    t_multi_hdrs = {"Authorization": f"Bearer {t_multi_relogin.json()['access_token']}"}

    # Verify /api/teacher/subjects & /api/teacher/dashboard multi-subject response
    my_subjs = client.get("/api/teacher/subjects", headers=t_multi_hdrs)
    assert my_subjs.status_code == 200
    assert {s["subject_name"] for s in my_subjs.json()} == {"C++ Programming", "Algorithms"}

    # 2. Section CRUD: Create, Rename (cascade), Deactivate, Delete unused vs 409 in-use
    sec_create = client.post(
        "/api/sections",
        json={"name": "Honors", "description": "Honors Batch"},
        headers=admin_hdrs,
    )
    assert sec_create.status_code == 201, sec_create.text
    sec_honors_id = sec_create.json()["id"]

    sec_unused = client.post(
        "/api/sections",
        json={"name": "TempSec", "description": "Unused"},
        headers=admin_hdrs,
    )
    assert sec_unused.status_code == 201
    assert client.delete(f"/api/sections/{sec_unused.json()['id']}", headers=admin_hdrs).status_code == 200

    # Enroll new student into C++ and Algorithms in section Honors
    stu_create = client.post(
        "/api/students",
        json={
            "student_id": "STU_M1",
            "full_name": "Multi Subject Student",
            "department": "CSE",
            "course": "B.Tech",
            "semester": "4",
            "section": "Honors",
            "email": "stum1@example.com",
            "biometric_consent": True,
            "subject_ids": [cpp_id, algo_id],
        },
        headers=t_multi_hdrs,
    )
    assert stu_create.status_code == 201, stu_create.text
    stu_m1_pk = stu_create.json()["id"]
    assert len(stu_create.json()["enrolled_subjects"]) == 2

    # Deleting in-use section must fail with 409
    assert client.delete(f"/api/sections/{sec_honors_id}", headers=admin_hdrs).status_code == 409

    # Renaming section cascades to student & enrollments
    sec_rename = client.put(
        f"/api/sections/{sec_honors_id}",
        json={"name": "Honors-A"},
        headers=admin_hdrs,
    )
    assert sec_rename.status_code == 200
    assert sec_rename.json()["name"] == "Honors-A"
    stu_after_rename = client.get(f"/api/students/{stu_m1_pk}", headers=t_multi_hdrs).json()
    assert stu_after_rename["section"] == "Honors-A"

    # Teacher reassigns student section via /api/sections/assign-student
    assign_sec = client.put(
        "/api/sections/assign-student",
        json={"student_pk": stu_m1_pk, "section": "A"},
        headers=t_multi_hdrs,
    )
    assert assign_sec.status_code == 200
    assert assign_sec.json()["section"] == "A"

    # Enroll face sample (verify 512-D embedding dim & stored embeddings)
    enroll_res = client.post(
        f"/api/students/{stu_m1_pk}/enroll-faces",
        json={
            "consent_confirmed": True,
            "images_base64": [_encode_bgr_to_data_url(img_a1)],
            "replace_existing": False,
        },
        headers=t_multi_hdrs,
    )
    assert enroll_res.status_code == 200 and enroll_res.json()["accepted_samples"] == 1
    perf = client.get("/api/recognition/performance", headers=t_multi_hdrs).json()
    assert perf["embedding_dimension"] == 512
    assert perf["enrolled_embeddings_count"] >= 1

    # 3. Session-scoped duplicate attendance prevention + Already Marked log throttling
    # Session 1 on C++ Programming
    logs_before = client.get("/api/recognition/logs", headers=admin_hdrs).json()["total"]
    r_s1_a = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": cpp_id,
            "session_id": "sess-cpp-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t_multi_hdrs,
    )
    assert r_s1_a.status_code == 200, r_s1_a.text
    assert r_s1_a.json()["newly_marked_count"] == 1
    assert r_s1_a.json()["faces"][0]["attendance_status"] == "Marked"

    # Repeat frame in SAME session -> Already Marked Today, NO duplicate attendance row, NO repeated DB log
    r_s1_b = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": cpp_id,
            "session_id": "sess-cpp-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t_multi_hdrs,
    )
    assert r_s1_b.status_code == 200
    assert r_s1_b.json()["newly_marked_count"] == 0
    assert r_s1_b.json()["faces"][0]["status"] == "Already Marked Today"
    logs_after_repeat = client.get("/api/recognition/logs", headers=admin_hdrs).json()["total"]
    assert logs_after_repeat == logs_before + 1  # only 1 log inserted for the session mark, not 2!

    # Same student in DIFFERENT session of SAME subject on same day -> REJECTED (One Subject = One Attendance Per Day)
    r_s2 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": cpp_id,
            "session_id": "sess-cpp-2",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t_multi_hdrs,
    )
    assert r_s2.status_code == 200
    assert r_s2.json()["newly_marked_count"] == 0
    assert r_s2.json()["faces"][0]["status"] == "Already Marked Today"

    # Same student in DIFFERENT subject (Algorithms) on same day -> ALLOWED!
    r_algo = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": algo_id,
            "session_id": "sess-algo-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t_multi_hdrs,
    )
    assert r_algo.status_code == 200
    assert r_algo.json()["newly_marked_count"] == 1
    assert r_algo.json()["faces"][0]["attendance_status"] == "Marked"

    # Verify Admin can modify attendance record & delete recognition logs (2 rows: 1 C++, 1 Algorithms)
    att_rows = client.get(f"/api/attendance?search=STU_M1", headers=admin_hdrs).json()["items"]
    assert len(att_rows) == 2
    edit_att = client.put(
        f"/api/attendance/{att_rows[0]['id']}",
        json={"status": "Late", "section": "B"},
        headers=admin_hdrs,
    )
    assert edit_att.status_code == 200
    assert edit_att.json()["status"] == "Late"
    assert edit_att.json()["section"] == "B"

    # Teacher removes 1 enrollment (Algorithms) while keeping C++ Programming & attendance history
    rem_algo = client.delete(
        f"/api/students/{stu_m1_pk}/enrollments/{algo_id}", headers=t_multi_hdrs
    )
    assert rem_algo.status_code == 204
    stu_remaining = client.get(f"/api/students/{stu_m1_pk}", headers=t_multi_hdrs).json()
    assert [s["subject_id"] for s in stu_remaining["enrolled_subjects"]] == [cpp_id]

    # Admin deletes single recognition log & verifies Teacher cannot
    all_logs = client.get("/api/recognition/logs", headers=admin_hdrs).json()["items"]
    assert len(all_logs) >= 1
    assert client.delete(f"/api/recognition/logs/{all_logs[0]['id']}", headers=t_multi_hdrs).status_code == 403
    assert client.delete(f"/api/recognition/logs/{all_logs[0]['id']}", headers=admin_hdrs).status_code == 200

    # Admin deletes multi-subject teacher -> past attendance records preserved!
    del_teacher = client.delete(f"/api/teachers/{t_multi['id']}", headers=admin_hdrs)
    assert del_teacher.status_code == 200
    att_after_teacher_del = client.get("/api/attendance?search=STU_M1", headers=admin_hdrs).json()
    assert att_after_teacher_del["total"] == 2


def test_admin_enroll_teacher_live_verify_with_liveness_and_isolation(client: TestClient):
    """End-to-end verification: Admin enrolls student -> Teacher logs in -> selects assigned subject
    -> verifies student with real FaceNet 512-D + MediaPipe liveness -> marks attendance & blocks unauthorized."""
    admin_hdrs = _admin_headers(client)

    person_a_1 = FIXTURES_DIR / "person_a_1.jpg"
    person_a_2 = FIXTURES_DIR / "person_a_2.jpg"
    person_b_1 = FIXTURES_DIR / "person_b_1.jpg"
    if not (person_a_1.exists() and person_a_2.exists() and person_b_1.exists()):
        pytest.skip("Face fixture images not present in backend/tests/fixtures/")

    img_a1 = cv2.imread(str(person_a_1))
    img_a2 = cv2.imread(str(person_a_2))
    img_b1 = cv2.imread(str(person_b_1))

    # Create two subjects and a teacher assigned to Subject A only, plus another unassigned student
    subj_a = client.post(
        "/api/subjects",
        json={"name": "Microprocessors", "subject_code": "MP301"},
        headers=admin_hdrs,
    ).json()
    subj_b = client.post(
        "/api/subjects",
        json={"name": "Discrete Math", "subject_code": "DM302"},
        headers=admin_hdrs,
    ).json()

    t_res = client.post(
        "/api/teachers",
        json={
            "full_name": "Prof. Verify",
            "email": "verifyteacher@example.com",
            "subject_ids": [subj_a["id"]],
        },
        headers=admin_hdrs,
    )
    assert t_res.status_code == 201
    t_id = t_res.json()["teacher"]["teacher_id"]
    tmp_pw = t_res.json()["temporary_password"]

    # Teacher changes temporary password & logs in
    t_init = _teacher_login(client, t_id, tmp_pw)
    assert t_init.status_code == 200
    assert (
        client.post(
            "/api/auth/teacher/change-password",
            json={"current_password": tmp_pw, "new_password": "VerifyPass123!"},
            headers={"Authorization": f"Bearer {t_init.json()['access_token']}"},
        ).status_code
        == 200
    )
    t_login = _teacher_login(client, t_id, "VerifyPass123!")
    assert t_login.status_code == 200
    t_hdrs = {"Authorization": f"Bearer {t_login.json()['access_token']}"}

    # 1. Admin creates Student A (enrolled in Microprocessors) and registers face
    stu_a = client.post(
        "/api/students",
        json={
            "student_id": "VER_A1",
            "full_name": "Verified Student",
            "department": "CSE",
            "course": "B.Tech",
            "semester": "5",
            "section": "A",
            "email": "vera1@example.com",
            "biometric_consent": True,
            "subject_ids": [subj_a["id"]],
        },
        headers=admin_hdrs,
    )
    assert stu_a.status_code == 201, stu_a.text
    stu_a_pk = stu_a.json()["id"]

    enroll_a = client.post(
        f"/api/students/{stu_a_pk}/enroll-faces",
        json={
            "consent_confirmed": True,
            "images_base64": [_encode_bgr_to_data_url(img_a1)],
            "replace_existing": False,
        },
        headers=admin_hdrs,
    )
    assert enroll_a.status_code == 200
    assert enroll_a.json()["accepted_samples"] == 1
    assert enroll_a.json()["total_stored_embeddings"] == 1

    # Admin also creates Student B enrolled ONLY in Discrete Math (unauthorized for this teacher)
    stu_b = client.post(
        "/api/students",
        json={
            "student_id": "VER_B1",
            "full_name": "Unauthorized Student",
            "department": "CSE",
            "course": "B.Tech",
            "semester": "5",
            "section": "B",
            "email": "verb1@example.com",
            "biometric_consent": True,
            "subject_ids": [subj_b["id"]],
        },
        headers=admin_hdrs,
    )
    assert stu_b.status_code == 201
    stu_b_pk = stu_b.json()["id"]
    assert (
        client.post(
            f"/api/students/{stu_b_pk}/enroll-faces",
            json={
                "consent_confirmed": True,
                "images_base64": [_encode_bgr_to_data_url(img_b1)],
                "replace_existing": False,
            },
            headers=admin_hdrs,
        ).status_code
        == 200
    )

    # 2. Simulate natural webcam micro-motion frames for liveness verification
    prev_frame = img_a2.copy()
    curr_frame = np.roll(img_a2, 4, axis=1)  # slight natural head movement

    # Static identical frame must fail liveness with explicit details (not auto-approved)
    static_fail = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(prev_frame),
            "previous_image_base64": _encode_bgr_to_data_url(prev_frame),
            "subject_id": subj_a["id"],
            "session_id": "sess-live-ver-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": True,
        },
        headers=t_hdrs,
    )
    assert static_fail.status_code == 200
    assert static_fail.json()["recognized_count"] == 0
    assert static_fail.json()["faces"][0]["status"] == "Liveness Failed"
    assert "Static frame" in (static_fail.json()["faces"][0]["liveness_details"] or "")

    # Valid live frame with micro-motion passes liveness, recognizes student, and marks attendance
    live_ok = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(curr_frame),
            "previous_image_base64": _encode_bgr_to_data_url(prev_frame),
            "subject_id": subj_a["id"],
            "session_id": "sess-live-ver-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": True,
        },
        headers=t_hdrs,
    )
    assert live_ok.status_code == 200, live_ok.text
    live_json = live_ok.json()
    assert live_json["recognized_count"] == 1
    assert live_json["newly_marked_count"] == 1
    f_ok = live_json["faces"][0]
    assert f_ok["student_id"] == "VER_A1"
    assert f_ok["full_name"] == "Verified Student"
    assert f_ok["liveness_passed"] is True
    assert f_ok["attendance_status"] == "Marked"

    # Re-scanning same student in same session returns Already Marked Today without duplicate attendance
    live_dup = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(curr_frame),
            "previous_image_base64": _encode_bgr_to_data_url(prev_frame),
            "subject_id": subj_a["id"],
            "session_id": "sess-live-ver-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": True,
        },
        headers=t_hdrs,
    )
    assert live_dup.status_code == 200
    assert live_dup.json()["newly_marked_count"] == 0
    assert live_dup.json()["faces"][0]["status"] == "Already Marked Today"

    # Unauthorized subject recognition -> 403 Forbidden
    assert (
        client.post(
            "/api/recognition/recognize",
            json={
                "image_base64": _encode_bgr_to_data_url(img_b1),
                "subject_id": subj_b["id"],
                "session_id": "sess-unauth-1",
                "confirm_frames": 1,
                "auto_mark": True,
                "require_liveness": False,
            },
            headers=t_hdrs,
        ).status_code
        == 403
    )

    # Unauthorized student (enrolled only in Discrete Math) is NOT matched under Microprocessors
    unauth_stu = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_b1),
            "subject_id": subj_a["id"],
            "session_id": "sess-live-ver-1",
            "confirm_frames": 1,
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=t_hdrs,
    )
    assert unauth_stu.status_code == 200
    assert unauth_stu.json()["recognized_count"] == 0
    assert unauth_stu.json()["faces"][0]["status"] == "Unknown"


def test_teacher_section_scoped_student_workflow_and_permissions(client: TestClient):
    """Verify Teacher section-first student workflow, authorized section scoping,
    duplicate Student ID prevention, and Admin full control."""
    admin_hdrs = _admin_headers(client)

    # Admin creates a subject restricted to Section A only
    subj_resp = client.post(
        "/api/subjects",
        json={
            "name": "Operating Systems SecTest",
            "subject_code": "OS-SEC1",
            "associated_sections": ["A"],
        },
        headers=admin_hdrs,
    )
    assert subj_resp.status_code == 201, subj_resp.text
    subj_id = subj_resp.json()["id"]

    # Admin creates and activates a teacher for that subject
    t_create = client.post(
        "/api/teachers",
        json={
            "full_name": "Prof. Section Scope",
            "email": "sec.scope@example.com",
            "subject_id": subj_id,
        },
        headers=admin_hdrs,
    )
    assert t_create.status_code == 201, t_create.text
    t_data = t_create.json()
    t_login = _teacher_login(client, t_data["teacher"]["teacher_id"], t_data["temporary_password"])
    assert t_login.status_code == 200
    t_temp_hdrs = {"Authorization": f"Bearer {t_login.json()['access_token']}"}
    assert (
        client.post(
            "/api/auth/teacher/change-password",
            json={
                "current_password": t_data["temporary_password"],
                "new_password": "SecScopePass1!",
            },
            headers=t_temp_hdrs,
        ).status_code
        == 200
    )
    t_login2 = _teacher_login(client, t_data["teacher"]["teacher_id"], "SecScopePass1!")
    t_hdrs = {"Authorization": f"Bearer {t_login2.json()['access_token']}"}

    # Step 1: Teacher fetches authorized sections -> only Section A
    t_sections = client.get("/api/sections?active_only=true&assigned_only=false", headers=t_hdrs)
    assert t_sections.status_code == 200
    sec_names = [s["name"] for s in t_sections.json()["items"]]
    assert sec_names == ["A"]

    # Teacher cannot view students in unauthorized Section B
    assert client.get("/api/students?section=B", headers=t_hdrs).status_code == 403

    # Teacher cannot add student to unauthorized Section B or non-existent Section Z
    for bad_sec in ("B", "Z_NONEXISTENT"):
        bad_add = client.post(
            "/api/students",
            json={
                "student_id": f"UNAUTH_{bad_sec}",
                "full_name": "Unauthorized Student",
                "department": "Computer Science",
                "semester": "5",
                "section": bad_sec,
                "email": f"unauth_{bad_sec.lower()}@example.com",
            },
            headers=t_hdrs,
        )
        assert bad_add.status_code == 403, bad_add.text

    # Teacher cannot create a new section
    assert (
        client.post(
            "/api/sections",
            json={"name": "RogueSec"},
            headers=t_hdrs,
        ).status_code
        == 403
    )

    # Step 3: Teacher creates new student in authorized Section A (without course field)
    ok_add = client.post(
        "/api/students",
        json={
            "student_id": "SEC_A_001",
            "full_name": "Kavya Nair",
            "department": "Computer Science",
            "semester": "5",
            "section": "A",
            "email": "kavya.nair@example.com",
        },
        headers=t_hdrs,
    )
    assert ok_add.status_code == 201, ok_add.text
    created = ok_add.json()
    assert created["section"] == "A"
    assert created["course"] == "Computer Science"

    # Duplicate Student ID is rejected with 409 Conflict
    dup_add = client.post(
        "/api/students",
        json={
            "student_id": "sec_a_001",
            "full_name": "Duplicate Kavya",
            "department": "Computer Science",
            "semester": "5",
            "section": "A",
            "email": "kavya.dup@example.com",
        },
        headers=t_hdrs,
    )
    assert dup_add.status_code == 409, dup_add.text

    # Admin retains full control and can add a student to Section B in the same subject
    admin_add = client.post(
        "/api/students",
        json={
            "student_id": "ADMIN_B_001",
            "full_name": "Admin Section B Student",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "5",
            "section": "B",
            "email": "admin.b001@example.com",
            "subject_ids": [subj_id],
        },
        headers=admin_hdrs,
    )
    assert admin_add.status_code == 201, admin_add.text

    # Teacher listing students sees only Section A student, never Section B student
    t_list = client.get("/api/students", headers=t_hdrs).json()
    assert [s["student_id"] for s in t_list["items"]] == ["SEC_A_001"]


def test_teacher_central_database_student_workflow(client: TestClient):
    """Verify all 9 Teacher-Central DB integration requirements:
    1. Admin-created students appear in Teacher's central selection list.
    2. Semester selection filters sections correctly.
    3. Section selection fetches the correct students.
    4. Teacher can add existing students to their own records without duplication.
    5. Teacher can remove students from their own records without deleting central records.
    6. Teacher can create a new student in the central database.
    7. Newly created students appear in Admin Student Management.
    8. Duplicate student IDs are rejected.
    9. Teacher permissions remain restricted.
    """
    admin_hdrs = _admin_headers(client)

    # Admin creates a subject authorized for Sections A and B
    subj_resp = client.post(
        "/api/subjects",
        json={
            "name": "Database Systems CentralTest",
            "subject_code": "DBMS-CT1",
            "associated_sections": ["A", "B"],
        },
        headers=admin_hdrs,
    )
    assert subj_resp.status_code == 201, subj_resp.text
    subj_id = subj_resp.json()["id"]

    # Admin creates and activates a teacher for that subject
    t_create = client.post(
        "/api/teachers",
        json={
            "full_name": "Prof. Central DB",
            "email": "central.db.teacher@example.com",
            "subject_id": subj_id,
        },
        headers=admin_hdrs,
    )
    assert t_create.status_code == 201, t_create.text
    t_data = t_create.json()
    t_login = _teacher_login(client, t_data["teacher"]["teacher_id"], t_data["temporary_password"])
    assert t_login.status_code == 200
    t_temp_hdrs = {"Authorization": f"Bearer {t_login.json()['access_token']}"}
    assert (
        client.post(
            "/api/auth/teacher/change-password",
            json={
                "current_password": t_data["temporary_password"],
                "new_password": "CentralDbPass1!",
            },
            headers=t_temp_hdrs,
        ).status_code
        == 200
    )
    t_login2 = _teacher_login(client, t_data["teacher"]["teacher_id"], "CentralDbPass1!")
    t_hdrs = {"Authorization": f"Bearer {t_login2.json()['access_token']}"}

    # Admin registers students in the central database WITHOUT enrolling them in the teacher's subject
    s1 = client.post(
        "/api/students",
        json={
            "student_id": "CENTRAL_S8_A1",
            "full_name": "Riya Verma",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "8",
            "section": "A",
            "email": "riya.verma@example.com",
        },
        headers=admin_hdrs,
    )
    assert s1.status_code == 201, s1.text
    s1_pk = s1.json()["id"]

    s2 = client.post(
        "/api/students",
        json={
            "student_id": "CENTRAL_S8_B1",
            "full_name": "Kabir Mehta",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "8",
            "section": "B",
            "email": "kabir.mehta@example.com",
        },
        headers=admin_hdrs,
    )
    assert s2.status_code == 201, s2.text

    # Admin also registers a student in unauthorized Section C for Semester 7
    s3 = client.post(
        "/api/students",
        json={
            "student_id": "CENTRAL_S7_C1",
            "full_name": "Unauthorized SecC",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "7",
            "section": "C",
            "email": "secc.unauth@example.com",
        },
        headers=admin_hdrs,
    )
    assert s3.status_code == 201, s3.text

    # 1 & 2. Teacher fetches available semesters -> includes "8", does NOT include "7" (only in unauthorized Section C)
    sem_resp = client.get("/api/students/semesters", headers=t_hdrs)
    assert sem_resp.status_code == 200, sem_resp.text
    semesters = sem_resp.json()["semesters"]
    assert "8" in semesters
    assert "7" not in semesters

    # 2. Choosing Semester 8 returns Sections A and B
    sec_resp = client.get("/api/students/sections-by-semester?semester=8", headers=t_hdrs)
    assert sec_resp.status_code == 200, sec_resp.text
    assert sec_resp.json()["sections"] == ["A", "B"]

    # 3. Selecting Semester 8 & Section A fetches Riya Verma (not yet in teacher's records)
    central_a = client.get("/api/students/central?semester=8&section=A", headers=t_hdrs)
    assert central_a.status_code == 200, central_a.text
    items_a = central_a.json()["items"]
    assert [s["student_id"] for s in items_a] == ["CENTRAL_S8_A1"]
    assert items_a[0]["enrolled_subjects"] == []

    # 9. Unauthorized section C in central endpoint is forbidden
    assert (
        client.get("/api/students/central?semester=7&section=C", headers=t_hdrs).status_code == 403
    )

    # 4. Teacher clicks "Add to My Students" for Riya Verma
    add_res = client.post(f"/api/students/{s1_pk}/add-to-my-students", headers=t_hdrs)
    assert add_res.status_code == 200, add_res.text
    assert len(add_res.json()["enrolled_subjects"]) == 1
    assert add_res.json()["enrolled_subjects"][0]["subject_id"] == subj_id

    # Duplicate add to teacher records is rejected with 409 Conflict
    dup_add_res = client.post(f"/api/students/{s1_pk}/add-to-my-students", headers=t_hdrs)
    assert dup_add_res.status_code == 409

    # Central list now shows Riya as already added to teacher's records, and no duplicate student row was created
    central_a2 = client.get("/api/students/central?semester=8&section=A", headers=t_hdrs).json()
    assert len(central_a2["items"]) == 1
    assert len(central_a2["items"][0]["enrolled_subjects"]) == 1

    # 5. Teacher removes Riya from their records without deleting central student record
    rem_res = client.delete(f"/api/students/{s1_pk}/enrollments/{subj_id}", headers=t_hdrs)
    assert rem_res.status_code == 204
    admin_check = client.get(f"/api/students/{s1_pk}", headers=admin_hdrs)
    assert admin_check.status_code == 200
    assert admin_check.json()["student_id"] == "CENTRAL_S8_A1"

    # 6 & 7. Teacher creates a new student -> saved in central DB, auto-assigned to teacher, visible in Admin
    create_res = client.post(
        "/api/students",
        json={
            "student_id": "TCH_NEW_S8_A2",
            "full_name": "Neha Kulkarni",
            "department": "Computer Science",
            "semester": "8",
            "section": "A",
            "email": "neha.kulkarni@example.com",
        },
        headers=t_hdrs,
    )
    assert create_res.status_code == 201, create_res.text
    new_pk = create_res.json()["id"]
    assert len(create_res.json()["enrolled_subjects"]) == 1

    admin_list = client.get("/api/students?search=TCH_NEW_S8_A2", headers=admin_hdrs)
    assert admin_list.status_code == 200
    assert [s["student_id"] for s in admin_list.json()["items"]] == ["TCH_NEW_S8_A2"]

    # 8. Duplicate Student ID is rejected
    dup_create = client.post(
        "/api/students",
        json={
            "student_id": "tch_new_s8_a2",
            "full_name": "Duplicate Neha",
            "department": "Computer Science",
            "semester": "8",
            "section": "A",
            "email": "neha.dup@example.com",
        },
        headers=t_hdrs,
    )
    assert dup_create.status_code == 409

    # 9. Teacher DELETE on student_pk only removes enrollment, never deletes central record
    t_del = client.delete(f"/api/students/{new_pk}", headers=t_hdrs)
    assert t_del.status_code == 204
    assert client.get(f"/api/students/{new_pk}", headers=admin_hdrs).status_code == 200


