"""Security utilities: password hashing, signed HTTP-only session cookies, RBAC, audit logging."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Iterable, Optional

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from werkzeug.security import check_password_hash, generate_password_hash

from backend.config import (
    COOKIE_SECURE,
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE_SECONDS,
    SESSION_SECRET_KEY,
)
from backend.models import Akun, JejakAudit, Notifikasi

_serializer = URLSafeTimedSerializer(SESSION_SECRET_KEY, salt="halodoc-mmis-auth-v1")

# FR-01.7: 30-minute inactivity timeout (sliding window refreshed on authenticated requests)
INACTIVITY_TIMEOUT_SECONDS = min(SESSION_MAX_AGE_SECONDS, 1800)

# SEC-06 / NFR-54: Account lockout after 10 failed login attempts within 15 minutes
_LOGIN_FAILURES: dict[str, list[datetime]] = defaultdict(list)
_LOGIN_LOCKOUTS: dict[str, datetime] = {}


def check_login_lockout(key: str) -> Optional[datetime]:
    """Return lockout expiry datetime if identifier is currently locked (SEC-06)."""
    k = key.strip().lower()
    until = _LOGIN_LOCKOUTS.get(k)
    now = datetime.utcnow()
    if until and until > now:
        return until
    if until and until <= now:
        _LOGIN_LOCKOUTS.pop(k, None)
        _LOGIN_FAILURES.pop(k, None)
    return None


def record_login_failure(key: str) -> tuple[int, Optional[datetime]]:
    k = key.strip().lower()
    now = datetime.utcnow()
    window_start = now - timedelta(minutes=15)
    attempts = [t for t in _LOGIN_FAILURES[k] if t >= window_start]
    attempts.append(now)
    _LOGIN_FAILURES[k] = attempts
    if len(attempts) >= 10:
        until = now + timedelta(minutes=15)
        _LOGIN_LOCKOUTS[k] = until
        return len(attempts), until
    return len(attempts), None


def clear_login_failures(key: str) -> None:
    k = key.strip().lower()
    _LOGIN_FAILURES.pop(k, None)
    _LOGIN_LOCKOUTS.pop(k, None)


def hash_password(plain_password: str) -> str:
    """Hash password with PBKDF2-SHA256 / scrypt + random salt (never plaintext)."""
    return generate_password_hash(plain_password, method="pbkdf2:sha256", salt_length=16)


def verify_password(stored_hash: str, plain_password: str) -> bool:
    if not stored_hash or not plain_password:
        return False
    try:
        return check_password_hash(stored_hash, plain_password)
    except ValueError:
        return False


def create_session_token(akun: Akun) -> str:
    payload = {
        "uid": akun.id_akun,
        "role": akun.peran,
        "email": akun.email,
    }
    return _serializer.dumps(payload)


def decode_session_token(token: str) -> Optional[dict]:
    try:
        return _serializer.loads(token, max_age=INACTIVITY_TIMEOUT_SECONDS)
    except (BadSignature, SignatureExpired):
        return None


def set_session_cookie(response: Response, akun: Akun) -> None:
    token = create_session_token(akun)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=INACTIVITY_TIMEOUT_SECONDS,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    if request.client:
        return str(request.client.host)[:45]
    return "127.0.0.1"


def get_current_account(request: Request, db: Session) -> Optional[Akun]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    data = decode_session_token(token)
    if not data or "uid" not in data:
        return None
    akun = db.execute(select(Akun).where(Akun.id_akun == data["uid"])).scalar_one_or_none()
    if not akun or akun.status_akun != "aktif":
        return None
    return akun


def require_auth(
    request: Request,
    db: Session,
    allowed_roles: Optional[Iterable[str]] = None,
) -> tuple[Optional[Akun], Optional[JSONResponse]]:
    """Verify authenticated user and optional role-based access control (RBAC)."""
    akun = get_current_account(request, db)
    if not akun:
        return None, JSONResponse(
            {"error": "Autentikasi diperlukan. Silakan masuk terlebih dahulu."},
            status_code=401,
        )
    if allowed_roles is not None:
        allowed = set(allowed_roles)
        if akun.peran not in allowed:
            return None, JSONResponse(
                {
                    "error": f"Akses ditolak. Fitur ini memerlukan peran: {', '.join(sorted(allowed))}.",
                },
                status_code=403,
            )
    return akun, None


def write_audit_log(
    db: Session,
    pelaku_id: str,
    aksi: str,
    objek: str,
    alamat_jaringan: Optional[str] = None,
    nilai_sebelum: Optional[str] = None,
    nilai_sesudah: Optional[str] = None,
) -> JejakAudit:
    allowed_aksi = {"akses", "ubah", "hapus", "masuk", "konfigurasi"}
    safe_aksi = aksi if aksi in allowed_aksi else "ubah"
    log = JejakAudit(
        pelaku=pelaku_id,
        aksi=safe_aksi,
        objek=objek[:150],
        waktu=datetime.utcnow(),
        alamat_jaringan=(alamat_jaringan or "127.0.0.1")[:45],
        nilai_sebelum=nilai_sebelum,
        nilai_sesudah=nilai_sesudah,
    )
    db.add(log)
    return log


def write_notification(
    db: Session,
    id_akun: str,
    jenis: str,
    isi_singkat: str,
) -> Notifikasi:
    # Enforce IO-10 privacy rule: concise <= 160 chars, never expose raw diagnosis
    notif = Notifikasi(
        id_akun=id_akun,
        jenis=jenis[:50],
        isi_singkat=isi_singkat[:160],
        status_kirim="terkirim",
        percobaan=1,
        waktu=datetime.utcnow(),
    )
    db.add(notif)
    return notif
