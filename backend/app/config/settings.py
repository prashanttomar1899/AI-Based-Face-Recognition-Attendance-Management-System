"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve backend root directory: backend/
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    app_name: str = "Smart Attendance AI"
    app_env: str = "development"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    timezone: str = "Asia/Kolkata"

    # Security & JWT
    secret_key: str = "dev-secret-key-please-override-in-production-env-32chars"
    access_token_expire_minutes: int = 480
    algorithm: str = "HS256"
    auth_cookie_name: str = "smart_attendance_session"
    auth_cookie_secure: bool = False
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    login_lockout_seconds: int = 300
    password_reset_expire_minutes: int = 15

    # Database
    database_url: str = f"sqlite:///{(DEFAULT_DATA_DIR / 'attendance.db').as_posix()}"

    # Frontend URL (used in password reset links)
    frontend_base_url: str = "http://localhost:5173"

    # SMTP Email Configuration (for Admin password recovery)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # AI & Computer Vision
    face_detector_backend: str = "mediapipe"
    face_recognition_model: str = "facenet_vggface2"
    cosine_similarity_threshold: float = 0.62
    liveness_default_enabled: bool = False
    min_face_size_px: int = 50
    max_face_samples_per_student: int = 10
    consecutive_frames_required: int = 3

    # Student configuration
    default_section_options: str = "A,B,C,D,E,F,Other"

    # Storage paths
    biometric_storage_dir: str = str(DEFAULT_DATA_DIR / "biometrics")
    export_storage_dir: str = str(DEFAULT_DATA_DIR / "exports")

    model_config = SettingsConfigDict(
        env_file=[str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def model_post_init(self, __context) -> None:
        # Resolve relative sqlite:///./... and relative storage paths against PROJECT_ROOT
        # so running from either project root or backend/ uses the same database & folders.
        if self.database_url.startswith("sqlite:///./"):
            rel = self.database_url[len("sqlite:///./"):]
            self.database_url = f"sqlite:///{(PROJECT_ROOT / rel).resolve().as_posix()}"

        for attr in ("biometric_storage_dir", "export_storage_dir"):
            val = Path(getattr(self, attr))
            if not val.is_absolute():
                setattr(self, attr, str((PROJECT_ROOT / val).resolve()))

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def default_section_list(self) -> List[str]:
        return [sec.strip() for sec in self.default_section_options.split(",") if sec.strip()]

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.smtp_host.strip() and (self.smtp_from.strip() or self.smtp_user.strip()))

    def ensure_directories(self) -> None:
        DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        Path(self.biometric_storage_dir).mkdir(parents=True, exist_ok=True)
        Path(self.export_storage_dir).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
