"""SQLAlchemy 2.0 database engine and session management (PostgreSQL & SQLite compatible)."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from backend.config import DATABASE_URL, IS_VERCEL, UPLOAD_DIR


class Base(DeclarativeBase):
    pass


def _normalize_url(url: str) -> str:
    url = url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


def _prepare_storage_dirs(url: str) -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if url.startswith("sqlite:///"):
        raw_path = url.replace("sqlite:///", "", 1)
        if raw_path and raw_path != ":memory:":
            db_path = Path(raw_path)
            db_path.parent.mkdir(parents=True, exist_ok=True)


def build_engine(url: str = DATABASE_URL):
    url = _normalize_url(url)
    _prepare_storage_dirs(url)
    connect_args = {}
    engine_kwargs = {"future": True, "pool_pre_ping": True}
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    elif IS_VERCEL:
        # PgBouncer / Neon serverless pooling: NullPool avoids stale or exhausted Lambda connections
        engine_kwargs["poolclass"] = NullPool
    eng = create_engine(url, connect_args=connect_args, **engine_kwargs)

    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


engine = build_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def configure_database(url: str) -> None:
    """Rebind global engine/sessionmaker (useful for isolated automated testing)."""
    global engine, SessionLocal
    engine = build_engine(url)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from backend import models  # noqa: F401

    existing = set(inspect(engine).get_table_names())
    needed = set(Base.metadata.tables.keys())
    if needed.issubset(existing):
        return
    try:
        Base.metadata.create_all(bind=engine, checkfirst=True)
    except (IntegrityError, ProgrammingError):
        # Concurrent serverless cold-start already created the table(s)
        pass
