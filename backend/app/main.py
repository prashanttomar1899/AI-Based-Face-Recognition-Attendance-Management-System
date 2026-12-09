"""FastAPI application entrypoint, middleware, error handling, and API routers."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import attendance, auth, dashboard, recognition, sections, students, subjects, teachers
from app.config.settings import get_settings
from app.db.init_db import init_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_database()
    yield


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description=(
        "AI-Based Smart Attendance Management System powered by deep-learning facial "
        "embeddings (FaceNet), MediaPipe facial detection/landmarks, and FastAPI."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
        errors.append(f"{loc}: {err.get('msg')}" if loc else err.get("msg"))
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "; ".join(errors)},
    )


@app.get("/api/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "detector_backend": settings.face_detector_backend,
        "recognition_model": settings.face_recognition_model,
    }


app.include_router(auth.router)
app.include_router(teachers.router)
app.include_router(subjects.router)
app.include_router(sections.router)
app.include_router(students.router)
app.include_router(recognition.router)
app.include_router(attendance.router)
app.include_router(dashboard.router)
app.include_router(dashboard.teacher_router)
