"""Comprehensive integration tests for Auth, Students, AI Face Recognition, Attendance, and Exports."""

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
    tmp_dir = tmp_path_factory.mktemp("attendance_test")
    db_path = tmp_dir / "test_attendance.db"
    bio_dir = tmp_dir / "biometrics"
    export_dir = tmp_dir / "exports"

    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["BIOMETRIC_STORAGE_DIR"] = str(bio_dir)
    os.environ["EXPORT_STORAGE_DIR"] = str(export_dir)
    os.environ["SECRET_KEY"] = "test-secret-key-for-automated-pytest-suite-12345"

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
                    "full_name": "System Administrator",
                    "email": "testadmin@example.com",
                    "username": "testadmin",
                    "password": "TestPass123!",
                    "confirm_password": "TestPass123!",
                },
            )
            assert setup_resp.status_code == 201, setup_resp.text
        yield test_client


def _login_headers(client: TestClient, username: str = "testadmin", password: str = "TestPass123!") -> dict:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_protected_routes(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Protected routes must reject unauthenticated requests
    assert client.get("/api/students").status_code == 401
    assert client.get("/api/attendance").status_code == 401
    assert client.get("/api/dashboard/summary").status_code == 401
    assert client.get("/api/recognition/logs").status_code == 401


def test_admin_auth_profile_and_password(client: TestClient):
    bad = client.post("/api/auth/login", json={"username": "testadmin", "password": "wrong"})
    assert bad.status_code == 401

    headers = _login_headers(client)

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "testadmin"

    upd = client.put(
        "/api/auth/profile",
        json={"full_name": "Lead Test Admin", "email": "lead@example.com"},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Lead Test Admin"

    chg = client.post(
        "/api/auth/change-password",
        json={"current_password": "TestPass123!", "new_password": "NewStrongPass456!"},
        headers=headers,
    )
    assert chg.status_code == 200

    # Verify new password works and revert back for subsequent tests
    new_headers = _login_headers(client, "testadmin", "NewStrongPass456!")
    revert = client.post(
        "/api/auth/change-password",
        json={"current_password": "NewStrongPass456!", "new_password": "TestPass123!"},
        headers=new_headers,
    )
    assert revert.status_code == 200


def test_student_crud_and_validation(client: TestClient):
    headers = _login_headers(client)

    # Configurable section options default list
    sec_resp = client.get("/api/students/sections", headers=headers)
    assert sec_resp.status_code == 200
    assert sec_resp.json()["options"] == ["A", "B", "C", "D", "E", "F", "Other"]

    # Section is required on registration
    missing_sec = client.post(
        "/api/students",
        json={
            "student_id": "STU_NO_SEC",
            "full_name": "Missing Section",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "6",
            "email": "missingsec@example.com",
        },
        headers=headers,
    )
    assert missing_sec.status_code == 422

    blank_sec = client.post(
        "/api/students",
        json={
            "student_id": "STU_BLANK_SEC",
            "full_name": "Blank Section",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "6",
            "section": "   ",
            "email": "blanksec@example.com",
        },
        headers=headers,
    )
    assert blank_sec.status_code == 422

    create_resp = client.post(
        "/api/students",
        json={
            "student_id": "STU001",
            "full_name": "Alice Tester",
            "department": "Computer Science",
            "course": "B.Tech CSE",
            "semester": "6",
            "section": "B",
            "email": "alice@example.com",
            "biometric_consent": True,
        },
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    student = create_resp.json()
    assert student["student_id"] == "STU001"
    assert student["section"] == "B"
    assert student["face_samples_count"] == 0

    # Duplicate ID rejected
    dup = client.post(
        "/api/students",
        json={
            "student_id": "STU001",
            "full_name": "Another Alice",
            "department": "IT",
            "course": "B.Tech IT",
            "semester": "4",
            "section": "A",
            "email": "alice2@example.com",
            "biometric_consent": True,
        },
        headers=headers,
    )
    assert dup.status_code == 409

    # Search, section filter, and update (including 'Other' option)
    listing = client.get("/api/students?search=STU001&section=B", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    listing_miss = client.get("/api/students?search=STU001&section=C", headers=headers)
    assert listing_miss.status_code == 200
    assert listing_miss.json()["total"] == 0

    upd = client.put(
        f"/api/students/{student['id']}",
        json={"semester": "7", "section": "Other"},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["semester"] == "7"
    assert upd.json()["section"] == "Other"

    # Admin can configure section options (add/modify) and restore defaults
    upd_secs = client.put(
        "/api/students/sections",
        json={"options": ["A", "B", "C", "D", "E", "F", "G", "Other"]},
        headers=headers,
    )
    assert upd_secs.status_code == 200
    assert "G" in upd_secs.json()["options"]
    assert client.get("/api/students/sections", headers=headers).json()["options"] == [
        "A",
        "B",
        "C",
        "D",
        "E",
        "F",
        "G",
        "Other",
    ]
    # Restore default section list
    client.put(
        "/api/students/sections",
        json={"options": ["A", "B", "C", "D", "E", "F", "Other"]},
        headers=headers,
    )


def test_real_face_enrollment_recognition_attendance_and_exports(client: TestClient):
    headers = _login_headers(client)

    person_a_1 = FIXTURES_DIR / "person_a_1.jpg"
    person_a_2 = FIXTURES_DIR / "person_a_2.jpg"
    person_b_1 = FIXTURES_DIR / "person_b_1.jpg"
    if not (person_a_1.exists() and person_a_2.exists() and person_b_1.exists()):
        pytest.skip("Face fixture images not present in backend/tests/fixtures/")

    img_a1 = cv2.imread(str(person_a_1))
    img_a2 = cv2.imread(str(person_a_2))
    img_b1 = cv2.imread(str(person_b_1))
    assert img_a1 is not None and img_a2 is not None and img_b1 is not None

    # Create a second student without face enrollment to test absent count
    stu2_resp = client.post(
        "/api/students",
        json={
            "student_id": "STU002",
            "full_name": "Bob Absent",
            "department": "Electronics",
            "course": "B.Tech ECE",
            "semester": "4",
            "section": "C",
            "email": "bob@example.com",
            "biometric_consent": False,
        },
        headers=headers,
    )
    assert stu2_resp.status_code == 201

    students = client.get("/api/students?search=STU001", headers=headers).json()["items"]
    stu1_pk = students[0]["id"]

    # Consent enforcement: reject enrollment when consent_confirmed is False
    no_consent = client.post(
        f"/api/students/{stu1_pk}/enroll-faces",
        json={"consent_confirmed": False, "images_base64": [_encode_bgr_to_data_url(img_a1)]},
        headers=headers,
    )
    assert no_consent.status_code == 400

    # Enroll Alice with Person A sample 1
    enroll_resp = client.post(
        f"/api/students/{stu1_pk}/enroll-faces",
        json={
            "consent_confirmed": True,
            "images_base64": [_encode_bgr_to_data_url(img_a1)],
            "replace_existing": True,
        },
        headers=headers,
    )
    assert enroll_resp.status_code == 200, enroll_resp.text
    enroll_data = enroll_resp.json()
    assert enroll_data["accepted_samples"] == 1
    assert enroll_data["total_stored_embeddings"] == 1

    # Create existing subject first (Admin selects from existing Subjects DB)
    ml_subj_resp = client.post(
        "/api/subjects",
        json={"name": "Machine Learning CS401", "subject_code": "CS401"},
        headers=headers,
    )
    assert ml_subj_resp.status_code == 201, ml_subj_resp.text
    ml_subj_id = ml_subj_resp.json()["id"]

    # Arbitrary non-existent subject must NOT be auto-created during attendance
    bad_subj = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject": "Arbitrary Uncreated Subject",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=headers,
    )
    assert bad_subj.status_code == 404

    # Recognize Person A using a DIFFERENT photo (person_a_2.jpg) -> must match STU001 & mark attendance
    rec_a = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject_id": ml_subj_id,
            "subject": "Machine Learning CS401",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=headers,
    )
    assert rec_a.status_code == 200, rec_a.text
    rec_a_data = rec_a.json()
    assert rec_a_data["faces_detected"] >= 1
    assert rec_a_data["recognized_count"] == 1
    assert rec_a_data["newly_marked_count"] == 1
    matched_face = next(f for f in rec_a_data["faces"] if f["matched"])
    assert matched_face["student_id"] == "STU001"
    assert matched_face["attendance_status"] == "Marked"
    assert matched_face["confidence"] >= 0.62

    # Duplicate prevention: recognizing STU001 again on the same day & subject must NOT double mark
    rec_dup = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_a2),
            "subject": "Machine Learning CS401",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=headers,
    )
    assert rec_dup.status_code == 200
    assert rec_dup.json()["newly_marked_count"] == 0
    assert rec_dup.json()["faces"][0]["attendance_status"] == "Already Marked Today"

    # Unknown person test: Person B must NOT match Alice
    rec_b = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(img_b1),
            "subject": "Machine Learning CS401",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=headers,
    )
    assert rec_b.status_code == 200, rec_b.text
    rec_b_data = rec_b.json()
    assert rec_b_data["faces_detected"] >= 1
    assert rec_b_data["recognized_count"] == 0
    assert rec_b_data["unknown_count"] >= 1
    assert rec_b_data["faces"][0]["status"] == "Unknown"

    # Multi-face composite test: place Person A and Person B side-by-side in one frame
    target_h = 480
    a_resized = cv2.resize(img_a2, (int(img_a2.shape[1] * target_h / img_a2.shape[0]), target_h))
    b_resized = cv2.resize(img_b1, (int(img_b1.shape[1] * target_h / img_b1.shape[0]), target_h))
    spacer = np.full((target_h, 40, 3), 240, dtype=np.uint8)
    multi_img = np.hstack([a_resized, spacer, b_resized])

    rec_multi = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": _encode_bgr_to_data_url(multi_img),
            "subject": "Machine Learning CS401",
            "auto_mark": True,
            "require_liveness": False,
        },
        headers=headers,
    )
    assert rec_multi.status_code == 200, rec_multi.text
    multi_data = rec_multi.json()
    assert multi_data["faces_detected"] >= 2
    assert multi_data["recognized_count"] == 1
    assert multi_data["unknown_count"] >= 1

    # Liveness test 1: two completely identical frames must fail static-frame anti-spoof check
    b64_a2 = _encode_bgr_to_data_url(img_a2)
    rec_live_static = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "previous_image_base64": b64_a2,
            "subject": "Machine Learning CS401",
            "auto_mark": False,
            "require_liveness": True,
        },
        headers=headers,
    )
    assert rec_live_static.status_code == 200
    assert rec_live_static.json()["faces"][0]["status"] == "Liveness Failed"

    # Liveness test 2: natural movement between previous and current frame passes liveness & recognizes
    # Simulate slight camera/head translation while keeping face intact
    m_shift = np.float32([[1, 0, 8], [0, 1, 4]])
    img_a2_shifted = cv2.warpAffine(
        img_a2,
        m_shift,
        (img_a2.shape[1], img_a2.shape[0]),
        borderMode=cv2.BORDER_REPLICATE,
    )
    rec_live_moved = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "previous_image_base64": _encode_bgr_to_data_url(img_a2_shifted),
            "subject": "Machine Learning CS401",
            "auto_mark": False,
            "require_liveness": True,
        },
        headers=headers,
    )
    assert rec_live_moved.status_code == 200
    moved_face = rec_live_moved.json()["faces"][0]
    assert moved_face["liveness_checked"] is True
    assert moved_face["liveness_passed"] is True
    assert moved_face["status"] == "Recognized"
    assert moved_face["student_id"] == "STU001"

    # Attendance history, filters, summary percentage, dashboard, CSV, and Excel exports
    att_list = client.get("/api/attendance?search=STU001&section=Other", headers=headers)
    assert att_list.status_code == 200
    assert att_list.json()["total"] == 1
    assert att_list.json()["items"][0]["section"] == "Other"

    att_miss = client.get("/api/attendance?search=STU001&section=C", headers=headers)
    assert att_miss.status_code == 200
    assert att_miss.json()["total"] == 0

    filters_resp = client.get("/api/attendance/filters", headers=headers)
    assert filters_resp.status_code == 200
    assert "Machine Learning CS401" in filters_resp.json()["subjects"]
    assert "Computer Science" in filters_resp.json()["departments"]
    assert "Other" in filters_resp.json()["sections"]
    assert "A" in filters_resp.json()["sections"]

    summary = client.get(
        "/api/attendance/summary?department=Computer%20Science&section=Other", headers=headers
    ).json()
    assert len(summary) == 1
    assert summary[0]["student_id"] == "STU001"
    assert summary[0]["section"] == "Other"
    assert summary[0]["attendance_percentage"] == 100.0

    all_summary = client.get("/api/attendance/summary", headers=headers).json()
    stu1_summary = next(s for s in all_summary if s["student_id"] == "STU001")
    stu2_summary = next(s for s in all_summary if s["student_id"] == "STU002")
    assert stu1_summary["attendance_percentage"] == 100.0
    assert stu2_summary["attendance_percentage"] == 0.0

    dash = client.get("/api/dashboard/summary", headers=headers).json()
    assert dash["total_students"] == 2
    assert dash["present_students_today"] == 1
    assert dash["absent_students_today"] == 0  # No session officially completed yet
    assert dash["attendance_percentage_today"] == 50.0
    assert dash["unknown_detections_today"] >= 1

    # Recognition logs & performance + settings endpoints
    logs_resp = client.get("/api/recognition/logs?limit=20", headers=headers)
    assert logs_resp.status_code == 200
    assert logs_resp.json()["total"] >= 3

    perf_resp = client.get("/api/recognition/performance", headers=headers)
    assert perf_resp.status_code == 200
    assert perf_resp.json()["enrolled_students_count"] == 1

    ai_cfg = client.get("/api/recognition/settings", headers=headers)
    assert ai_cfg.status_code == 200
    upd_cfg = client.put(
        "/api/recognition/settings",
        json={
            "similarity_threshold": 0.65,
            "liveness_enabled": True,
            "min_face_size_px": 55,
            "consecutive_frames_required": 4,
        },
        headers=headers,
    )
    assert upd_cfg.status_code == 200
    assert upd_cfg.json()["similarity_threshold"] == 0.65
    assert upd_cfg.json()["consecutive_frames_required"] == 4
    # Restore defaults
    client.put(
        "/api/recognition/settings",
        json={
            "similarity_threshold": 0.62,
            "liveness_enabled": False,
            "min_face_size_px": 50,
            "consecutive_frames_required": 3,
        },
        headers=headers,
    )

    csv_resp = client.get("/api/attendance/export/csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "Section" in csv_resp.text
    assert "Other" in csv_resp.text
    assert "STU001" in csv_resp.text
    assert "Machine Learning CS401" in csv_resp.text

    xlsx_resp = client.get("/api/attendance/export/excel", headers=headers)
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert len(rows) >= 2
    assert "Section" in rows[0]
    sec_col = rows[0].index("Section")
    assert rows[1][1] == "STU001"
    assert rows[1][sec_col] == "Other"
    assert "Student Summary (%)" in wb.sheetnames
    sum_rows = list(wb["Student Summary (%)"].iter_rows(values_only=True))
    assert "Section" in sum_rows[0]

    # Biometric deletion & student deletion
    bio_del = client.delete(f"/api/students/{stu1_pk}/biometrics", headers=headers)
    assert bio_del.status_code == 200
    assert bio_del.json()["deleted_embeddings"] == 1

    stu_after = client.get(f"/api/students/{stu1_pk}", headers=headers).json()
    assert stu_after["face_samples_count"] == 0
    assert stu_after["biometric_consent"] is False

    del_resp = client.delete(f"/api/students/{stu1_pk}", headers=headers)
    assert del_resp.status_code == 204


def test_guided_5_direction_pose_and_consecutive_attendance(client: TestClient):
    headers = _login_headers(client)

    person_a_1 = FIXTURES_DIR / "person_a_1.jpg"
    person_a_2 = FIXTURES_DIR / "person_a_2.jpg"
    person_b_1 = FIXTURES_DIR / "person_b_1.jpg"
    if not (person_a_1.exists() and person_a_2.exists() and person_b_1.exists()):
        pytest.skip("Face fixture images not present in backend/tests/fixtures/")

    img_a1 = cv2.imread(str(person_a_1))
    img_a2 = cv2.imread(str(person_a_2))
    img_b1 = cv2.imread(str(person_b_1))

    # Build UP and DOWN perspective face-crop fixtures from img_a1
    h, w = img_a1.shape[:2]
    fc = img_a1[int(h * 0.04) : int(h * 0.44), int(w * 0.30) : int(w * 0.76)]
    fh, fw = fc.shape[:2]
    src = np.float32([[0, 0], [fw, 0], [0, fh], [fw, fh]])
    dst_up = np.float32([[fw * 0.28, fh * 0.26], [fw * 0.72, fh * 0.26], [0, fh], [fw, fh]])
    dst_dn = np.float32([[0, 0], [fw, 0], [fw * 0.28, fh * 0.74], [fw * 0.72, fh * 0.74]])
    img_up = cv2.warpPerspective(fc, cv2.getPerspectiveTransform(src, dst_up), (fw, fh), borderMode=cv2.BORDER_REPLICATE)
    img_dn = cv2.warpPerspective(fc, cv2.getPerspectiveTransform(src, dst_dn), (fw, fh), borderMode=cv2.BORDER_REPLICATE)

    # 1. Verify all 5 directions classify mutually exclusively via /api/students/check-pose
    pose_front = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(img_a1), "target_direction": "FRONT"},
        headers=headers,
    ).json()
    assert pose_front["pose_matched"] is True
    assert pose_front["detected_direction"] == "FRONT"

    pose_up = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(img_up), "target_direction": "UP"},
        headers=headers,
    ).json()
    assert pose_up["pose_matched"] is True
    assert pose_up["detected_direction"] == "UP"

    pose_dn = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(img_dn), "target_direction": "DOWN"},
        headers=headers,
    ).json()
    assert pose_dn["pose_matched"] is True
    assert pose_dn["detected_direction"] == "DOWN"

    pose_left = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(img_b1), "target_direction": "LEFT"},
        headers=headers,
    ).json()
    assert pose_left["pose_matched"] is True
    assert pose_left["detected_direction"] == "LEFT"

    pose_right = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(img_a2), "target_direction": "RIGHT"},
        headers=headers,
    ).json()
    assert pose_right["pose_matched"] is True
    assert pose_right["detected_direction"] == "RIGHT"

    # 2. Incorrect direction must NOT trigger capture
    wrong_pose = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(img_a1), "target_direction": "LEFT"},
        headers=headers,
    ).json()
    assert wrong_pose["pose_matched"] is False
    assert wrong_pose["status"] == "wrong_pose"

    # No-face & multiple-face checks
    blank_img = np.full((320, 320, 3), 240, dtype=np.uint8)
    no_face = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(blank_img), "target_direction": "FRONT"},
        headers=headers,
    ).json()
    assert no_face["pose_matched"] is False
    assert no_face["status"] == "no_face"

    target_h = 480
    a_r = cv2.resize(img_a2, (int(img_a2.shape[1] * target_h / img_a2.shape[0]), target_h))
    b_r = cv2.resize(img_b1, (int(img_b1.shape[1] * target_h / img_b1.shape[0]), target_h))
    multi_img = np.hstack([a_r, np.full((target_h, 40, 3), 240, dtype=np.uint8), b_r])
    multi_face = client.post(
        "/api/students/check-pose",
        json={"image_base64": _encode_bgr_to_data_url(multi_img), "target_direction": "FRONT"},
        headers=headers,
    ).json()
    assert multi_face["pose_matched"] is False
    assert multi_face["status"] == "multiple_faces"

    # 3. Create student and test guided 5-direction enrollment rejection + success
    st_resp = client.post(
        "/api/students",
        json={
            "student_id": "STU_GUIDED_01",
            "full_name": "Guided Pose Student",
            "department": "Computer Science",
            "course": "B.Tech AI",
            "semester": "6",
            "section": "D",
            "email": "guided@example.com",
            "biometric_consent": True,
        },
        headers=headers,
    )
    assert st_resp.status_code == 201
    st_pk = st_resp.json()["id"]

    # Reject identical static FRONT image reused for all 5 directions
    bad_guided = client.post(
        f"/api/students/{st_pk}/enroll-faces",
        json={
            "consent_confirmed": True,
            "images_base64": [_encode_bgr_to_data_url(img_a1)] * 5,
            "directions": ["FRONT", "UP", "DOWN", "LEFT", "RIGHT"],
            "replace_existing": True,
        },
        headers=headers,
    )
    assert bad_guided.status_code == 400

    # For LEFT pose in guided enrollment, create a slightly mirrored-pose or check with real 5 distinct poses
    # Note: flipping img_a2 horizontally converts subject's RIGHT turn into subject's LEFT turn for the same identity
    img_a2_left = cv2.flip(img_a2, 1)
    good_guided = client.post(
        f"/api/students/{st_pk}/enroll-faces",
        json={
            "consent_confirmed": True,
            "images_base64": [
                _encode_bgr_to_data_url(img_a1),
                _encode_bgr_to_data_url(img_up),
                _encode_bgr_to_data_url(img_dn),
                _encode_bgr_to_data_url(img_a2_left),
                _encode_bgr_to_data_url(img_a2),
            ],
            "directions": ["FRONT", "UP", "DOWN", "LEFT", "RIGHT"],
            "replace_existing": True,
        },
        headers=headers,
    )
    assert good_guided.status_code == 200, good_guided.text
    g_data = good_guided.json()
    assert g_data["accepted_samples"] == 5
    assert g_data["total_stored_embeddings"] == 5
    assert [r["pose_direction"] for r in g_data["results"]] == [
        "FRONT",
        "UP",
        "DOWN",
        "LEFT",
        "RIGHT",
    ]

    # 4. Consecutive-frame confirmation test (session_id with confirm_frames=3)
    sess_id = "test-live-session-001"
    subject = "Deep Learning DL501"
    dl_subj_resp = client.post(
        "/api/subjects",
        json={"name": subject, "subject_code": "DL501"},
        headers=headers,
    )
    assert dl_subj_resp.status_code == 201, dl_subj_resp.text
    dl_subj_id = dl_subj_resp.json()["id"]
    b64_a2 = _encode_bgr_to_data_url(img_a2)
    b64_b1 = _encode_bgr_to_data_url(img_b1)

    # Start and finalize attendance session in DB
    start_sess = client.post(
        "/api/recognition/sessions/start",
        json={"session_id": sess_id, "subject_id": dl_subj_id, "subject": subject},
        headers=headers,
    )
    assert start_sess.status_code == 201
    assert start_sess.json()["status"] == "Active"

    # Frame 1: Verifying (1/3)
    f1 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "subject": subject,
            "auto_mark": True,
            "require_liveness": False,
            "session_id": sess_id,
            "confirm_frames": 3,
        },
        headers=headers,
    ).json()
    assert f1["newly_marked_count"] == 0
    assert f1["faces"][0]["status"] == "Verifying"
    assert f1["faces"][0]["consecutive_hits"] == 1

    # Frame 2: Verifying (2/3)
    f2 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "subject": subject,
            "auto_mark": True,
            "require_liveness": False,
            "session_id": sess_id,
            "confirm_frames": 3,
        },
        headers=headers,
    ).json()
    assert f2["newly_marked_count"] == 0
    assert f2["faces"][0]["status"] == "Verifying"
    assert f2["faces"][0]["consecutive_hits"] == 2

    # Interruption: Unknown face resets streak for STU_GUIDED_01
    f_unk = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_b1,
            "subject": subject,
            "auto_mark": True,
            "require_liveness": False,
            "session_id": sess_id,
            "confirm_frames": 3,
        },
        headers=headers,
    ).json()
    assert f_unk["unknown_count"] >= 1
    assert f_unk["newly_marked_count"] == 0

    # Streak restarted: 1/3, 2/3, then 3/3 marks attendance!
    r1 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "subject": subject,
            "auto_mark": True,
            "require_liveness": False,
            "session_id": sess_id,
            "confirm_frames": 3,
        },
        headers=headers,
    ).json()
    assert r1["faces"][0]["consecutive_hits"] == 1
    assert r1["newly_marked_count"] == 0

    r2 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "subject": subject,
            "auto_mark": True,
            "require_liveness": False,
            "session_id": sess_id,
            "confirm_frames": 3,
        },
        headers=headers,
    ).json()
    assert r2["faces"][0]["consecutive_hits"] == 2
    assert r2["newly_marked_count"] == 0

    r3 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "subject": subject,
            "auto_mark": True,
            "require_liveness": False,
            "session_id": sess_id,
            "confirm_frames": 3,
        },
        headers=headers,
    ).json()
    assert r3["newly_marked_count"] == 1
    assert r3["faces"][0]["status"] == "Recognized"
    assert r3["faces"][0]["attendance_marked"] is True
    assert r3["faces"][0]["attendance_status"] == "Marked"

    # Frame 4: Duplicate prevented
    r4 = client.post(
        "/api/recognition/recognize",
        json={
            "image_base64": b64_a2,
            "subject": subject,
            "auto_mark": True,
            "require_liveness": False,
            "session_id": sess_id,
            "confirm_frames": 3,
        },
        headers=headers,
    ).json()
    assert r4["newly_marked_count"] == 0
    assert r4["faces"][0]["attendance_status"] == "Already Marked Today"

    # Attendance history & dashboard updated
    hist = client.get("/api/attendance?search=STU_GUIDED_01", headers=headers).json()
    assert hist["total"] == 1
    assert hist["items"][0]["subject"] == subject

    # Finalize attendance session -> persisted Completed summary
    finish_sess = client.post(
        "/api/recognition/sessions/finish",
        json={
            "session_id": sess_id,
            "subject": subject,
            "students_recognized": 1,
            "unknown_count": 1,
            "duration_seconds": 42,
        },
        headers=headers,
    )
    assert finish_sess.status_code == 200, finish_sess.text
    fin = finish_sess.json()
    assert fin["status"] == "Completed"
    assert fin["present_count"] == 1
    assert fin["absent_count"] >= 1
    assert fin["students_recognized"] == 1
    assert fin["duration_seconds"] == 42
    assert fin["ended_at"] is not None

    # After session completion, absent students are calculated
    dash_after = client.get("/api/dashboard/summary", headers=headers).json()
    assert dash_after["present_students_today"] == 1
    assert dash_after["absent_students_today"] >= 1

    # Cleanup
    assert client.delete(f"/api/students/{st_pk}", headers=headers).status_code == 204
