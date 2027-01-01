"""Authentication, OTP Verification, 2FA, Password Reset, Doctor STR/SIP Upload & Session Management (UC01 / FR-01)."""
from __future__ import annotations

import hashlib
import json
import random
import re
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import desc, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from backend.config import UPLOAD_DIR
from backend.database import get_db
from backend.models import (
    Admin,
    Akun,
    AlamatPengiriman,
    Dokter,
    DokumenDokter,
    Mitra,
    OtpVerifikasi,
    Pasien,
    Persetujuan,
    PreferensiNotifikasi,
    ProfilKesehatan,
)
from backend.pdf_utils import scan_malware_bytes
from backend.schemas import (
    LoginRequest,
    OtpRequestSchema,
    OtpVerifySchema,
    RegisterRequest,
    ResetPasswordRequest,
)
from backend.security import (
    check_login_lockout,
    clear_login_failures,
    clear_session_cookie,
    get_client_ip,
    get_current_account,
    hash_password,
    record_login_failure,
    require_auth,
    set_session_cookie,
    verify_password,
    write_audit_log,
    write_notification,
)

OTP_EXPIRY_MINUTES = 5
OTP_MAX_FAILS = 5
OTP_LOCKOUT_MINUTES = 15
ALLOWED_DOC_MIME = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}
MAX_STR_SIP_BYTES = 10 * 1024 * 1024  # 10 MB per FR-01.5


def _generate_otp_code() -> str:
    return f"{random.randint(100000, 999999)}"


def _create_otp_challenge(db: Session, tujuan: str, keperluan: str) -> tuple[OtpVerifikasi | None, str | None]:
    now = datetime.utcnow()
    # Check active lockout on this target+purpose
    recent = db.execute(
        select(OtpVerifikasi)
        .where(OtpVerifikasi.tujuan == tujuan, OtpVerifikasi.keperluan == keperluan)
        .order_by(desc(OtpVerifikasi.waktu_dibuat))
    ).scalars().first()
    if recent and recent.terkunci_hingga and recent.terkunci_hingga > now:
        mins = max(1, int((recent.terkunci_hingga - now).total_seconds() // 60) + 1)
        return None, f"Terlalu banyak percobaan OTP gagal. Coba lagi dalam {mins} menit."

    otp = OtpVerifikasi(
        tujuan=tujuan,
        kode_otp=_generate_otp_code(),
        keperluan=keperluan,
        percobaan_gagal=0,
        kedaluwarsa=now + timedelta(minutes=OTP_EXPIRY_MINUTES),
        terpakai=False,
        waktu_dibuat=now,
    )
    db.add(otp)
    db.flush()
    return otp, None


def _verify_otp_challenge(db: Session, tujuan: str, kode_otp: str, keperluan: str, consume: bool = True) -> tuple[bool, str]:
    now = datetime.utcnow()
    otp = db.execute(
        select(OtpVerifikasi)
        .where(
            OtpVerifikasi.tujuan == tujuan,
            OtpVerifikasi.keperluan == keperluan,
            OtpVerifikasi.terpakai == False,  # noqa: E712
        )
        .order_by(desc(OtpVerifikasi.waktu_dibuat))
    ).scalars().first()

    if not otp:
        return False, "Kode OTP tidak ditemukan atau sudah digunakan. Silakan minta kode baru."
    if otp.terkunci_hingga and otp.terkunci_hingga > now:
        mins = max(1, int((otp.terkunci_hingga - now).total_seconds() // 60) + 1)
        return False, f"Verifikasi OTP terkunci sementara (5× gagal). Coba lagi dalam {mins} menit."
    if otp.kedaluwarsa < now:
        return False, "Kode OTP telah kedaluwarsa (batas 5 menit). Silakan minta kode baru."

    if otp.kode_otp != kode_otp.strip():
        otp.percobaan_gagal += 1
        if otp.percobaan_gagal >= OTP_MAX_FAILS:
            otp.terkunci_hingga = now + timedelta(minutes=OTP_LOCKOUT_MINUTES)
            db.commit()
            return False, "OTP salah 5 kali berturut-turut. Verifikasi diblokir selama 15 menit (FR-01.3)."
        db.commit()
        sisa = OTP_MAX_FAILS - otp.percobaan_gagal
        return False, f"Kode OTP salah. Sisa percobaan: {sisa} kali."

    if consume:
        otp.terpakai = True
    return True, "Kode OTP terverifikasi."


def _validate_password_strength(pw: str) -> bool:
    return len(pw) >= 8 and bool(re.search(r"[A-Za-z]", pw)) and bool(re.search(r"[0-9]", pw))


def serialize_account(db: Session, akun: Akun) -> dict:
    payload = {
        "id_akun": akun.id_akun,
        "peran": akun.peran,
        "nama": akun.nama,
        "nomor_ponsel": akun.nomor_ponsel,
        "email": akun.email,
        "status_akun": akun.status_akun,
        "waktu_dibuat": akun.waktu_dibuat.isoformat() if akun.waktu_dibuat else None,
        "default_page": "home" if akun.peran == "pasien" else "portal",
    }

    if akun.peran == "pasien":
        pas = db.execute(select(Pasien).where(Pasien.id_akun == akun.id_akun)).scalar_one_or_none()
        prof = db.execute(
            select(ProfilKesehatan).where(ProfilKesehatan.id_akun == akun.id_akun)
        ).scalar_one_or_none()
        consent = db.execute(
            select(Persetujuan)
            .where(Persetujuan.id_akun == akun.id_akun)
            .order_by(Persetujuan.waktu.desc())
        ).scalars().first()
        if pas:
            today = date.today()
            age = today.year - pas.tanggal_lahir.year - (
                (today.month, today.day) < (pas.tanggal_lahir.month, pas.tanggal_lahir.day)
            )
            payload["pasien"] = {
                "tanggal_lahir": pas.tanggal_lahir.isoformat(),
                "umur": max(age, 0),
                "jenis_kelamin": pas.jenis_kelamin,
                "jenis_kelamin_label": "Laki-laki" if pas.jenis_kelamin == "L" else "Perempuan",
                "alergi": pas.alergi or "Tidak ada data alergi",
                "tinggi_cm": prof.tinggi_cm if prof else 165,
                "berat_kg": float(prof.berat_kg) if prof else 60.0,
                "halocoins": prof.halocoins if prof else 12500,
                "bahasa": prof.bahasa if prof else "ID",
                "pengingat_obat": json.loads(prof.pengingat_obat_json) if prof else [],
                "consent_version": consent.versi_teks if consent else "v1.2",
                "consent_status": consent.status if consent else "diberikan",
                "consent_at": consent.waktu.strftime("%Y-%m-%d %H:%M") if consent else None,
            }
    elif akun.peran == "dokter":
        dok = db.execute(select(Dokter).where(Dokter.id_akun == akun.id_akun)).scalar_one_or_none()
        if dok:
            payload["dokter"] = {
                "spesialisasi": dok.spesialisasi,
                "nomor_str": dok.nomor_str,
                "nomor_sip": dok.nomor_sip,
                "status_verifikasi": dok.status_verifikasi,
                "tarif": float(dok.tarif),
            }
    elif akun.peran == "mitra":
        mit = db.execute(select(Mitra).where(Mitra.id_akun == akun.id_akun)).scalar_one_or_none()
        if mit:
            payload["mitra"] = {
                "jenis": mit.jenis,
                "nama_mitra": mit.nama_mitra,
                "status_aktif": mit.status_aktif,
            }
    elif akun.peran == "admin":
        adm = db.execute(select(Admin).where(Admin.id_akun == akun.id_akun)).scalar_one_or_none()
        if adm:
            payload["admin"] = {"peran_admin": adm.peran_admin}

    return payload


async def request_otp(request: Request) -> JSONResponse:
    """Issue a 6-digit single-use OTP valid for 5 minutes (FR-01.2, FR-01.9)."""
    try:
        data = OtpRequestSchema(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Tujuan OTP tidak valid.", "details": str(exc)}, status_code=400)

    tujuan = data.tujuan.strip()
    with get_db() as db:
        if data.keperluan == "reset_password":
            akun = db.execute(
                select(Akun).where(or_(Akun.email == tujuan.lower(), Akun.nomor_ponsel == tujuan))
            ).scalar_one_or_none()
            if not akun:
                return JSONResponse({"error": "Akun dengan email/nomor ponsel tersebut tidak ditemukan."}, status_code=404)
            tujuan = akun.nomor_ponsel

        otp, err = _create_otp_challenge(db, tujuan, data.keperluan)
        if err:
            return JSONResponse({"error": err}, status_code=429)
        db.commit()
        return JSONResponse(
            {
                "message": f"Kode OTP 6 digit telah dikirim ke {tujuan} (berlaku 5 menit).",
                "tujuan": tujuan,
                "expires_in_seconds": OTP_EXPIRY_MINUTES * 60,
                "dev_otp": otp.kode_otp,  # Demo gateway preview for testing without paid SMS provider
            }
        )


async def verify_otp_endpoint(request: Request) -> JSONResponse:
    """Verify a 6-digit OTP without consuming yet if used as pre-check, or consume."""
    try:
        data = OtpVerifySchema(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Format OTP harus 6 digit angka.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        ok, msg = _verify_otp_challenge(db, data.tujuan.strip(), data.kode_otp, data.keperluan, consume=False)
        if not ok:
            return JSONResponse({"error": msg}, status_code=400)
        return JSONResponse({"verified": True, "message": msg})


async def login(request: Request) -> JSONResponse:
    """Login with brute-force lockout (SEC-06) & mandatory 2FA OTP for Dokter/Mitra/Admin (FR-01.8, SEC-05)."""
    try:
        body = await request.json()
        data = LoginRequest(**body)
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Format input login tidak valid.", "details": str(exc)}, status_code=400)

    identifier = data.identifier.strip()
    lock_until = check_login_lockout(identifier)
    if lock_until:
        mins = max(1, int((lock_until - datetime.utcnow()).total_seconds() // 60) + 1)
        return JSONResponse(
            {"error": f"Akun diblokir sementara setelah 10 percobaan gagal (SEC-06). Coba lagi dalam {mins} menit."},
            status_code=429,
        )

    with get_db() as db:
        akun = db.execute(
            select(Akun).where(
                or_(Akun.email == identifier.lower(), Akun.nomor_ponsel == identifier)
            )
        ).scalar_one_or_none()

        if not akun or not verify_password(akun.hash_kata_sandi, data.password):
            attempts, locked = record_login_failure(identifier)
            if locked:
                return JSONResponse(
                    {"error": "Terlalu banyak percobaan masuk gagal (10×). Akun diblokir sementara selama 15 menit."},
                    status_code=429,
                )
            return JSONResponse(
                {"error": f"Email/nomor ponsel atau kata sandi salah (percobaan {attempts}/10)."},
                status_code=401,
            )

        if akun.status_akun == "menunggu_verifikasi":
            return JSONResponse(
                {"error": "Akun Anda masih menunggu verifikasi STR/SIP oleh Admin Operasional."},
                status_code=403,
            )

        if akun.status_akun != "aktif":
            return JSONResponse(
                {"error": f"Akun tidak aktif (status: {akun.status_akun}). Hubungi admin."},
                status_code=403,
            )

        # FR-01.8 / SEC-05: Mandatory 2FA OTP for Dokter, Mitra, and Admin
        if akun.peran in ("dokter", "mitra", "admin"):
            if not data.otp_code:
                otp, err = _create_otp_challenge(db, akun.nomor_ponsel, "login_2fa")
                if err:
                    return JSONResponse({"error": err}, status_code=429)
                db.commit()
                return JSONResponse(
                    {
                        "requires_2fa": True,
                        "peran": akun.peran,
                        "tujuan": akun.nomor_ponsel,
                        "dev_otp": otp.kode_otp,
                        "message": f"Autentikasi Dua Faktor (2FA) wajib untuk peran {akun.peran.upper()}. Masukkan kode OTP 6 digit.",
                    },
                    status_code=202,
                )
            ok, msg = _verify_otp_challenge(db, akun.nomor_ponsel, data.otp_code, "login_2fa", consume=True)
            if not ok:
                return JSONResponse({"error": msg, "requires_2fa": True}, status_code=401)

        clear_login_failures(identifier)
        write_audit_log(
            db,
            pelaku_id=akun.id_akun,
            aksi="masuk",
            objek=f"akun:{akun.id_akun}",
            alamat_jaringan=get_client_ip(request),
            nilai_sesudah=f"login_berhasil peran={akun.peran} 2fa={'ya' if akun.peran != 'pasien' else 'opsional'}",
        )
        db.commit()

        user_data = serialize_account(db, akun)
        resp = JSONResponse({"message": "Login berhasil.", "user": user_data})
        set_session_cookie(resp, akun)
        return resp


async def reset_password(request: Request) -> JSONResponse:
    """FR-01.9: Reset password via 6-digit OTP."""
    try:
        data = ResetPasswordRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Format reset kata sandi tidak valid.", "details": str(exc)}, status_code=400)

    if not _validate_password_strength(data.new_password):
        return JSONResponse(
            {"error": "Kata sandi baru minimal 8 karakter dan harus mengandung huruf serta angka."},
            status_code=400,
        )

    ident = data.identifier.strip()
    with get_db() as db:
        akun = db.execute(
            select(Akun).where(or_(Akun.email == ident.lower(), Akun.nomor_ponsel == ident))
        ).scalar_one_or_none()
        if not akun:
            return JSONResponse({"error": "Akun tidak ditemukan."}, status_code=404)

        ok, msg = _verify_otp_challenge(db, akun.nomor_ponsel, data.kode_otp, "reset_password", consume=True)
        if not ok:
            return JSONResponse({"error": msg}, status_code=400)

        akun.hash_kata_sandi = hash_password(data.new_password)
        clear_login_failures(ident)
        clear_login_failures(akun.nomor_ponsel)
        if akun.email:
            clear_login_failures(akun.email)
        write_notification(
            db,
            akun.id_akun,
            "keamanan",
            "Kata sandi akun Halodoc MMIS Anda berhasil diatur ulang melalui OTP.",
        )
        write_audit_log(
            db,
            pelaku_id=akun.id_akun,
            aksi="ubah",
            objek=f"akun_sandi:{akun.id_akun}",
            alamat_jaringan=get_client_ip(request),
            nilai_sesudah="reset_password_via_otp",
        )
        db.commit()
        return JSONResponse({"message": "Kata sandi berhasil diatur ulang. Silakan masuk dengan kata sandi baru."})


async def register(request: Request) -> JSONResponse:
    try:
        body = await request.json()
        data = RegisterRequest(**body)
    except (ValueError, ValidationError) as exc:
        return JSONResponse(
            {"error": "Data pendaftaran belum lengkap atau tidak valid.", "details": str(exc)},
            status_code=400,
        )

    if not _validate_password_strength(data.password):
        return JSONResponse(
            {"error": "Kata sandi minimal 8 karakter dengan kombinasi huruf dan angka (FR-01.1)."},
            status_code=400,
        )

    if not data.persetujuan_pdp:
        return JSONResponse(
            {"error": "Anda wajib menyetujui Kebijakan Privasi & UU PDP No. 27/2022."},
            status_code=400,
        )

    with get_db() as db:
        # FR-01.2 / FR-01.3: Verify OTP if supplied (or verify active OTP challenge exists for phone)
        if data.otp_code:
            ok, msg = _verify_otp_challenge(db, data.nomor_ponsel, data.otp_code, "register", consume=True)
            if not ok:
                return JSONResponse({"error": msg}, status_code=400)

        dup = db.execute(
            select(Akun).where(
                or_(Akun.email == data.email, Akun.nomor_ponsel == data.nomor_ponsel)
            )
        ).scalar_one_or_none()
        if dup:
            return JSONResponse(
                {"error": "Email atau nomor ponsel sudah terdaftar."},
                status_code=409,
            )

        if data.peran == "pasien":
            if not data.tanggal_lahir or not data.jenis_kelamin:
                return JSONResponse(
                    {"error": "Pasien wajib mengisi tanggal lahir dan jenis kelamin."},
                    status_code=400,
                )
        elif data.peran == "dokter":
            if not data.spesialisasi or not data.nomor_str or not data.nomor_sip:
                return JSONResponse(
                    {"error": "Dokter wajib mengisi spesialisasi, nomor STR, dan nomor SIP."},
                    status_code=400,
                )
            dup_str = db.execute(
                select(Dokter).where(Dokter.nomor_str == data.nomor_str.strip())
            ).scalar_one_or_none()
            if dup_str:
                return JSONResponse({"error": "Nomor STR sudah terdaftar."}, status_code=409)
        elif data.peran == "mitra":
            if not data.jenis_mitra or not data.nama_mitra:
                return JSONResponse(
                    {"error": "Mitra wajib mengisi jenis (apotek/laboratorium) dan nama mitra."},
                    status_code=400,
                )

        status_akun = "menunggu_verifikasi" if data.peran == "dokter" else "aktif"

        try:
            akun = Akun(
                peran=data.peran,
                nama=data.nama.strip(),
                nomor_ponsel=data.nomor_ponsel,
                email=data.email,
                hash_kata_sandi=hash_password(data.password),
                status_akun=status_akun,
                waktu_dibuat=datetime.utcnow(),
            )
            db.add(akun)
            db.flush()

            db.add(
                Persetujuan(
                    id_akun=akun.id_akun,
                    versi_teks="v1.2",
                    waktu=datetime.utcnow(),
                    status="diberikan",
                )
            )

            if data.peran == "pasien":
                db.add(
                    Pasien(
                        id_akun=akun.id_akun,
                        tanggal_lahir=data.tanggal_lahir,
                        jenis_kelamin=data.jenis_kelamin,
                        alergi=(data.alergi or "Tidak ada data alergi").strip(),
                    )
                )
                db.flush()
                db.add(
                    ProfilKesehatan(
                        id_akun=akun.id_akun,
                        tinggi_cm=165,
                        berat_kg=Decimal("60.0"),
                        halocoins=10000,
                        bahasa="ID",
                        pengingat_obat_json="[]",
                    )
                )
                db.add(
                    AlamatPengiriman(
                        id_pasien=akun.id_akun,
                        label="Alamat Utama",
                        alamat_lengkap="Bandung, Jawa Barat",
                        catatan="Silakan perbarui alamat lengkap di menu Pengaturan",
                        telepon_penerima=data.nomor_ponsel,
                    )
                )
                for jns in ("konsultasi", "pesanan_obat", "pembayaran", "keamanan"):
                    db.add(
                        PreferensiNotifikasi(
                            id_akun=akun.id_akun,
                            jenis=jns,
                            kanal="dalam_aplikasi",
                            aktif=True,
                        )
                    )
            elif data.peran == "dokter":
                db.add(
                    Dokter(
                        id_akun=akun.id_akun,
                        spesialisasi=data.spesialisasi.strip(),
                        nomor_str=data.nomor_str.strip(),
                        nomor_sip=data.nomor_sip.strip(),
                        status_verifikasi="menunggu",
                        tarif=Decimal(str(max(0, data.tarif or 50000))),
                    )
                )
            elif data.peran == "mitra":
                db.add(
                    Mitra(
                        id_akun=akun.id_akun,
                        jenis=data.jenis_mitra,
                        nama_mitra=data.nama_mitra.strip(),
                        status_aktif=True,
                    )
                )

            write_audit_log(
                db,
                pelaku_id=akun.id_akun,
                aksi="ubah",
                objek=f"akun:{akun.id_akun}",
                alamat_jaringan=get_client_ip(request),
                nilai_sesudah=f"registrasi peran={akun.peran} status={status_akun} otp={'ya' if data.otp_code else 'langsung'}",
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            return JSONResponse({"error": "Data akun duplikat terdeteksi."}, status_code=409)

        user_data = serialize_account(db, akun)
        if status_akun == "menunggu_verifikasi":
            return JSONResponse(
                {
                    "message": "Pendaftaran dokter berhasil! Unggah berkas STR/SIP Anda; akun akan aktif setelah verifikasi Admin.",
                    "pending_verification": True,
                    "user": user_data,
                },
                status_code=201,
            )

        resp = JSONResponse(
            {"message": "Pendaftaran berhasil. Selamat datang di Halodoc MMIS!", "user": user_data},
            status_code=201,
        )
        set_session_cookie(resp, akun)
        return resp


async def upload_doctor_document(request: Request) -> JSONResponse:
    """FR-01.5: Upload STR or SIP file (PDF/JPEG/PNG <= 10 MB) for Admin verification."""
    form = await request.form()
    jenis = str(form.get("jenis") or "STR").strip().upper()
    id_dokter = str(form.get("id_dokter") or "").strip()
    upload = form.get("file")

    if jenis not in ("STR", "SIP"):
        return JSONResponse({"error": "Jenis dokumen harus STR atau SIP."}, status_code=400)
    if upload is None or not hasattr(upload, "read"):
        return JSONResponse({"error": "Berkas dokumen wajib dipilih."}, status_code=400)

    content = await upload.read()
    if len(content) > MAX_STR_SIP_BYTES:
        return JSONResponse({"error": "Ukuran berkas STR/SIP maksimal 10 MB (FR-01.5)."}, status_code=400)

    clean, mal_msg = scan_malware_bytes(content)
    if not clean:
        return JSONResponse({"error": mal_msg}, status_code=400)

    mime = (upload.content_type or "application/pdf").lower()
    if mime not in ALLOWED_DOC_MIME:
        return JSONResponse({"error": "Format berkas STR/SIP harus PDF, JPEG, atau PNG."}, status_code=400)

    with get_db() as db:
        akun = get_current_account(request, db)
        target_id = id_dokter or (akun.id_akun if akun and akun.peran == "dokter" else "")
        dok = db.execute(select(Dokter).where(Dokter.id_akun == target_id)).scalar_one_or_none()
        if not dok:
            return JSONResponse({"error": "Akun dokter tidak ditemukan."}, status_code=404)

        ext = ALLOWED_DOC_MIME[mime]
        doc_dir = UPLOAD_DIR / "doctor_docs" / dok.id_akun
        doc_dir.mkdir(parents=True, exist_ok=True)
        fname = getattr(upload, "filename", f"{jenis}{ext}") or f"{jenis}{ext}"
        dest = doc_dir / f"{jenis}_{uuid.uuid4().hex[:8]}{ext}"
        dest.write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()

        doc_row = DokumenDokter(
            id_dokter=dok.id_akun,
            jenis=jenis,
            nama_file=fname[:255],
            jenis_mime=mime,
            lokasi_file=str(dest),
            hash_sha256=digest,
            waktu_unggah=datetime.utcnow(),
        )
        db.add(doc_row)
        db.flush()
        write_audit_log(
            db,
            dok.id_akun,
            "ubah",
            f"dokumen_dokter:{doc_row.id_dokumen}",
            get_client_ip(request),
            None,
            f"jenis={jenis},sha256={digest[:12]}",
        )
        db.commit()
        return JSONResponse(
            {
                "message": f"Dokumen {jenis} berhasil diunggah & terverifikasi SHA-256.",
                "id_dokumen": doc_row.id_dokumen,
                "hash_sha256": digest,
            },
            status_code=201,
        )


async def download_doctor_document(request: Request):
    doc_id = int(request.path_params["id_dokumen"])
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin", "dokter"])
        if err:
            return err

        doc = db.execute(select(DokumenDokter).where(DokumenDokter.id_dokumen == doc_id)).scalar_one_or_none()
        if not doc:
            return JSONResponse({"error": "Dokumen tidak ditemukan."}, status_code=404)
        if akun.peran == "dokter" and doc.id_dokter != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        p = Path(doc.lokasi_file)
        if not p.exists():
            return JSONResponse({"error": "File tidak ditemukan di penyimpanan."}, status_code=404)
        return FileResponse(p, media_type=doc.jenis_mime, filename=doc.nama_file)


async def logout(request: Request) -> JSONResponse:
    with get_db() as db:
        akun = get_current_account(request, db)
        if akun:
            write_audit_log(
                db,
                pelaku_id=akun.id_akun,
                aksi="masuk",
                objek=f"akun:{akun.id_akun}",
                alamat_jaringan=get_client_ip(request),
                nilai_sesudah="logout",
            )
            db.commit()
    resp = JSONResponse({"message": "Logout berhasil."})
    clear_session_cookie(resp)
    return resp


async def me(request: Request) -> JSONResponse:
    with get_db() as db:
        akun = get_current_account(request, db)
        if not akun:
            return JSONResponse({"authenticated": False, "user": None}, status_code=401)
        resp = JSONResponse({"authenticated": True, "user": serialize_account(db, akun)})
        # Sliding 30-min inactivity refresh (FR-01.7)
        set_session_cookie(resp, akun)
        return resp


routes = [
    Route("/api/auth/otp/request", request_otp, methods=["POST"]),
    Route("/api/auth/otp/verify", verify_otp_endpoint, methods=["POST"]),
    Route("/api/auth/login", login, methods=["POST"]),
    Route("/api/auth/register", register, methods=["POST"]),
    Route("/api/auth/reset-password", reset_password, methods=["POST"]),
    Route("/api/auth/doctor-documents", upload_doctor_document, methods=["POST"]),
    Route("/api/auth/doctor-documents/{id_dokumen:int}", download_doctor_document, methods=["GET"]),
    Route("/api/auth/logout", logout, methods=["POST"]),
    Route("/api/auth/me", me, methods=["GET"]),
]
