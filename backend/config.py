"""Application configuration loaded from environment variables (Local & Vercel Serverless compatible)."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = os.getenv("VERCEL") == "1" or bool(os.getenv("VERCEL_ENV"))


def _load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv()

APP_ENV = os.getenv("APP_ENV", "production" if IS_VERCEL else "development")
APP_HOST = os.getenv("APP_HOST", "127.0.0.1")
APP_PORT = int(os.getenv("APP_PORT", "8000"))
APP_DEBUG = os.getenv("APP_DEBUG", "false").lower() == "true"

SESSION_SECRET_KEY = os.getenv(
    "SESSION_SECRET_KEY",
    "halodoc-mmis-dev-secret-change-in-production-9f4e2a1c8b7d6e5f",
)
SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "halodoc_mmis_session")
SESSION_MAX_AGE_SECONDS = int(os.getenv("SESSION_MAX_AGE_SECONDS", "86400"))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true" if IS_VERCEL else "false").lower() == "true"

if IS_VERCEL:
    DEFAULT_DB_PATH = Path("/tmp/halodoc_mmis.db")
    DEFAULT_UPLOAD_DIR = Path("/tmp/halodoc_uploads")
else:
    DEFAULT_DB_PATH = BASE_DIR / "data" / "halodoc_mmis.db"
    DEFAULT_UPLOAD_DIR = BASE_DIR / "data" / "uploads"

# Support DATABASE_URL, Vercel Postgres (POSTGRES_URL), or SQLite fallback
_raw_db_url = (
    os.getenv("DATABASE_URL")
    or os.getenv("POSTGRES_URL")
    or os.getenv("POSTGRES_DATABASE_URL")
    or f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
).strip()

# Normalize postgres:// -> postgresql+psycopg2:// for SQLAlchemy 2.0
if _raw_db_url.startswith("postgres://"):
    _raw_db_url = "postgresql+psycopg2://" + _raw_db_url[len("postgres://") :]
elif _raw_db_url.startswith("postgresql://"):
    _raw_db_url = "postgresql+psycopg2://" + _raw_db_url[len("postgresql://") :]

DATABASE_URL = _raw_db_url

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(DEFAULT_UPLOAD_DIR)))
if not UPLOAD_DIR.is_absolute():
    UPLOAD_DIR = (BASE_DIR / UPLOAD_DIR).resolve()
MAX_UPLOAD_SIZE_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_MB", "20")) * 1024 * 1024

AUTO_SEED_DEMO_DATA = os.getenv("AUTO_SEED_DEMO_DATA", "true").lower() == "true"
FRONTEND_DIR = BASE_DIR / "frontend"
