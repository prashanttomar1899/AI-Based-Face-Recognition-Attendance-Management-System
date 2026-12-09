# AI-Based Smart Attendance Management System

An original, full-stack **Smart Attendance Management System** powered by deep-learning facial recognition (**FaceNet InceptionResnetV1**), **MediaPipe** face detection & 478-point facial landmarks, **OpenCV**, **FastAPI**, **SQLAlchemy (SQLite)**, and **React + Tailwind CSS**.

---

## Key Features

- **Admin Authentication & Security**
  - JWT-authenticated admin routes, bcrypt password hashing (12 rounds), login/logout, profile updates, and password rotation.
  - Private biometric storage: facial embeddings (512-D `float32`) and face samples are never exposed on public endpoints.
- **Student Management & Consent-Based Biometrics**
  - Full student CRUD (Student ID, Full Name, Department, Course, Semester, Email, Registration Date).
  - Informed biometric consent tracking with timestamps.
  - Multi-sample webcam face capture & photo upload (up to 10 samples per student) with per-sample quality validation.
  - One-click deletion of a student's biometric embeddings and stored samples.
- **Real AI Face Recognition & Live Attendance**
  - Multi-face detection using **MediaPipe FaceDetector** (with MTCNN / OpenCV Haar fallbacks).
  - 512-dimensional L2-normalized facial embeddings via **FaceNet (`InceptionResnetV1` pretrained on VGGFace2)**.
  - Vectorized cosine similarity matching with configurable threshold.
  - Simultaneous recognition of multiple students in the same frame + **Unknown Person** detection.
  - Automatic attendance marking with database-enforced duplicate prevention (`student + subject + date`).
  - Optional **MediaPipe FaceLandmarker + multi-frame motion/sharpness liveness check** (anti-spoofing for frozen frames / low-texture captures).
  - Real-time latency telemetry and recognition audit logs.
- **Attendance Management, Dashboard & Reports**
  - Admin KPI dashboard: total students, attendance today, present/absent counts, attendance rate, daily trend charts, department-wise statistics, and recent activity.
  - Searchable & filterable attendance history (by Student ID/Name, Date, Subject, Department).
  - Student attendance percentage calculation across tracked sessions.
  - One-click **CSV** and formatted **Excel (`.xlsx`)** report exports.

---

## Project Structure

```
.
├── .env.example                    # Sample environment variables
├── .gitignore
├── README.md
├── backend/
│   ├── requirements.txt            # Python dependencies
│   ├── init_db.py                  # Standalone database initialization CLI
│   ├── warmup_models.py            # Pre-downloads & verifies AI model weights
│   ├── run.py                      # FastAPI development server entrypoint
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, lifespan, error handlers
│   │   ├── config/settings.py      # Pydantic BaseSettings loader
│   │   ├── core/security.py        # bcrypt hashing & JWT verification
│   │   ├── db/
│   │   │   ├── database.py         # SQLAlchemy engine & SessionLocal
│   │   │   ├── models.py           # Admin, Student, FaceEmbedding, AttendanceRecord, RecognitionLog
│   │   │   └── init_db.py          # Table creation & initial admin seeding
│   │   ├── ai/
│   │   │   ├── detector.py         # MediaPipe BlazeFace / MTCNN / Haar detector
│   │   │   ├── embedder.py         # FaceNet (InceptionResnetV1) 512-D embeddings
│   │   │   ├── liveness.py         # MediaPipe FaceLandmarker + motion/sharpness check
│   │   │   └── engine.py           # Unified recognition & enrollment pipeline
│   │   ├── schemas/                # Pydantic request/response schemas
│   │   └── api/                    # REST API routers (auth, students, recognition, attendance, dashboard)
│   └── tests/
│       └── test_api_and_ai.py      # End-to-end automated API & AI tests
└── frontend/
    ├── package.json
    ├── vite.config.js              # Proxies /api to http://127.0.0.1:8000
    ├── tailwind.config.js
    └── src/
        ├── api/client.js           # REST API client with JWT error handling
        ├── context/AuthContext.jsx
        ├── components/             # Layout, ProtectedRoute, StatCard, StatusBadge, Modal
        └── pages/                  # Dashboard, Students, FaceRegistration, LiveAttendance, History, Reports, Settings
```

---

## Step-by-Step Local Setup & Execution

### Prerequisites
- **Python 3.10 – 3.12**
- **Node.js 18+** and **npm**
- A webcam (optional for testing via photo upload, required for live camera capture)

### 1. Configure Environment Variables

Copy `.env.example` to `.env` in the project root and set a strong random `SECRET_KEY` (and optional `SMTP_*` variables for email password recovery):

```bash
cp .env.example .env
```

*(On Windows PowerShell: `Copy-Item .env.example .env`)*

### 2. Backend Setup

```bash
# Create and activate a Python virtual environment
python -m venv backend/.venv

# Windows PowerShell:
.\backend\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source backend/.venv/bin/activate

# Install Python dependencies
pip install -r backend/requirements.txt

# Initialize SQLite database and default admin account
python backend/init_db.py

# Pre-download and verify AI models (MediaPipe & FaceNet VGGFace2)
python backend/warmup_models.py
```

Start the FastAPI backend server:

```bash
python backend/run.py
```

The backend runs at `http://localhost:8000`. Interactive OpenAPI/Swagger documentation is available at `http://localhost:8000/docs`.

### 3. Frontend Setup

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

### 4. First-Time Admin Setup

There are **no default or hardcoded Admin credentials**.

1. On a fresh installation with an empty database, opening the app automatically redirects to `/setup` (**First-Time Admin Setup**).
2. Enter your Full Name, Email Address, Admin Username, and a strong Password.
3. Once the initial Administrator account is created, public Admin registration is permanently disabled for that installation.
4. Sign in at `/login` with your newly created Admin credentials.

### 5. Password Recovery (Email & Owner-Assisted Local CLI)

- **Email Recovery (SMTP):** Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, and `FRONTEND_BASE_URL` in `.env`, then use **Forgot Password?** on `/login`.
- **Owner-Assisted Local CLI Recovery:** When SMTP is not configured (e.g., local/self-hosted deployments), reset the Administrator password directly on the server:

```bash
cd backend
python -m app.cli_reset_admin_password --identifier <admin_username_or_email>
```

This interactively prompts for a new password (without echoing), hashes it with bcrypt, updates the existing Admin account, and invalidates all active sessions.

---


### 1. Admin Dashboard

The admin dashboard provides an overview of the attendance management system, including total students, teachers, attendance statistics, daily attendance trends, and recent activities.

![Admin Dashboard](admin-dashboard.png)

### 2. Teacher Management – Create Teacher Account

Admin can create teacher accounts and provide login credentials to teachers.

![Teacher Management](teacher-management.png)

### 3. Teacher Dashboard

The teacher dashboard allows teachers to access their dashboard and manage attendance-related activities.

![Teacher Dashboard](teacher-dashboard.png)

### 4. Student Registration

Admin can register new students by entering their details, such as Student ID, Full Name, Department, Course, Semester, and Email Address.

![Student Registration](student-registration.png)

### 5. Face Verification During Student Registration

During student registration, the system captures and verifies the student's face using AI-based facial recognition before storing facial data for attendance identification.

![Face Verification During Registration](face-verification-registration.png)

### 6. Face Verification During Attendance

During live attendance, the system detects and recognizes students using AI-based facial recognition. Once a registered student is successfully identified, attendance is automatically marked in the database.

![Face Verification During Attendance](face-verification-attendance.png)

### 7. Attendance Reports

The system provides detailed attendance reports, allowing the admin to view student attendance records, track attendance percentages, and export reports in CSV and Excel formats.

![Attendance Reports](attendance-report.png)



## REST API Reference

All routes except `/api/health` and `/api/auth/login` require `Authorization: Bearer <token>`.

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service and AI backend health check |
| `POST` | `/api/auth/login` | Admin login (returns JWT) |
| `POST` | `/api/auth/logout` | Logout confirmation |
| `GET` | `/api/auth/me` | Current admin profile |
| `PUT` | `/api/auth/profile` | Update admin name & email |
| `POST` | `/api/auth/change-password` | Change admin password |
| `GET` | `/api/dashboard/summary` | KPIs, daily trend, department stats, recent activity |
| `GET` | `/api/students` | Search/filter students |
| `POST` | `/api/students` | Register a new student |
| `PUT` | `/api/students/{id}` | Update student record |
| `DELETE` | `/api/students/{id}` | Delete student & cascade biometrics/attendance |
| `POST` | `/api/students/{id}/enroll-faces` | Consent-verified face sample enrollment & embedding |
| `DELETE` | `/api/students/{id}/biometrics` | Delete stored facial embeddings & face images |
| `POST` | `/api/recognition/recognize` | Multi-face recognition, liveness check & auto-attendance |
| `GET` | `/api/recognition/logs` | Recognition audit logs |
| `GET` | `/api/recognition/performance` | AI model & latency metrics |
| `GET/PUT` | `/api/recognition/settings` | Read/update similarity threshold, liveness & min face size |
| `GET` | `/api/attendance` | Search/filter attendance records |
| `GET` | `/api/attendance/summary` | Per-student attendance percentages |
| `GET` | `/api/attendance/export/csv` | Download filtered attendance CSV |
| `GET` | `/api/attendance/export/excel` | Download filtered attendance Excel (`.xlsx`) |

---

## Running Automated Tests

```bash
backend/.venv/Scripts/python.exe -m pytest backend/tests -v
```
