"""Doctors, Schedules (UC02), Multimedia Consultations (UC03/UC04), Close w/ RME & Multi-Item Rx (UC05/UC06),
Allergy & Prohibited Drug Checks, Lab Recommendations (FR-08.2), Moderation Reports (FR-03.12), Reviews."""
from __future__ import annotations

import hashlib
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from backend.config import MAX_UPLOAD_SIZE_BYTES, UPLOAD_DIR
from backend.database import get_db
from backend.models import (
    Akun,
    Dokter,
    EntriRME,
    ItemResep,
    JadwalDokter,
    Konsultasi,
    LaporanModerasi,
    LayananHomecare,
    Media,
    Pasien,
    Pembayaran,
    Pesan,
    Resep,
    SesiPanggilan,
    Ulasan,
)
from backend.pdf_utils import scan_malware_bytes, validate_pdf_bytes
from backend.schemas import (
    BookConsultationRequest,
    CallSessionRequest,
    CloseConsultationRequest,
    ModerationReportRequest,
    RecommendLabRequest,
    ReviewConsultationRequest,
    SendMessageRequest,
    SlotCreateRequest,
)
from backend.security import (
    get_client_ip,
    require_auth,
    write_audit_log,
    write_notification,
)
from backend.sys_config import get_config_map, get_prohibited_drugs

ALLOWED_MEDIA_MIME = {
    "image/jpeg": ("gambar", ".jpg", "image/jpeg", 10 * 1024 * 1024),
    "image/png": ("gambar", ".png", "image/png", 10 * 1024 * 1024),
    "image/heic": ("gambar", ".heic", "image/heic", 10 * 1024 * 1024),
    "audio/aac": ("audio", ".aac", "audio/aac", 5 * 1024 * 1024),
    "audio/opus": ("audio", ".opus", "audio/opus", 5 * 1024 * 1024),
    # Browser MediaRecorder outputs normalized cleanly to DB-valid audio MIME
    "audio/webm": ("audio", ".webm", "audio/opus", 5 * 1024 * 1024),
    "audio/ogg": ("audio", ".ogg", "audio/opus", 5 * 1024 * 1024),
    "audio/mp4": ("audio", ".m4a", "audio/aac", 5 * 1024 * 1024),
    "audio/mpeg": ("audio", ".mp3", "audio/aac", 5 * 1024 * 1024),
    "audio/wav": ("audio", ".wav", "audio/aac", 5 * 1024 * 1024),
    "application/pdf": ("dokumen", ".pdf", "application/pdf", MAX_UPLOAD_SIZE_BYTES),
}

EMERGENCY_KEYWORDS = [
    "nyeri dada",
    "sesak napas berat",
    "pingsan",
    "tidak sadar",
    "kejang",
    "pendarahan hebat",
    "bunuh diri",
]

# Cross-reactivity dictionary for FR-06.3 allergy warning
ALLERGY_CLASS_MAP = {
    "penisilin": ["penisilin", "penicillin", "amoxicillin", "amoksisilin", "ampicillin", "ampisilin", "co-amoxiclav"],
    "sulfa": ["sulfa", "sulfamethoxazole", "cotrimoxazole", "kotrimoksazol", "sulfadiazine"],
    "nsaid": ["ibuprofen", "asam mefenamat", "diclofenac", "ketorolac", "aspirin", "naproxen"],
    "aspirin": ["aspirin", "asam asetilsalisilat"],
    "paracetamol": ["paracetamol", "parasetamol", "acetaminophen"],
}


def _has_emergency(text: str) -> bool:
    low = (text or "").lower()
    return any(kw in low for kw in EMERGENCY_KEYWORDS)


def _check_allergy_conflicts(patient_allergy_text: str, drug_names: list[str]) -> list[str]:
    if not patient_allergy_text:
        return []
    low_allergy = patient_allergy_text.lower()
    if "tidak ada" in low_allergy and len(low_allergy) < 30:
        return []
    tokens = [t.strip() for t in low_allergy.replace(";", ",").split(",") if len(t.strip()) >= 3]
    warnings: list[str] = []
    for drug in drug_names:
        low_drug = drug.lower()
        for tok in tokens:
            related = ALLERGY_CLASS_MAP.get(tok, [tok])
            if any(rel in low_drug for rel in related):
                warnings.append(f"Peringatan Alergi: '{drug}' berpotensi memicu alergi '{tok.title()}' pada pasien.")
                break
    return warnings


async def list_doctors(request: Request) -> JSONResponse:
    """List verified approved doctors with search, specialty, price range (min/max tarif), rating & online filters (FR-02.2)."""
    q_text = (request.query_params.get("q") or "").strip().lower()
    spec_filter = (request.query_params.get("spesialisasi") or "").strip().lower()
    only_available = request.query_params.get("online", "false").lower() == "true"
    min_tarif_raw = request.query_params.get("min_tarif")
    max_tarif_raw = request.query_params.get("max_tarif")
    min_rating_raw = request.query_params.get("min_rating")

    min_tarif = float(min_tarif_raw) if min_tarif_raw and min_tarif_raw.replace(".", "", 1).isdigit() else None
    max_tarif = float(max_tarif_raw) if max_tarif_raw and max_tarif_raw.replace(".", "", 1).isdigit() else None
    min_rating = float(min_rating_raw) if min_rating_raw and min_rating_raw.replace(".", "", 1).isdigit() else None

    with get_db() as db:
        _, err = require_auth(request, db)
        if err:
            return err

        rows = db.execute(
            select(Dokter, Akun)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
            .where(Dokter.status_verifikasi == "disetujui", Akun.status_akun == "aktif")
            .order_by(Dokter.tarif.asc())
        ).all()

        used_slot_ids = select(Konsultasi.id_slot)
        result = []
        for dok, akun in rows:
            slots = db.execute(
                select(JadwalDokter)
                .where(
                    JadwalDokter.id_dokter == dok.id_akun,
                    JadwalDokter.status == "tersedia",
                    JadwalDokter.id_slot.not_in(used_slot_ids),
                )
                .order_by(JadwalDokter.waktu_mulai.asc())
                .limit(8)
            ).scalars().all()

            avg_rating, review_count = db.execute(
                select(func.avg(Ulasan.peringkat), func.count(Ulasan.id_ulasan))
                .join(Konsultasi, Konsultasi.id_konsultasi == Ulasan.id_konsultasi)
                .where(Konsultasi.id_dokter == dok.id_akun)
            ).one()

            rating_val = round(float(avg_rating), 1) if avg_rating else 4.9
            tarif_val = float(dok.tarif)
            is_online = len(slots) > 0

            if only_available and not is_online:
                continue
            if min_tarif is not None and tarif_val < min_tarif:
                continue
            if max_tarif is not None and tarif_val > max_tarif:
                continue
            if min_rating is not None and rating_val < min_rating:
                continue
            if spec_filter and spec_filter != "all" and spec_filter not in dok.spesialisasi.lower():
                continue
            if q_text and q_text not in akun.nama.lower() and q_text not in dok.spesialisasi.lower():
                continue

            result.append(
                {
                    "id_dokter": dok.id_akun,
                    "nama": akun.nama,
                    "spesialisasi": dok.spesialisasi,
                    "nomor_str": dok.nomor_str,
                    "nomor_sip": dok.nomor_sip,
                    "status_verifikasi": dok.status_verifikasi,
                    "tarif": tarif_val,
                    "online": is_online,
                    "rating": rating_val,
                    "review_count": int(review_count or 0),
                    "slots": [
                        {
                            "id_slot": s.id_slot,
                            "waktu_mulai": s.waktu_mulai.strftime("%Y-%m-%d %H:%M"),
                            "label": s.waktu_mulai.strftime("%d %b • %H:%M"),
                            "durasi": s.durasi,
                            "status": s.status,
                        }
                        for s in slots
                    ],
                }
            )

        return JSONResponse({"doctors": result})


async def doctor_slots_list(request: Request) -> JSONResponse:
    """Doctor views own schedule slots (UC02)."""
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err

        slots = db.execute(
            select(JadwalDokter)
            .where(JadwalDokter.id_dokter == akun.id_akun)
            .order_by(desc(JadwalDokter.waktu_mulai))
            .limit(40)
        ).scalars().all()
        return JSONResponse(
            {
                "slots": [
                    {
                        "id_slot": s.id_slot,
                        "waktu_mulai": s.waktu_mulai.strftime("%Y-%m-%d %H:%M"),
                        "durasi": s.durasi,
                        "status": s.status,
                    }
                    for s in slots
                ]
            }
        )


async def doctor_slot_create(request: Request) -> JSONResponse:
    """Doctor adds a new 15-min-multiple schedule slot (UC02)."""
    try:
        data = SlotCreateRequest(**(await request.json()))
        dt = datetime.fromisoformat(data.waktu_mulai)
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Slot jadwal tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err
        try:
            slot = JadwalDokter(
                id_dokter=akun.id_akun,
                waktu_mulai=dt,
                durasi=data.durasi,
                status="tersedia",
            )
            db.add(slot)
            db.flush()
            write_audit_log(
                db, akun.id_akun, "ubah", f"jadwal_dokter:{slot.id_slot}", get_client_ip(request), None, f"slot={dt.isoformat()}"
            )
            db.commit()
        except IntegrityError:
            db.rollback()
            return JSONResponse({"error": "Slot pada jam tersebut sudah ada."}, status_code=409)

        return JSONResponse(
            {
                "message": "Slot jadwal berhasil ditambahkan.",
                "slot": {
                    "id_slot": slot.id_slot,
                    "waktu_mulai": slot.waktu_mulai.strftime("%Y-%m-%d %H:%M"),
                    "durasi": slot.durasi,
                    "status": slot.status,
                },
            },
            status_code=201,
        )


async def doctor_slot_toggle(request: Request) -> JSONResponse:
    """Doctor toggles an unbooked slot between tersedia and nonaktif."""
    slot_id = request.path_params["id_slot"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err

        slot = db.execute(
            select(JadwalDokter).where(
                JadwalDokter.id_slot == slot_id, JadwalDokter.id_dokter == akun.id_akun
            )
        ).scalar_one_or_none()
        if not slot:
            return JSONResponse({"error": "Slot tidak ditemukan."}, status_code=404)
        if slot.status == "terpesan":
            return JSONResponse({"error": "Slot yang sudah terpesan tidak dapat dinonaktifkan."}, status_code=409)

        slot.status = "nonaktif" if slot.status == "tersedia" else "tersedia"
        db.commit()
        return JSONResponse({"message": "Status slot diperbarui.", "status": slot.status})


async def book_consultation(request: Request) -> JSONResponse:
    """Book a consultation + complete payment atomically (UC02 + UC09)."""
    raw_body = await request.json()
    try:
        data = BookConsultationRequest(**raw_body)
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data booking konsultasi tidak valid.", "details": str(exc)}, status_code=400)

    require_doctor_accept = bool(raw_body.get("require_doctor_accept", False))

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        dok_row = db.execute(
            select(Dokter, Akun)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
            .where(Dokter.id_akun == data.id_dokter, Dokter.status_verifikasi == "disetujui")
        ).one_or_none()
        if not dok_row:
            return JSONResponse({"error": "Dokter tidak ditemukan atau belum terverifikasi."}, status_code=404)
        dok, dok_akun = dok_row

        used_slot_ids = select(Konsultasi.id_slot)
        slot = None
        if data.id_slot:
            slot = db.execute(
                select(JadwalDokter).where(
                    JadwalDokter.id_slot == data.id_slot,
                    JadwalDokter.id_dokter == dok.id_akun,
                    JadwalDokter.status == "tersedia",
                    JadwalDokter.id_slot.not_in(used_slot_ids),
                )
            ).scalar_one_or_none()
            if not slot:
                return JSONResponse({"error": "Slot jadwal sudah terpesan atau tidak tersedia."}, status_code=409)
        else:
            slot = db.execute(
                select(JadwalDokter)
                .where(
                    JadwalDokter.id_dokter == dok.id_akun,
                    JadwalDokter.status == "tersedia",
                    JadwalDokter.id_slot.not_in(used_slot_ids),
                )
                .order_by(JadwalDokter.waktu_mulai.asc())
            ).scalars().first()
            if not slot:
                now_slot = datetime.utcnow().replace(second=0, microsecond=0) + timedelta(minutes=1)
                while db.execute(
                    select(JadwalDokter).where(
                        JadwalDokter.id_dokter == dok.id_akun,
                        JadwalDokter.waktu_mulai == now_slot,
                    )
                ).scalar_one_or_none():
                    now_slot += timedelta(minutes=15)
                slot = JadwalDokter(
                    id_dokter=dok.id_akun, waktu_mulai=now_slot, durasi=30, status="tersedia"
                )
                db.add(slot)
                db.flush()

        cfg = get_config_map(db)
        follow_up_days = int(cfg.get("batas_tindak_lanjut_hari", 7))

        now = datetime.utcnow()
        slot.status = "terpesan"
        initial_status = "menunggu_dokter" if require_doctor_accept else "berlangsung"

        kons = Konsultasi(
            id_pasien=akun.id_akun,
            id_dokter=dok.id_akun,
            id_slot=slot.id_slot,
            jenis=data.jenis,
            status=initial_status,
            waktu_mulai=now,
            biaya=dok.tarif,
            batas_tindak_lanjut=follow_up_days,
        )
        db.add(kons)
        db.flush()

        pay_ref = f"PAY-KONS-{uuid.uuid4().hex[:8].upper()}"
        pay = Pembayaran(
            id_pasien=akun.id_akun,
            jenis_referensi="konsultasi",
            id_konsultasi=kons.id_konsultasi,
            jumlah=dok.tarif,
            status="berhasil",
            referensi_penyedia=pay_ref,
            batas_waktu=now + timedelta(minutes=15),
            waktu_bayar=now,
        )
        db.add(pay)

        db.add(
            Pesan(
                id_konsultasi=kons.id_konsultasi,
                id_pengirim=dok.id_akun,
                tipe="teks",
                isi=f"Halo {akun.nama}, saya {dok_akun.nama} ({dok.spesialisasi}). Ada keluhan kesehatan apa yang bisa saya bantu hari ini?",
                status_kirim="terkirim",
                waktu=now,
            )
        )

        write_notification(
            db,
            akun.id_akun,
            "pembayaran",
            f"Pembayaran konsultasi {pay_ref} berhasil via {data.metode_bayar}.",
        )
        write_notification(
            db,
            dok.id_akun,
            "konsultasi",
            f"Permintaan konsultasi {data.jenis} baru masuk. Tanggapi dalam 5 menit.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"konsultasi:{kons.id_konsultasi}",
            get_client_ip(request),
            None,
            f"booking jenis={data.jenis} status={initial_status} bayar={pay_ref}",
        )
        db.commit()

        return JSONResponse(
            {
                "message": (
                    f"Pembayaran berhasil! Menunggu konfirmasi {dok_akun.nama} (maks. 5 menit)."
                    if initial_status == "menunggu_dokter"
                    else f"Pembayaran berhasil! Ruang konsultasi dengan {dok_akun.nama} telah dibuka."
                ),
                "consultation_id": kons.id_konsultasi,
                "status": initial_status,
                "payment_ref": pay_ref,
            },
            status_code=201,
        )


async def accept_consultation(request: Request) -> JSONResponse:
    """UC02 / FR-02.6: Doctor accepts pending consultation (menunggu_dokter -> berlangsung)."""
    kons_id = request.path_params["id_konsultasi"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err
        kons = db.execute(
            select(Konsultasi).where(
                Konsultasi.id_konsultasi == kons_id, Konsultasi.id_dokter == akun.id_akun
            )
        ).scalar_one_or_none()
        if not kons:
            return JSONResponse({"error": "Konsultasi tidak ditemukan."}, status_code=404)
        if kons.status != "menunggu_dokter":
            return JSONResponse({"error": f"Konsultasi berstatus '{kons.status}', tidak dapat diterima ulang."}, status_code=409)

        kons.status = "berlangsung"
        write_notification(
            db, kons.id_pasien, "konsultasi", f"{akun.nama} telah menerima permintaan konsultasi Anda. Ruang chat aktif!"
        )
        write_audit_log(
            db, akun.id_akun, "ubah", f"konsultasi:{kons.id_konsultasi}", get_client_ip(request), "menunggu_dokter", "berlangsung"
        )
        db.commit()
        return JSONResponse({"message": "Konsultasi diterima dan aktif.", "status": "berlangsung"})


async def cancel_consultation(request: Request) -> JSONResponse:
    """UC02 / FR-02.6 / FR-09.6: Cancel consultation (doctor decline / 5-min timeout) + automatic 100% refund."""
    kons_id = request.path_params["id_konsultasi"]
    body = await request.json() if await request.body() else {}
    alasan = str(body.get("alasan") or "Dibatalkan sebelum sesi dimulai (refund 100%)").strip()

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter", "pasien", "admin"])
        if err:
            return err
        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons or not _authorize_consultation_access(db, akun, kons):
            return JSONResponse({"error": "Konsultasi tidak ditemukan atau akses ditolak."}, status_code=404)
        if kons.status not in ("menunggu_pembayaran", "menunggu_dokter"):
            return JSONResponse({"error": "Hanya konsultasi yang belum berlangsung yang dapat dibatalkan."}, status_code=409)

        old_status = kons.status
        kons.status = "dibatalkan"
        kons.waktu_selesai = datetime.utcnow()

        # Mark cancelled consultation's slot nonaktif (preserving UNIQUE konsultasi.id_slot integrity)
        slot = db.execute(select(JadwalDokter).where(JadwalDokter.id_slot == kons.id_slot)).scalar_one_or_none()
        if slot and slot.status == "terpesan":
            slot.status = "nonaktif"

        # Automatic 100% refund (FR-09.6)
        refunded = False
        pay = db.execute(select(Pembayaran).where(Pembayaran.id_konsultasi == kons.id_konsultasi)).scalar_one_or_none()
        if pay and pay.status == "berhasil":
            pay.status = "dikembalikan"
            refunded = True

        write_notification(
            db,
            kons.id_pasien,
            "pembayaran",
            "Konsultasi dibatalkan sebelum dimulai. Pengembalian dana 100% telah diproses otomatis.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"konsultasi:{kons.id_konsultasi}",
            get_client_ip(request),
            old_status,
            f"dibatalkan,refund={refunded},alasan={alasan[:80]}",
        )
        db.commit()
        return JSONResponse({"message": "Konsultasi dibatalkan & dana dikembalikan 100%.", "refunded": refunded})


async def list_consultations(request: Request) -> JSONResponse:
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        q = (
            select(Konsultasi, Dokter, Akun)
            .join(Dokter, Dokter.id_akun == Konsultasi.id_dokter)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
        )
        if akun.peran == "pasien":
            q = q.where(Konsultasi.id_pasien == akun.id_akun)
        elif akun.peran == "dokter":
            q = q.where(Konsultasi.id_dokter == akun.id_akun)
        elif akun.peran != "admin":
            return JSONResponse({"error": "Mitra tidak memiliki akses ke daftar konsultasi."}, status_code=403)

        rows = db.execute(q.order_by(desc(Konsultasi.waktu_mulai)).limit(50)).all()
        patient_ids = {k.id_pasien for k, _, _ in rows}
        patient_names = {
            a.id_akun: a.nama
            for a in db.execute(select(Akun).where(Akun.id_akun.in_(patient_ids))).scalars().all()
        } if patient_ids else {}

        items = []
        for kons, dok, dok_akun in rows:
            has_rme = db.execute(
                select(EntriRME.id_entri).where(EntriRME.id_konsultasi == kons.id_konsultasi)
            ).scalar_one_or_none()
            items.append(
                {
                    "id_konsultasi": kons.id_konsultasi,
                    "id_pasien": kons.id_pasien,
                    "nama_pasien": patient_names.get(kons.id_pasien, "Pasien"),
                    "id_dokter": kons.id_dokter,
                    "nama_dokter": dok_akun.nama,
                    "spesialisasi": dok.spesialisasi,
                    "jenis": kons.jenis,
                    "status": kons.status,
                    "waktu_mulai": kons.waktu_mulai.strftime("%Y-%m-%d %H:%M"),
                    "waktu_selesai": kons.waktu_selesai.strftime("%Y-%m-%d %H:%M") if kons.waktu_selesai else None,
                    "biaya": float(kons.biaya),
                    "batas_tindak_lanjut": kons.batas_tindak_lanjut,
                    "has_rme": bool(has_rme),
                }
            )
        return JSONResponse({"consultations": items})


def _authorize_consultation_access(db, akun: Akun, kons: Konsultasi) -> bool:
    if akun.peran == "pasien" and kons.id_pasien == akun.id_akun:
        return True
    if akun.peran == "dokter" and kons.id_dokter == akun.id_akun:
        return True
    if akun.peran == "admin":
        return True
    return False


def _can_send_followup(kons: Konsultasi) -> tuple[bool, datetime | None]:
    if kons.status in ("berlangsung", "menunggu_dokter"):
        return True, None
    if kons.status == "selesai" and kons.waktu_selesai:
        until = kons.waktu_selesai + timedelta(days=kons.batas_tindak_lanjut or 7)
        return datetime.utcnow() <= until, until
    return False, None


async def get_consultation_detail(request: Request) -> JSONResponse:
    kons_id = request.path_params["id_konsultasi"]
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons:
            return JSONResponse({"error": "Konsultasi tidak ditemukan."}, status_code=404)
        if not _authorize_consultation_access(db, akun, kons):
            return JSONResponse({"error": "Anda tidak berhak mengakses ruang konsultasi ini."}, status_code=403)

        dok = db.execute(select(Dokter).where(Dokter.id_akun == kons.id_dokter)).scalar_one()
        dok_akun = db.execute(select(Akun).where(Akun.id_akun == kons.id_dokter)).scalar_one()
        pas_akun = db.execute(select(Akun).where(Akun.id_akun == kons.id_pasien)).scalar_one()
        pas = db.execute(select(Pasien).where(Pasien.id_akun == kons.id_pasien)).scalar_one_or_none()

        msgs = db.execute(
            select(Pesan, Akun.nama, Akun.peran, Media)
            .join(Akun, Akun.id_akun == Pesan.id_pengirim)
            .outerjoin(Media, Media.id_media == Pesan.id_media)
            .where(Pesan.id_konsultasi == kons_id)
            .order_by(Pesan.waktu.asc())
        ).all()

        calls = db.execute(
            select(SesiPanggilan)
            .where(SesiPanggilan.id_konsultasi == kons_id)
            .order_by(SesiPanggilan.waktu_mulai.desc())
        ).scalars().all()

        can_chat, follow_until = _can_send_followup(kons)
        cfg = get_config_map(db)

        return JSONResponse(
            {
                "consultation": {
                    "id_konsultasi": kons.id_konsultasi,
                    "jenis": kons.jenis,
                    "status": kons.status,
                    "waktu_mulai": kons.waktu_mulai.strftime("%Y-%m-%d %H:%M"),
                    "waktu_selesai": kons.waktu_selesai.strftime("%Y-%m-%d %H:%M") if kons.waktu_selesai else None,
                    "biaya": float(kons.biaya),
                    "batas_tindak_lanjut": kons.batas_tindak_lanjut,
                    "can_follow_up": can_chat,
                    "follow_up_until": follow_until.strftime("%Y-%m-%d %H:%M") if follow_until else None,
                    "durasi_paket_menit": int(cfg.get("durasi_konsultasi_menit", 30)),
                    "prohibited_drugs": get_prohibited_drugs(db),
                    "pasien": {
                        "id_akun": pas_akun.id_akun,
                        "nama": pas_akun.nama,
                        "alergi": pas.alergi if pas else "Tidak ada data alergi",
                    },
                    "dokter": {
                        "id_akun": dok_akun.id_akun,
                        "nama": dok_akun.nama,
                        "spesialisasi": dok.spesialisasi,
                        "nomor_str": dok.nomor_str,
                        "nomor_sip": dok.nomor_sip,
                    },
                    "messages": [
                        {
                            "id_pesan": m.id_pesan,
                            "id_pengirim": m.id_pengirim,
                            "nama_pengirim": peng_nama,
                            "peran_pengirim": peng_peran,
                            "tipe": m.tipe,
                            "isi": m.isi,
                            "status_kirim": m.status_kirim,
                            "waktu": m.waktu.strftime("%H:%M"),
                            "media": (
                                {
                                    "id_media": med.id_media,
                                    "jenis_mime": med.jenis_mime,
                                    "ukuran": med.ukuran,
                                    "hash": med.hash,
                                    "url": f"/api/media/{med.id_media}",
                                }
                                if med
                                else None
                            ),
                        }
                        for m, peng_nama, peng_peran, med in msgs
                    ],
                    "call_sessions": [
                        {
                            "id_sesi": c.id_sesi,
                            "mode": c.mode,
                            "durasi": c.durasi,
                            "resolusi": c.resolusi,
                            "laju_bingkai": float(c.laju_bingkai) if c.laju_bingkai else None,
                            "direkam": c.direkam,
                            "waktu_mulai": c.waktu_mulai.strftime("%Y-%m-%d %H:%M"),
                        }
                        for c in calls
                    ],
                }
            }
        )


async def send_message(request: Request) -> JSONResponse:
    kons_id = request.path_params["id_konsultasi"]
    try:
        data = SendMessageRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Pesan tidak valid (maks. 2.000 karakter).", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "dokter"])
        if err:
            return err

        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons or not _authorize_consultation_access(db, akun, kons):
            return JSONResponse({"error": "Konsultasi tidak ditemukan atau akses ditolak."}, status_code=404)

        can_chat, _ = _can_send_followup(kons)
        if not can_chat:
            return JSONResponse(
                {"error": "Sesi konsultasi telah ditutup dan masa tindak lanjut (7 hari) sudah berakhir."},
                status_code=409,
            )

        now = datetime.utcnow()
        prefix = "[Tindak Lanjut] " if kons.status == "selesai" else ""
        msg = Pesan(
            id_konsultasi=kons_id,
            id_pengirim=akun.id_akun,
            tipe="teks",
            isi=f"{prefix}{data.isi.strip()}"[:2000],
            status_kirim="terkirim",
            waktu=now,
        )
        db.add(msg)

        emergency_warning = _has_emergency(data.isi)
        db.commit()

        return JSONResponse(
            {
                "message": "Pesan terkirim.",
                "emergency_detected": emergency_warning,
                "is_follow_up": kons.status == "selesai",
                "pesan": {
                    "id_pesan": msg.id_pesan,
                    "id_pengirim": akun.id_akun,
                    "nama_pengirim": akun.nama,
                    "peran_pengirim": akun.peran,
                    "tipe": msg.tipe,
                    "isi": msg.isi,
                    "waktu": msg.waktu.strftime("%H:%M"),
                    "media": None,
                },
            },
            status_code=201,
        )


async def recommend_lab_in_chat(request: Request) -> JSONResponse:
    """FR-08.2 / UC08 Step 1-2: Doctor recommends a lab examination inside the chat room."""
    kons_id = request.path_params["id_konsultasi"]
    try:
        data = RecommendLabRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Rekomendasi lab tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err
        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons or kons.id_dokter != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)
        svc = db.execute(select(LayananHomecare).where(LayananHomecare.id_layanan == data.id_layanan)).scalar_one_or_none()
        if not svc:
            return JSONResponse({"error": "Layanan lab tidak ditemukan."}, status_code=404)

        note_part = f" Catatan: {data.catatan.strip()}" if data.catatan else ""
        isi = f"[REKOMENDASI_LAB:{svc.id_layanan}|{svc.nama_layanan}|{int(svc.harga)}] Dokter merekomendasikan pemeriksaan laboratorium: {svc.nama_layanan}.{note_part}"
        msg = Pesan(
            id_konsultasi=kons_id,
            id_pengirim=akun.id_akun,
            tipe="teks",
            isi=isi[:2000],
            status_kirim="terkirim",
            waktu=datetime.utcnow(),
        )
        db.add(msg)
        write_notification(
            db, kons.id_pasien, "lab", "Dokter mengirimkan rekomendasi pemeriksaan laboratorium di ruang chat Anda."
        )
        db.commit()
        return JSONResponse({"message": "Rekomendasi pemeriksaan lab dikirim ke ruang chat.", "id_pesan": msg.id_pesan}, status_code=201)


async def request_highres_photo(request: Request) -> JSONResponse:
    """FR-04.7 / UC04 Step 6: Doctor requests full-resolution symptom photo during video call."""
    kons_id = request.path_params["id_konsultasi"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err
        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons or kons.id_dokter != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        msg = Pesan(
            id_konsultasi=kons_id,
            id_pengirim=akun.id_akun,
            tipe="teks",
            isi="[MINTA_FOTO_HD] Dokter meminta Anda mengirimkan foto gejala resolusi penuh (tanpa kompresi, sisi >= 640 px) untuk akurasi pemeriksaan.",
            status_kirim="terkirim",
            waktu=datetime.utcnow(),
        )
        db.add(msg)
        db.commit()
        return JSONResponse({"message": "Permintaan foto resolusi penuh dikirim ke Pasien."})


async def upload_consultation_media(request: Request) -> JSONResponse:
    """Upload symptom photo, voice note, or PDF attachment (UC03, IO-01/IO-03, malware scan, SHA-256 verified)."""
    kons_id = request.path_params["id_konsultasi"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "dokter"])
        if err:
            return err

        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons or not _authorize_consultation_access(db, akun, kons):
            return JSONResponse({"error": "Konsultasi tidak ditemukan atau akses ditolak."}, status_code=404)

        form = await request.form()
        upload = form.get("file")
        caption = str(form.get("caption") or "").strip()
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"error": "Berkas multimedia wajib dilampirkan."}, status_code=400)

        content = await upload.read()
        raw_mime = (upload.content_type or "image/jpeg").split(";")[0].strip().lower()
        if raw_mime not in ALLOWED_MEDIA_MIME:
            return JSONResponse(
                {
                    "error": f"Format file '{raw_mime}' tidak didukung. Gunakan JPEG, PNG, HEIC, AAC, OPUS (Voice Note), atau PDF.",
                },
                status_code=400,
            )

        msg_tipe, ext, db_mime, max_allowed = ALLOWED_MEDIA_MIME[raw_mime]
        cfg = get_config_map(db)
        if msg_tipe == "dokumen":
            max_allowed = int(cfg.get("maks_upload_mb", 20)) * 1024 * 1024
        if len(content) > max_allowed:
            return JSONResponse(
                {"error": f"Ukuran berkas {msg_tipe} melebihi batas {max_allowed // (1024*1024)} MB."},
                status_code=400,
            )

        # FR-03.9 / SEC-07 / Algo-001: Malware & header check
        if msg_tipe == "dokumen":
            ok, mal_msg = validate_pdf_bytes(content)
        else:
            ok, mal_msg = scan_malware_bytes(content)
        if not ok:
            write_audit_log(
                db,
                akun.id_akun,
                "akses",
                f"security_malware_block:{kons_id}",
                get_client_ip(request),
                None,
                mal_msg,
            )
            db.commit()
            return JSONResponse({"error": mal_msg}, status_code=400)

        sha256_hex = hashlib.sha256(content).hexdigest()
        media_id = str(uuid.uuid4())
        dest_dir = UPLOAD_DIR / "consultations" / kons_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / f"{media_id}{ext}"
        dest_path.write_bytes(content)

        now = datetime.utcnow()
        med = Media(
            id_media=media_id,
            id_konsultasi=kons_id,
            jenis_mime=db_mime,
            ukuran=len(content),
            lokasi_penyimpanan=str(dest_path),
            hash=sha256_hex,
            waktu_unggah=now,
        )
        db.add(med)
        db.flush()

        file_label = getattr(upload, "filename", f"lampiran{ext}")
        pesan = Pesan(
            id_konsultasi=kons_id,
            id_pengirim=akun.id_akun,
            tipe=msg_tipe,
            isi=caption or f"Lampiran {msg_tipe}: {file_label} ({max(1, len(content) // 1024)} KB • SHA-256 terverifikasi)",
            id_media=med.id_media,
            status_kirim="terkirim",
            waktu=now,
        )
        db.add(pesan)
        write_audit_log(
            db, akun.id_akun, "ubah", f"media:{med.id_media}", get_client_ip(request), None, f"mime={db_mime},sha256={sha256_hex[:12]}"
        )
        db.commit()

        return JSONResponse(
            {
                "message": "Berkas multimedia terunggah tanpa kompresi destruktif & terverifikasi SHA-256.",
                "media": {
                    "id_media": med.id_media,
                    "jenis_mime": med.jenis_mime,
                    "ukuran": med.ukuran,
                    "hash": med.hash,
                    "url": f"/api/media/{med.id_media}",
                },
            },
            status_code=201,
        )


async def download_media(request: Request):
    media_id = request.path_params["id_media"]
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        med = db.execute(select(Media).where(Media.id_media == media_id)).scalar_one_or_none()
        if not med:
            return JSONResponse({"error": "Media tidak ditemukan."}, status_code=404)
        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == med.id_konsultasi)).scalar_one()
        if not _authorize_consultation_access(db, akun, kons):
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        path = Path(med.lokasi_penyimpanan)
        if not path.exists():
            return JSONResponse({"error": "File tidak tersedia di penyimpanan."}, status_code=404)

        # REL-04 / NFR-36: Verify SHA-256 integrity on read
        file_bytes = path.read_bytes()
        actual_hash = hashlib.sha256(file_bytes).hexdigest()
        if actual_hash != med.hash:
            write_audit_log(
                db,
                akun.id_akun,
                "akses",
                f"integrity_mismatch:media:{med.id_media}",
                get_client_ip(request),
                med.hash,
                actual_hash,
            )
            db.commit()
            return JSONResponse({"error": "Insiden integritas media terdeteksi (hash SHA-256 tidak cocok)."}, status_code=500)

        return FileResponse(path, media_type=med.jenis_mime)


async def log_call_session(request: Request) -> JSONResponse:
    """Log WebRTC video/audio call telemetry with adaptive bitrate & recording consent (UC04 / FR-04.8)."""
    kons_id = request.path_params["id_konsultasi"]
    try:
        data = CallSessionRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data sesi panggilan tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "dokter"])
        if err:
            return err

        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons or not _authorize_consultation_access(db, akun, kons):
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        sesi = SesiPanggilan(
            id_konsultasi=kons_id,
            mode=data.mode,
            waktu_mulai=datetime.utcnow(),
            durasi=data.durasi,
            resolusi=data.resolusi if data.mode == "video" else None,
            laju_bingkai=Decimal(str(data.laju_bingkai)) if (data.mode == "video" and data.laju_bingkai) else None,
            direkam=bool(data.direkam),
        )
        db.add(sesi)
        db.commit()
        return JSONResponse({"message": "Sesi panggilan WebRTC tercatat.", "id_sesi": sesi.id_sesi}, status_code=201)


async def close_consultation(request: Request) -> JSONResponse:
    """Close consultation, persist immutable RME entry + 1-20 item e-prescription w/ allergy & prohibited-drug checks (UC05/UC06)."""
    kons_id = request.path_params["id_konsultasi"]
    raw_body = await request.json()
    try:
        data = CloseConsultationRequest(**raw_body)
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Form RME tidak valid.", "details": str(exc)}, status_code=400)

    force_allergy_override = bool(raw_body.get("force_allergy_override", False))

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter", "pasien"])
        if err:
            return err

        kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == kons_id)).scalar_one_or_none()
        if not kons or not _authorize_consultation_access(db, akun, kons):
            return JSONResponse({"error": "Konsultasi tidak ditemukan atau akses ditolak."}, status_code=404)

        existing_rme = db.execute(
            select(EntriRME).where(EntriRME.id_konsultasi == kons_id)
        ).scalar_one_or_none()
        if existing_rme:
            return JSONResponse({"error": "RME untuk konsultasi ini sudah ditutup."}, status_code=409)

        # FR-06.1: Max 20 items per prescription
        if len(data.resep_items) > 20:
            return JSONResponse({"error": "Maksimal 20 item obat dalam satu resep elektronik (FR-06.1)."}, status_code=400)

        # FR-06.4: Block prohibited telemedicine drugs (Admin-configurable list)
        prohibited = get_prohibited_drugs(db)
        for item in data.resep_items:
            low_name = item.nama_obat.lower()
            for banned in prohibited:
                if banned.lower() in low_name:
                    return JSONResponse(
                        {
                            "error": f"Obat '{item.nama_obat}' termasuk golongan terlarang untuk resep telemedisin ({banned}) sesuai regulasi & konfigurasi Admin (FR-06.4).",
                            "prohibited_drug": banned,
                        },
                        status_code=400,
                    )

        # FR-06.3: Allergy conflict check against patient profile
        pas = db.execute(select(Pasien).where(Pasien.id_akun == kons.id_pasien)).scalar_one_or_none()
        allergy_warnings = _check_allergy_conflicts(
            pas.alergi if pas else "", [it.nama_obat for it in data.resep_items]
        )
        if allergy_warnings and not force_allergy_override:
            return JSONResponse(
                {
                    "error": "Terdeteksi konflik alergi pasien pada obat yang diresepkan (FR-06.3).",
                    "allergy_warnings": allergy_warnings,
                    "requires_allergy_confirm": True,
                },
                status_code=409,
            )

        cfg = get_config_map(db)
        rx_valid_days = int(cfg.get("masa_berlaku_resep_hari", 30))

        now = datetime.utcnow()
        kons.status = "selesai"
        kons.waktu_selesai = now

        rme = EntriRME(
            id_konsultasi=kons_id,
            keluhan_utama=data.keluhan_utama.strip(),
            anamnesis=data.anamnesis.strip(),
            hasil_pengamatan=(data.hasil_pengamatan or "").strip() or "Pemeriksaan jarak jauh selesai.",
            diagnosis_icd10=data.diagnosis_icd10.strip()[:10],
            rencana_tata_laksana=data.rencana_tata_laksana.strip(),
            versi=1,
            status_rme="ditutup",
            waktu_dibuat=now,
        )
        db.add(rme)
        db.flush()

        rx_id = None
        rx_code = None
        if data.resep_items:
            rx_code = f"HLDC-{uuid.uuid4().hex[:6].upper()}"
            resep = Resep(
                id_konsultasi=kons_id,
                sumber="elektronik",
                tanggal_terbit=date.today(),
                masa_berlaku=rx_valid_days,
                status="terbit",
                kode_verifikasi=rx_code,
            )
            db.add(resep)
            db.flush()
            rx_id = resep.id_resep
            for item in data.resep_items:
                db.add(
                    ItemResep(
                        id_resep=resep.id_resep,
                        nama_obat=item.nama_obat,
                        bentuk_sediaan=item.bentuk_sediaan,
                        kekuatan=item.kekuatan,
                        dosis=item.dosis,
                        aturan_pakai=item.aturan_pakai,
                        jumlah=item.jumlah,
                        durasi=item.durasi,
                    )
                )
            write_notification(
                db,
                kons.id_pasien,
                "resep",
                f"Resep elektronik ({rx_code}) telah terbit dan siap ditebus di Toko Kesehatan.",
            )

        write_notification(
            db,
            kons.id_pasien,
            "konsultasi",
            "Ringkasan konsultasi & RME Anda telah tersedia. Buka menu Riwayat & RME.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"entri_rme:{rme.id_entri}",
            get_client_ip(request),
            "status=berlangsung",
            f"status=selesai,icd10={rme.diagnosis_icd10},resep={rx_code or '-'},items={len(data.resep_items)}",
        )
        db.commit()

        return JSONResponse(
            {
                "message": "Konsultasi selesai. RME tersimpan permanen.",
                "id_entri": rme.id_entri,
                "id_resep": rx_id,
                "kode_verifikasi": rx_code,
                "allergy_warnings": allergy_warnings,
            }
        )


async def review_consultation(request: Request) -> JSONResponse:
    kons_id = request.path_params["id_konsultasi"]
    try:
        data = ReviewConsultationRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Rating harus antara 1 sampai 5 (teks maks. 500 karakter).", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        kons = db.execute(
            select(Konsultasi).where(
                Konsultasi.id_konsultasi == kons_id, Konsultasi.id_pasien == akun.id_akun
            )
        ).scalar_one_or_none()
        if not kons:
            return JSONResponse({"error": "Konsultasi tidak ditemukan."}, status_code=404)

        existing = db.execute(select(Ulasan).where(Ulasan.id_konsultasi == kons_id)).scalar_one_or_none()
        if existing:
            existing.peringkat = data.peringkat
            existing.teks = (data.teks or "").strip() or None
            existing.waktu = datetime.utcnow()
        else:
            db.add(
                Ulasan(
                    id_konsultasi=kons_id,
                    peringkat=data.peringkat,
                    teks=(data.teks or "").strip() or None,
                    waktu=datetime.utcnow(),
                )
            )
        db.commit()
        return JSONResponse({"message": "Terima kasih atas ulasan Anda!"})


async def report_moderation(request: Request) -> JSONResponse:
    """FR-03.12 / FR-12.5: Report inappropriate chat message or review to Admin Moderation Queue."""
    try:
        data = ModerationReportRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Laporan moderasi tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "dokter"])
        if err:
            return err

        lap = LaporanModerasi(
            pelapor=akun.id_akun,
            tipe_target=data.tipe_target,
            id_target=data.id_target.strip(),
            alasan=data.alasan.strip(),
            status="menunggu",
            waktu_dibuat=datetime.utcnow(),
        )
        db.add(lap)
        db.flush()
        write_audit_log(
            db, akun.id_akun, "ubah", f"laporan_moderasi:{lap.id_laporan}", get_client_ip(request), None, f"target={data.tipe_target}:{data.id_target}"
        )
        db.commit()
        return JSONResponse(
            {"message": "Laporan telah dikirim ke antrean moderasi Admin.", "id_laporan": lap.id_laporan},
            status_code=201,
        )


routes = [
    Route("/api/doctors", list_doctors, methods=["GET"]),
    Route("/api/doctor/slots", doctor_slots_list, methods=["GET"]),
    Route("/api/doctor/slots", doctor_slot_create, methods=["POST"]),
    Route("/api/doctor/slots/{id_slot}/toggle", doctor_slot_toggle, methods=["PATCH"]),
    Route("/api/consultations", list_consultations, methods=["GET"]),
    Route("/api/consultations/book", book_consultation, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}", get_consultation_detail, methods=["GET"]),
    Route("/api/consultations/{id_konsultasi}/accept", accept_consultation, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/cancel", cancel_consultation, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/messages", send_message, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/recommend-lab", recommend_lab_in_chat, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/request-photo", request_highres_photo, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/media", upload_consultation_media, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/call", log_call_session, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/close", close_consultation, methods=["POST"]),
    Route("/api/consultations/{id_konsultasi}/review", review_consultation, methods=["POST"]),
    Route("/api/moderation/report", report_moderation, methods=["POST"]),
    Route("/api/media/{id_media}", download_media, methods=["GET"]),
]
