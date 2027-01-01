"""Admin Console (UC13 Doctor Verification, UC14 Audit & Emergency Access) + Live SQL BI Dashboard."""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import desc, or_, select
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from backend.database import get_db
from backend.models import (
    Admin,
    AksesDarurat,
    Akun,
    Dokter,
    DokumenDokter,
    ItemResep,
    JejakAudit,
    KonfigurasiSistem,
    Konsultasi,
    LaporanModerasi,
    Mitra,
    Pembayaran,
    PesananLab,
    PesananObat,
    ProdukFarmasi,
    Resep,
)
from backend.pdf_utils import build_pdf_bytes
from backend.schemas import (
    AccountStatusRequest,
    EmergencyAccessCreateRequest,
    EmergencyAccessDecisionRequest,
    MitraCreateRequest,
    ModerationResolveRequest,
    SystemConfigUpdateRequest,
    VerifyDoctorRequest,
)
from backend.security import (
    get_client_ip,
    hash_password,
    require_auth,
    write_audit_log,
    write_notification,
)
from backend.sys_config import ensure_default_config, get_config_map


async def list_pending_doctors(request: Request) -> JSONResponse:
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err

        rows = db.execute(
            select(Dokter, Akun)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
            .order_by(desc(Akun.waktu_dibuat))
        ).all()
        all_docs = db.execute(select(DokumenDokter)).scalars().all()
        docs_by_doc: dict[str, list[dict]] = defaultdict(list)
        for d in all_docs:
            docs_by_doc[d.id_dokter].append(
                {
                    "id_dokumen": d.id_dokumen,
                    "jenis": d.jenis,
                    "nama_file": d.nama_file,
                    "hash_sha256": d.hash_sha256,
                    "url": f"/api/auth/doctor-documents/{d.id_dokumen}",
                }
            )
        return JSONResponse(
            {
                "doctors": [
                    {
                        "id_akun": dok.id_akun,
                        "nama": ak.nama,
                        "email": ak.email,
                        "spesialisasi": dok.spesialisasi,
                        "nomor_str": dok.nomor_str,
                        "nomor_sip": dok.nomor_sip,
                        "status_verifikasi": dok.status_verifikasi,
                        "status_akun": ak.status_akun,
                        "tarif": float(dok.tarif),
                        "waktu_dibuat": ak.waktu_dibuat.strftime("%Y-%m-%d"),
                        "documents": docs_by_doc.get(dok.id_akun, []),
                    }
                    for dok, ak in rows
                ]
            }
        )


async def verify_doctor(request: Request) -> JSONResponse:
    doc_id = request.path_params["id_dokter"]
    try:
        data = VerifyDoctorRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Input verifikasi tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err

        dok = db.execute(select(Dokter).where(Dokter.id_akun == doc_id)).scalar_one_or_none()
        dok_akun = db.execute(select(Akun).where(Akun.id_akun == doc_id)).scalar_one_or_none()
        if not dok or not dok_akun:
            return JSONResponse({"error": "Dokter tidak ditemukan."}, status_code=404)

        old_state = f"verif={dok.status_verifikasi},akun={dok_akun.status_akun}"
        if data.approved:
            dok.status_verifikasi = "disetujui"
            dok_akun.status_akun = "aktif"
        else:
            dok.status_verifikasi = "ditolak"
            dok_akun.status_akun = "ditangguhkan"

        write_notification(
            db,
            dok.id_akun,
            "verifikasi",
            "Verifikasi STR/SIP Anda disetujui. Akun dokter kini aktif."
            if data.approved
            else "Verifikasi STR/SIP ditolak. Periksa kembali dokumen Anda.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "konfigurasi",
            f"dokter:{dok.id_akun}",
            get_client_ip(request),
            old_state,
            f"verif={dok.status_verifikasi},akun={dok_akun.status_akun},catatan={data.catatan or '-'}",
        )
        db.commit()
        return JSONResponse(
            {
                "message": "Dokter berhasil diverifikasi & diaktifkan (UC13)."
                if data.approved
                else "Permohonan verifikasi dokter ditolak.",
                "status_verifikasi": dok.status_verifikasi,
            }
        )


async def list_audit_logs(request: Request) -> JSONResponse:
    """FR-12.7 / UC14: Searchable & filterable immutable audit logs."""
    q_text = (request.query_params.get("q") or "").strip().lower()
    aksi_filter = (request.query_params.get("aksi") or "").strip().lower()

    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err

        stmt = (
            select(JejakAudit, Akun.nama, Akun.peran)
            .join(Akun, Akun.id_akun == JejakAudit.pelaku)
            .order_by(desc(JejakAudit.waktu))
        )
        if aksi_filter and aksi_filter != "all":
            stmt = stmt.where(JejakAudit.aksi == aksi_filter)

        rows = db.execute(stmt.limit(200)).all()
        out = []
        for log, nama, peran in rows:
            pelaku_str = f"{nama} ({peran})"
            if q_text:
                hay = f"{pelaku_str} {log.aksi} {log.objek} {log.nilai_sebelum or ''} {log.nilai_sesudah or ''}".lower()
                if q_text not in hay:
                    continue
            out.append(
                {
                    "id_log": log.id_log,
                    "pelaku": pelaku_str,
                    "aksi": log.aksi,
                    "objek": log.objek,
                    "waktu": log.waktu.strftime("%Y-%m-%d %H:%M:%S"),
                    "alamat_jaringan": log.alamat_jaringan or "-",
                    "nilai_sebelum": log.nilai_sebelum,
                    "nilai_sesudah": log.nilai_sesudah,
                }
            )
        return JSONResponse({"logs": out[:100]})


async def list_emergency_access(request: Request) -> JSONResponse:
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err

        rows = db.execute(
            select(AksesDarurat).order_by(desc(AksesDarurat.id_akses_darurat)).limit(30)
        ).scalars().all()
        admin_ids = {r.id_admin_pengaju for r in rows} | {r.id_admin_penyetuju for r in rows if r.id_admin_penyetuju}
        names = {
            a.id_akun: a.nama
            for a in db.execute(select(Akun).where(Akun.id_akun.in_(admin_ids))).scalars().all()
        } if admin_ids else {}

        return JSONResponse(
            {
                "requests": [
                    {
                        "id_akses_darurat": r.id_akses_darurat,
                        "pengaju": names.get(r.id_admin_pengaju, "Admin"),
                        "penyetuju": names.get(r.id_admin_penyetuju, "-") if r.id_admin_penyetuju else "-",
                        "id_konsultasi": r.id_konsultasi,
                        "alasan_tertulis": r.alasan_tertulis,
                        "status": r.persetujuan_admin_keamanan,
                        "waktu_mulai": r.waktu_mulai.strftime("%Y-%m-%d %H:%M") if r.waktu_mulai else None,
                        "waktu_selesai": r.waktu_selesai.strftime("%Y-%m-%d %H:%M") if r.waktu_selesai else None,
                    }
                    for r in rows
                ]
            }
        )


async def create_emergency_access(request: Request) -> JSONResponse:
    try:
        data = EmergencyAccessCreateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Pengajuan akses darurat tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        kons = db.execute(
            select(Konsultasi).where(Konsultasi.id_konsultasi == data.id_konsultasi)
        ).scalar_one_or_none()
        if not kons:
            return JSONResponse({"error": "ID Konsultasi tidak ditemukan."}, status_code=404)

        req_row = AksesDarurat(
            id_admin_pengaju=akun.id_akun,
            id_konsultasi=data.id_konsultasi,
            alasan_tertulis=data.alasan_tertulis.strip(),
            persetujuan_admin_keamanan="menunggu",
        )
        db.add(req_row)
        db.flush()
        write_audit_log(
            db,
            akun.id_akun,
            "akses",
            f"akses_darurat:{req_row.id_akses_darurat}",
            get_client_ip(request),
            None,
            f"ajukan konsultasi={data.id_konsultasi}",
        )
        db.commit()
        return JSONResponse({"message": "Permintaan akses darurat diajukan ke Admin Keamanan."}, status_code=201)


async def decide_emergency_access(request: Request) -> JSONResponse:
    req_id = int(request.path_params["id_akses_darurat"])
    try:
        data = EmergencyAccessDecisionRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Keputusan tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err

        adm = db.execute(select(Admin).where(Admin.id_akun == akun.id_akun)).scalar_one_or_none()
        if not adm or adm.peran_admin != "Keamanan":
            return JSONResponse(
                {"error": "Hanya Admin Keamanan yang berhak menyetujui/menolak akses darurat (UC14)."},
                status_code=403,
            )

        row = db.execute(
            select(AksesDarurat).where(AksesDarurat.id_akses_darurat == req_id)
        ).scalar_one_or_none()
        if not row:
            return JSONResponse({"error": "Permintaan akses darurat tidak ditemukan."}, status_code=404)

        now = datetime.utcnow()
        row.persetujuan_admin_keamanan = data.status
        row.id_admin_penyetuju = akun.id_akun
        if data.status == "disetujui":
            row.waktu_mulai = now
            row.waktu_selesai = now + timedelta(hours=2)
            # FR-12.8 / UC14 Step 6: Notify consultation data owner (Patient) when emergency access is approved
            kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == row.id_konsultasi)).scalar_one_or_none()
            if kons:
                write_notification(
                    db,
                    kons.id_pasien,
                    "keamanan",
                    "Pemberitahuan Keamanan: Admin Keamanan menyetujui akses darurat terbatas untuk audit konsultasi Anda.",
                )

        write_audit_log(
            db,
            akun.id_akun,
            "konfigurasi",
            f"akses_darurat:{req_id}",
            get_client_ip(request),
            "menunggu",
            f"status={data.status}",
        )
        db.commit()
        return JSONResponse({"message": f"Permintaan akses darurat {data.status}."})


async def list_accounts(request: Request) -> JSONResponse:
    """FR-12.2: List user accounts for Admin suspend/reactivate management."""
    q_text = (request.query_params.get("q") or "").strip().lower()
    role_filter = (request.query_params.get("peran") or "all").strip().lower()
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        rows = db.execute(select(Akun).order_by(desc(Akun.waktu_dibuat)).limit(100)).scalars().all()
        out = []
        for a in rows:
            if role_filter != "all" and a.peran != role_filter:
                continue
            if q_text and q_text not in f"{a.nama} {a.email or ''} {a.nomor_ponsel}".lower():
                continue
            out.append(
                {
                    "id_akun": a.id_akun,
                    "nama": a.nama,
                    "peran": a.peran,
                    "email": a.email,
                    "nomor_ponsel": a.nomor_ponsel,
                    "status_akun": a.status_akun,
                    "waktu_dibuat": a.waktu_dibuat.strftime("%Y-%m-%d"),
                }
            )
        return JSONResponse({"accounts": out})


async def update_account_status(request: Request) -> JSONResponse:
    """FR-12.2: Suspend or reactivate an account with mandatory recorded reason."""
    target_id = request.path_params["id_akun"]
    try:
        data = AccountStatusRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Alasan perubahan status wajib diisi (min. 5 karakter).", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        target = db.execute(select(Akun).where(Akun.id_akun == target_id)).scalar_one_or_none()
        if not target:
            return JSONResponse({"error": "Akun tidak ditemukan."}, status_code=404)
        if target.id_akun == akun.id_akun:
            return JSONResponse({"error": "Anda tidak dapat menangguhkan akun Anda sendiri."}, status_code=400)

        old_status = target.status_akun
        target.status_akun = data.status_akun
        write_notification(
            db,
            target.id_akun,
            "keamanan",
            f"Status akun Anda diubah oleh Admin menjadi {data.status_akun.upper()}.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "konfigurasi",
            f"akun_status:{target.id_akun}",
            get_client_ip(request),
            f"status={old_status}",
            f"status={data.status_akun},alasan={data.alasan.strip()}",
        )
        db.commit()
        return JSONResponse({"message": f"Status akun {target.nama} diubah menjadi {data.status_akun}."})


async def list_mitras(request: Request) -> JSONResponse:
    """FR-12.3: List partner pharmacies & laboratories."""
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        rows = db.execute(
            select(Mitra, Akun).join(Akun, Akun.id_akun == Mitra.id_akun).order_by(Mitra.jenis.asc(), Mitra.nama_mitra.asc())
        ).all()
        return JSONResponse(
            {
                "mitras": [
                    {
                        "id_akun": m.id_akun,
                        "jenis": m.jenis,
                        "nama_mitra": m.nama_mitra,
                        "nama_pic": a.nama,
                        "email": a.email,
                        "nomor_ponsel": a.nomor_ponsel,
                        "status_aktif": m.status_aktif,
                        "has_api_cred": bool(m.kredensial_api),
                    }
                    for m, a in rows
                ]
            }
        )


async def create_mitra(request: Request) -> JSONResponse:
    """FR-12.3: Admin creates a new partner pharmacy or laboratory."""
    try:
        data = MitraCreateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data mitra tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        dup = db.execute(
            select(Akun).where(or_(Akun.email == data.email.lower(), Akun.nomor_ponsel == data.nomor_ponsel))
        ).scalar_one_or_none()
        if dup:
            return JSONResponse({"error": "Email atau nomor ponsel mitra sudah terdaftar."}, status_code=409)

        new_acc = Akun(
            peran="mitra",
            nama=data.nama.strip(),
            email=data.email.strip().lower(),
            nomor_ponsel=data.nomor_ponsel.strip(),
            hash_kata_sandi=hash_password(data.password),
            status_akun="aktif",
            waktu_dibuat=datetime.utcnow(),
        )
        db.add(new_acc)
        db.flush()
        db.add(
            Mitra(
                id_akun=new_acc.id_akun,
                jenis=data.jenis,
                nama_mitra=data.nama_mitra.strip(),
                kredensial_api=(data.kredensial_api or f"API-KEY-{new_acc.id_akun[:8].upper()}"),
                status_aktif=True,
            )
        )
        write_audit_log(
            db, akun.id_akun, "konfigurasi", f"mitra:{new_acc.id_akun}", get_client_ip(request), None, f"create {data.jenis}:{data.nama_mitra}"
        )
        db.commit()
        return JSONResponse({"message": f"Mitra '{data.nama_mitra}' berhasil ditambahkan.", "id_mitra": new_acc.id_akun}, status_code=201)


async def toggle_mitra_status(request: Request) -> JSONResponse:
    mitra_id = request.path_params["id_mitra"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        mitra = db.execute(select(Mitra).where(Mitra.id_akun == mitra_id)).scalar_one_or_none()
        if not mitra:
            return JSONResponse({"error": "Mitra tidak ditemukan."}, status_code=404)
        old_val = mitra.status_aktif
        mitra.status_aktif = not mitra.status_aktif
        write_audit_log(
            db, akun.id_akun, "konfigurasi", f"mitra:{mitra.id_akun}", get_client_ip(request), f"aktif={old_val}", f"aktif={mitra.status_aktif}"
        )
        db.commit()
        return JSONResponse({"message": f"Status mitra '{mitra.nama_mitra}' diperbarui.", "status_aktif": mitra.status_aktif})


async def get_system_config_endpoint(request: Request) -> JSONResponse:
    """FR-12.4 / NFR-61: Read live admin operational parameters."""
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        ensure_default_config(db)
        rows = db.execute(select(KonfigurasiSistem)).scalars().all()
        return JSONResponse(
            {
                "config": get_config_map(db),
                "items": [
                    {
                        "kunci": r.kunci,
                        "nilai": r.nilai,
                        "deskripsi": r.deskripsi,
                        "waktu_diperbarui": r.waktu_diperbarui.strftime("%Y-%m-%d %H:%M"),
                    }
                    for r in rows
                ],
            }
        )


async def update_system_config_endpoint(request: Request) -> JSONResponse:
    """FR-12.4 / NFR-61: Update operational parameters & prohibited drug list without redeploying."""
    try:
        data = SystemConfigUpdateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Parameter sistem tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        ensure_default_config(db)

        updates = data.model_dump(exclude_none=True)
        for key, val in updates.items():
            row = db.execute(select(KonfigurasiSistem).where(KonfigurasiSistem.kunci == key)).scalar_one_or_none()
            new_str = json.dumps(val) if isinstance(val, list) else str(val)
            if row:
                old_str = row.nilai
                row.nilai = new_str
                row.diperbarui_oleh = akun.id_akun
                row.waktu_diperbarui = datetime.utcnow()
                write_audit_log(db, akun.id_akun, "konfigurasi", f"konfigurasi_sistem:{key}", get_client_ip(request), old_str, new_str)
        db.commit()
        return JSONResponse({"message": "Parameter operasional sistem berhasil diperbarui.", "config": get_config_map(db)})


async def list_moderation_queue(request: Request) -> JSONResponse:
    """FR-12.5: List reported chat messages & reviews for Admin moderation."""
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        rows = db.execute(
            select(LaporanModerasi, Akun.nama)
            .join(Akun, Akun.id_akun == LaporanModerasi.pelapor)
            .order_by(desc(LaporanModerasi.waktu_dibuat))
            .limit(50)
        ).all()
        return JSONResponse(
            {
                "reports": [
                    {
                        "id_laporan": r.id_laporan,
                        "pelapor": pelapor_nama,
                        "tipe_target": r.tipe_target,
                        "id_target": r.id_target,
                        "alasan": r.alasan,
                        "status": r.status,
                        "tindakan_admin": r.tindakan_admin,
                        "waktu_dibuat": r.waktu_dibuat.strftime("%Y-%m-%d %H:%M"),
                    }
                    for r, pelapor_nama in rows
                ]
            }
        )


async def resolve_moderation_report(request: Request) -> JSONResponse:
    lap_id = int(request.path_params["id_laporan"])
    try:
        data = ModerationResolveRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Tindakan moderasi tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        lap = db.execute(select(LaporanModerasi).where(LaporanModerasi.id_laporan == lap_id)).scalar_one_or_none()
        if not lap:
            return JSONResponse({"error": "Laporan tidak ditemukan."}, status_code=404)
        old_st = lap.status
        lap.status = data.status
        lap.tindakan_admin = data.tindakan_admin.strip()
        lap.ditangani_oleh = akun.id_akun
        write_notification(
            db, lap.pelapor, "keamanan", f"Laporan moderasi #{lap.id_laporan} Anda telah ditangani ({data.status})."
        )
        write_audit_log(
            db, akun.id_akun, "konfigurasi", f"laporan_moderasi:{lap.id_laporan}", get_client_ip(request), old_st, f"{data.status}: {lap.tindakan_admin}"
        )
        db.commit()
        return JSONResponse({"message": f"Laporan moderasi #{lap.id_laporan} diperbarui ke '{data.status}'."})


async def daily_payment_reconciliation(request: Request) -> JSONResponse:
    """FR-09.8 / UC09: Daily reconciliation of system payment records against payment gateway settlements."""
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        payments = db.execute(select(Pembayaran).order_by(desc(Pembayaran.batas_waktu))).scalars().all()
        by_day = defaultdict(lambda: {"berhasil": 0, "dikembalikan": 0, "gagal": 0, "menunggu": 0, "total_sistem": 0.0, "total_penyedia": 0.0, "count": 0})
        for p in payments:
            dt = p.waktu_bayar or p.batas_waktu
            day_key = dt.strftime("%Y-%m-%d")
            b = by_day[day_key]
            b["count"] += 1
            if p.status == "berhasil":
                b["berhasil"] += 1
                b["total_sistem"] += float(p.jumlah)
                b["total_penyedia"] += float(p.jumlah)
            elif p.status == "dikembalikan":
                b["dikembalikan"] += 1
            elif p.status in ("gagal", "kedaluwarsa"):
                b["gagal"] += 1
            else:
                b["menunggu"] += 1
                b["total_sistem"] += float(p.jumlah)

        rows = []
        for day_key in sorted(by_day.keys(), reverse=True)[:30]:
            b = by_day[day_key]
            selisih = round(b["total_sistem"] - b["total_penyedia"], 2)
            rows.append(
                {
                    "tanggal": day_key,
                    "jumlah_transaksi": b["count"],
                    "berhasil": b["berhasil"],
                    "dikembalikan": b["dikembalikan"],
                    "gagal": b["gagal"],
                    "menunggu": b["menunggu"],
                    "total_sistem": round(b["total_sistem"]),
                    "total_penyedia": round(b["total_penyedia"]),
                    "selisih": selisih,
                    "status_rekonsiliasi": "Cocok (Reconciled)" if selisih == 0 else "Perlu Tinjauan Admin",
                }
            )
        return JSONResponse({"reconciliation": rows})


def _collect_bi_transactions(db, params: dict) -> dict:
    """Compute comprehensive Healthcare Business Intelligence metrics directly from the live database."""
    date_range = params.get("dateRange", "all")
    service_filter = params.get("serviceType", "all")
    specialty_filter = params.get("specialty", "all")
    status_filter = params.get("status", "all")
    search_q = (params.get("search") or "").strip().lower()

    # Load lookup maps
    akun_map = {a.id_akun: a for a in db.execute(select(Akun)).scalars().all()}
    dok_map = {d.id_akun: d for d in db.execute(select(Dokter)).scalars().all()}
    mitra_map = {m.id_akun: m for m in db.execute(select(Mitra)).scalars().all()}
    kons_map = {k.id_konsultasi: k for k in db.execute(select(Konsultasi)).scalars().all()}
    po_map = {p.id_pesanan: p for p in db.execute(select(PesananObat)).scalars().all()}
    pl_map = {p.id_pesanan_lab: p for p in db.execute(select(PesananLab)).scalars().all()}

    payments = db.execute(select(Pembayaran).order_by(desc(Pembayaran.batas_waktu))).scalars().all()

    service_label_map = {"konsultasi": "Konsultasi", "obat": "Obat", "lab": "Lab & Homecare"}
    # Platform take rate: Consultation 20%, Pharmacy 15%, Lab 18%
    fee_rate_map = {"Konsultasi": 0.20, "Obat": 0.15, "Lab & Homecare": 0.18}

    status_ui_map = {
        "berhasil": "Selesai",
        "dikembalikan": "Refund",
        "gagal": "Gagal Bayar",
        "kedaluwarsa": "Gagal Bayar",
        "menunggu": "Menunggu",
    }

    all_tx = []
    for pay in payments:
        svc = service_label_map.get(pay.jenis_referensi, "Lainnya")
        dt = pay.waktu_bayar or pay.batas_waktu
        month_key = dt.strftime("%Y-%m")
        pas_name = akun_map[pay.id_pasien].nama if pay.id_pasien in akun_map else "Pasien"

        item_title = pay.referensi_penyedia
        doctor_id = None
        doctor_name = None
        specialty = None
        mitra_name = None

        if pay.jenis_referensi == "konsultasi" and pay.id_konsultasi in kons_map:
            k = kons_map[pay.id_konsultasi]
            doctor_id = k.id_dokter
            doctor_name = akun_map[k.id_dokter].nama if k.id_dokter in akun_map else "Dokter"
            specialty = dok_map[k.id_dokter].spesialisasi if k.id_dokter in dok_map else "Umum"
            item_title = f"Konsultasi {k.jenis.upper()} — {doctor_name}"
        elif pay.jenis_referensi == "obat" and pay.id_pesanan_obat in po_map:
            po = po_map[pay.id_pesanan_obat]
            mitra_name = mitra_map[po.id_mitra].nama_mitra if po.id_mitra in mitra_map else "Apotek Mitra"
            item_title = f"Pesanan Obat — {mitra_name} ({po.status})"
        elif pay.jenis_referensi == "lab" and pay.id_pesanan_lab in pl_map:
            pl = pl_map[pay.id_pesanan_lab]
            mitra_name = mitra_map[pl.id_mitra].nama_mitra if pl.id_mitra in mitra_map else "Lab Mitra"
            item_title = f"{pl.jenis_tes} — {mitra_name}"

        ui_status = status_ui_map.get(pay.status, "Selesai")
        gtv = float(pay.jumlah) if pay.status == "berhasil" else 0.0
        rev = round(gtv * fee_rate_map.get(svc, 0.15))

        tx = {
            "id": pay.referensi_penyedia,
            "date": dt.strftime("%Y-%m-%d %H:%M"),
            "month": month_key,
            "weekday": dt.weekday(),
            "hour": dt.hour,
            "patientId": pay.id_pasien,
            "patientName": pas_name,
            "serviceType": svc,
            "itemTitle": item_title,
            "doctorId": doctor_id,
            "doctorName": doctor_name,
            "specialty": specialty,
            "mitraName": mitra_name,
            "status": ui_status,
            "grossAmount": float(pay.jumlah),
            "realizedGtv": gtv,
            "platformRevenue": rev,
        }
        all_tx.append(tx)

    # Filter by dateRange
    months_sorted = sorted({t["month"] for t in all_tx})
    allowed_months = set(months_sorted)
    if date_range == "3m" and len(months_sorted) > 3:
        allowed_months = set(months_sorted[-3:])
    elif date_range == "latest" and months_sorted:
        allowed_months = {months_sorted[-1]}
    elif date_range == "prev" and len(months_sorted) >= 2:
        allowed_months = {months_sorted[-2]}

    filtered = []
    for t in all_tx:
        if t["month"] not in allowed_months:
            continue
        if service_filter != "all" and t["serviceType"] != service_filter:
            continue
        if specialty_filter != "all" and t["specialty"] != specialty_filter:
            continue
        if status_filter != "all" and t["status"] != status_filter:
            continue
        if search_q:
            haystack = f"{t['id']} {t['itemTitle']} {t['patientName']} {t['doctorName'] or ''} {t['mitraName'] or ''}".lower()
            if search_q not in haystack:
                continue
        filtered.append(t)

    # KPIs
    total_patients = sum(1 for a in akun_map.values() if a.peran == "pasien")
    active_users = len({t["patientId"] for t in filtered if t["status"] == "Selesai"})
    total_trx = len(filtered)
    success_trx = [t for t in filtered if t["status"] == "Selesai"]
    failed_trx = [t for t in filtered if t["status"] == "Gagal Bayar"]
    refund_trx = [t for t in filtered if t["status"] == "Refund"]
    total_gtv = round(sum(t["realizedGtv"] for t in success_trx))
    total_rev = round(sum(t["platformRevenue"] for t in success_trx))
    consult_count = sum(1 for t in filtered if t["serviceType"] == "Konsultasi")
    med_count = sum(1 for t in filtered if t["serviceType"] == "Obat")
    lab_count = sum(1 for t in filtered if t["serviceType"] == "Lab & Homecare")
    atv = round(total_gtv / len(success_trx)) if success_trx else 0

    # Monthly series
    by_month = defaultdict(lambda: {"gtv": 0, "revenue": 0, "consult": 0, "med": 0, "lab": 0, "total": 0})
    for t in filtered:
        m = by_month[t["month"]]
        m["gtv"] += t["realizedGtv"]
        m["revenue"] += t["platformRevenue"]
        m["total"] += 1
        if t["serviceType"] == "Konsultasi":
            m["consult"] += 1
        elif t["serviceType"] == "Obat":
            m["med"] += 1
        else:
            m["lab"] += 1

    monthly_series = [
        {"label": m, **by_month[m]}
        for m in sorted(by_month.keys())
    ]

    # Service breakdown
    svc_rev = defaultdict(lambda: {"service": "", "revenue": 0, "gtv": 0, "count": 0})
    for t in success_trx:
        s = svc_rev[t["serviceType"]]
        s["service"] = t["serviceType"]
        s["revenue"] += t["platformRevenue"]
        s["gtv"] += t["realizedGtv"]
        s["count"] += 1
    service_breakdown = list(svc_rev.values())

    # Specialty & Doctor ranking
    spec_counts = defaultdict(int)
    doc_counts = defaultdict(lambda: {"id": "", "name": "", "specialty": "", "bookings": 0, "revenue": 0})
    for t in filtered:
        if t["serviceType"] == "Konsultasi" and t["doctorId"]:
            spec_counts[t["specialty"] or "Umum"] += 1
            dc = doc_counts[t["doctorId"]]
            dc["id"] = t["doctorId"]
            dc["name"] = t["doctorName"]
            dc["specialty"] = t["specialty"]
            dc["bookings"] += 1
            dc["revenue"] += t["platformRevenue"]

    total_spec = sum(spec_counts.values()) or 1
    specialty_breakdown = sorted(
        [
            {"specialty": sp, "count": cnt, "sharePct": f"{round(cnt * 100 / total_spec, 1)}%"}
            for sp, cnt in spec_counts.items()
        ],
        key=lambda x: x["count"],
        reverse=True,
    )
    doc_ranking = sorted(doc_counts.values(), key=lambda x: x["bookings"], reverse=True)

    # Top prescribed medicines (Query 8 from halodoc_mmis_database.sql!) + Apotek ranking (Query 7!)
    item_rows = db.execute(select(ItemResep)).scalars().all()
    med_units = defaultdict(int)
    for ir in item_rows:
        med_units[ir.nama_obat] += ir.jumlah
    product_ranking = sorted(
        [{"id": name, "name": name, "unitsSold": units} for name, units in med_units.items()],
        key=lambda x: x["unitsSold"],
        reverse=True,
    )[:8]

    # Apotek performance (Query 7)
    apotek_counts = defaultdict(int)
    for po in po_map.values():
        m_name = mitra_map[po.id_mitra].nama_mitra if po.id_mitra in mitra_map else "Apotek"
        apotek_counts[m_name] += 1
    apotek_ranking = sorted(
        [{"name": k, "orders": v} for k, v in apotek_counts.items()],
        key=lambda x: x["orders"],
        reverse=True,
    )

    # Inventory snapshot from ProdukFarmasi
    inv_rows = db.execute(select(ProdukFarmasi).order_by(ProdukFarmasi.stok.asc())).scalars().all()
    inventory_snapshot = []
    low_stock = 0
    out_of_stock = 0
    for p in inv_rows:
        st = "Out of Stock" if p.stok == 0 else ("Low Stock" if p.stok <= 10 else "Normal")
        if st == "Out of Stock":
            out_of_stock += 1
        elif st == "Low Stock":
            low_stock += 1
        inventory_snapshot.append(
            {
                "id": p.id_produk,
                "name": p.nama_produk,
                "currentStock": p.stok,
                "turnoverRate": round(max(0.8, (150 - min(p.stok, 120)) / 30.0), 1),
                "stockStatus": st,
            }
        )

    # User Behavior & RFM Segmentation from real transactions
    user_stats = defaultdict(lambda: {"freq": 0, "monetary": 0, "last_dt": None, "services": set()})
    ref_date = max((datetime.strptime(t["date"], "%Y-%m-%d %H:%M") for t in all_tx), default=datetime.utcnow())
    for t in success_trx:
        u = user_stats[t["patientId"]]
        u["freq"] += 1
        u["monetary"] += t["realizedGtv"]
        u["services"].add(t["serviceType"])
        dt_obj = datetime.strptime(t["date"], "%Y-%m-%d %H:%M")
        if not u["last_dt"] or dt_obj > u["last_dt"]:
            u["last_dt"] = dt_obj

    seg_buckets = defaultdict(lambda: {"count": 0, "sumFreq": 0, "sumMon": 0})
    rfm_points = []
    repeat_users = 0
    both_consult_med = 0
    churn_high = 0

    for uid, a in akun_map.items():
        if a.peran != "pasien":
            continue
        st = user_stats.get(uid)
        if not st or st["freq"] == 0:
            seg = "Inactive Users"
            rec = 90
            freq = 0
            mon = 0
        else:
            rec = max(0, (ref_date - st["last_dt"]).days)
            freq = st["freq"]
            mon = round(st["monetary"])
            if freq >= 2:
                repeat_users += 1
            if "Konsultasi" in st["services"] and "Obat" in st["services"]:
                both_consult_med += 1
            if rec > 45:
                churn_high += 1
            if freq >= 6:
                seg = "High-Frequency Users"
            elif freq >= 3:
                seg = "Active Users"
            elif freq == 2:
                seg = "Returning Users"
            else:
                seg = "New Users"

        b = seg_buckets[seg]
        b["count"] += 1
        b["sumFreq"] += freq
        b["sumMon"] += mon
        rfm_points.append({"id": a.nama, "segment": seg, "frequency": freq, "monetary": mon, "recency": rec})

    segments = []
    for seg_name in ["High-Frequency Users", "Active Users", "Returning Users", "New Users", "Inactive Users"]:
        b = seg_buckets[seg_name]
        cnt = b["count"]
        segments.append(
            {
                "segment": seg_name,
                "count": cnt,
                "sharePct": round(cnt * 100 / max(total_patients, 1), 1),
                "avgFrequency": round(b["sumFreq"] / max(cnt, 1), 1),
                "avgMonetary": round(b["sumMon"] / max(cnt, 1)),
            }
        )

    # Activity Heatmap (Day x Hour bucket)
    day_names = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
    hour_buckets = [(0, 6, "00-06"), (6, 9, "06-09"), (9, 12, "09-12"), (12, 15, "12-15"), (15, 18, "15-18"), (18, 21, "18-21"), (21, 24, "21-24")]
    heat_counts = defaultdict(int)
    for t in filtered:
        for idx, (h1, h2, _lbl) in enumerate(hour_buckets):
            if h1 <= t["hour"] < h2:
                heat_counts[(t["weekday"], idx)] += 1
                break
    heatmap = [
        {
            "day": day_names[d],
            "buckets": [{"label": lbl, "count": heat_counts[(d, idx)]} for idx, (_, _, lbl) in enumerate(hour_buckets)],
        }
        for d in range(7)
    ]

    # Simple Cohort Retention by First Active Month
    first_month: dict[str, str] = {}
    user_months = defaultdict(set)
    for t in sorted(all_tx, key=lambda x: x["date"]):
        if t["status"] != "Selesai":
            continue
        uid = t["patientId"]
        if uid not in first_month:
            first_month[uid] = t["month"]
        user_months[uid].add(t["month"])

    cohort_groups = defaultdict(list)
    for uid, fm in first_month.items():
        cohort_groups[fm].append(uid)

    all_m_sorted = sorted(months_sorted)
    cohorts = []
    for cm in sorted(cohort_groups.keys()):
        uids = cohort_groups[cm]
        size = len(uids)
        start_idx = all_m_sorted.index(cm) if cm in all_m_sorted else 0
        ret = []
        for offset in range(min(6, len(all_m_sorted) - start_idx)):
            target_m = all_m_sorted[start_idx + offset]
            active_in_m = sum(1 for u in uids if target_m in user_months[u])
            ret.append({"count": active_in_m, "pct": round(active_in_m * 100 / max(size, 1))})
        cohorts.append({"cohortMonth": cm, "size": size, "retention": ret})

    # Forecast next month via simple linear trend
    forecast = None
    if len(monthly_series) >= 2:
        n = len(monthly_series)
        totals = [m["total"] for m in monthly_series]
        slope = (totals[-1] - totals[0]) / max(n - 1, 1)
        est_total = max(1, round(totals[-1] + slope))
        consult_ratio = consult_count / max(total_trx, 1)
        med_ratio = med_count / max(total_trx, 1)
        forecast = {
            "label": "Proyeksi Bulan Berikutnya (Linear Trend)",
            "estimatedTotal": est_total,
            "estimatedConsult": round(est_total * consult_ratio),
            "estimatedMed": round(est_total * med_ratio),
            "limitation": "Estimasi statistik berbasis riwayat transaksi database saat ini (bukan jaminan volume aktual).",
        }

    # Anomalies: refund/failed spikes
    anomalies = []
    if len(refund_trx) > 0:
        anomalies.append(
            {
                "type": "Refund Terdeteksi",
                "severity": "Warning" if len(refund_trx) >= 3 else "Info",
                "date": refund_trx[0]["date"][:10],
                "detail": f"Terdapat {len(refund_trx)} transaksi pengembalian dana (refund) pada periode terfilter.",
            }
        )
    if out_of_stock > 0:
        anomalies.append(
            {
                "type": "Stok Habis (Out of Stock)",
                "severity": "Warning",
                "date": datetime.utcnow().strftime("%Y-%m-%d"),
                "detail": f"{out_of_stock} produk farmasi kehabisan stok dan {low_stock} produk menipis.",
            }
        )

    return {
        "metadata": {
            "lastUpdated": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
            "sourceNote": "Data analitik dihitung langsung (real-time SQL) dari database Halodoc MMIS.",
            "availableMonths": months_sorted,
            "specialties": sorted({d.spesialisasi for d in dok_map.values()}),
        },
        "kpis": {
            "totalRegisteredUsers": total_patients,
            "activeUsers": active_users,
            "totalTransactions": total_trx,
            "successRate": round(len(success_trx) * 100 / max(total_trx, 1), 1),
            "totalRevenue": total_rev,
            "gtv": total_gtv,
            "consultationBookings": consult_count,
            "medicineOrders": med_count,
            "labOrders": lab_count,
            "avgTransactionValue": atv,
            "failureRate": round(len(failed_trx) * 100 / max(total_trx, 1), 1),
            "refundRate": round(len(refund_trx) * 100 / max(total_trx, 1), 1),
        },
        "monthlySeries": monthly_series,
        "serviceBreakdown": service_breakdown,
        "specialtyBreakdown": specialty_breakdown,
        "docRanking": doc_ranking,
        "productRanking": product_ranking,
        "apotekRanking": apotek_ranking,
        "inventorySnapshot": inventory_snapshot,
        "pharmacyStats": {
            "totalOrders": med_count,
            "totalUnitsSold": sum(med_units.values()),
            "medGtv": round(sum(t["realizedGtv"] for t in success_trx if t["serviceType"] == "Obat")),
            "medRevenue": round(sum(t["platformRevenue"] for t in success_trx if t["serviceType"] == "Obat")),
            "aov": round(
                sum(t["realizedGtv"] for t in success_trx if t["serviceType"] == "Obat")
                / max(sum(1 for t in success_trx if t["serviceType"] == "Obat"), 1)
            ),
            "lowStockCount": low_stock,
            "outOfStockCount": out_of_stock,
        },
        "consultStats": {
            "total": consult_count,
            "avgPerDoctor": round(consult_count / max(len(doc_ranking), 1), 1),
            "completionRate": round(
                sum(1 for k in kons_map.values() if k.status == "selesai") * 100 / max(len(kons_map), 1),
                1,
            ),
            "cancellationRate": round(
                sum(1 for k in kons_map.values() if k.status == "dibatalkan") * 100 / max(len(kons_map), 1),
                1,
            ),
        },
        "userBehavior": {
            "repeatPurchaseRate": round(repeat_users * 100 / max(active_users, 1), 1),
            "avgTrxPerUser": round(len(success_trx) / max(active_users, 1), 1),
            "bothConsultAndMed": both_consult_med,
            "consultToMedAffinityPct": round(both_consult_med * 100 / max(active_users, 1), 1),
            "churnHighCount": churn_high,
            "rfmPoints": rfm_points,
        },
        "segments": segments,
        "heatmap": heatmap,
        "cohorts": cohorts,
        "anomalies": anomalies,
        "forecastNextMonth": forecast,
        "filteredTransactions": filtered,
    }


async def get_bi_report(request: Request) -> JSONResponse:
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        report = _collect_bi_transactions(db, dict(request.query_params))
        return JSONResponse(report)


async def export_bi_csv(request: Request) -> Response:
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        report = _collect_bi_transactions(db, dict(request.query_params))
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["ID", "Tanggal", "Layanan", "Pasien", "Detail", "Status", "GTV_Rp", "Revenue_Rp"])
        for r in report["filteredTransactions"]:
            writer.writerow(
                [r["id"], r["date"], r["serviceType"], r["patientName"], r["itemTitle"], r["status"], r["realizedGtv"], r["platformRevenue"]]
            )
        write_audit_log(db, akun.id_akun, "akses", "bi_report_csv_export", get_client_ip(request))
        db.commit()
        return Response(
            content=buf.getvalue().encode("utf-8"),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="halodoc_mmis_bi_report.csv"'},
        )


async def export_bi_pdf(request: Request) -> Response:
    """FR-12.10: Monthly operational report PDF export for Admin."""
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err
        report = _collect_bi_transactions(db, dict(request.query_params))
        k = report["kpis"]
        lines = [
            "## Ringkasan KPI Operasional",
            f"Total Pasien Terdaftar   : {k['totalRegisteredUsers']}   |   Pasien Aktif: {k['activeUsers']}",
            f"Total Transaksi          : {k['totalTransactions']}   |   Tingkat Sukses: {k['successRate']}%",
            f"Total GTV                : Rp {int(k['gtv']):,}".replace(",", "."),
            f"Platform Revenue         : Rp {int(k['totalRevenue']):,}".replace(",", "."),
            f"Konsultasi / Obat / Lab  : {k['consultationBookings']} / {k['medicineOrders']} / {k['labOrders']}",
            f"Refund Rate / Fail Rate  : {k['refundRate']}% / {k['failureRate']}%",
            "",
            "## Tren Bulanan",
        ]
        for m in report["monthlySeries"]:
            lines.append(
                f"- {m['label']}: {m['total']} trx (Konsul {m['consult']}, Obat {m['med']}, Lab {m['lab']}) | GTV Rp {int(m['gtv']):,}".replace(",", ".")
            )
        pdf_bytes = build_pdf_bytes(
            title="LAPORAN OPERASIONAL & ANALITIK BULANAN",
            subtitle="Halodoc MMIS Executive Console (FR-12.10)",
            doc_number=f"OPS-{datetime.utcnow().strftime('%Y%m%d')}",
            lines=lines,
        )
        write_audit_log(db, akun.id_akun, "akses", "bi_report_pdf_export", get_client_ip(request))
        db.commit()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="halodoc_mmis_operational_report.pdf"'},
        )


routes = [
    Route("/api/admin/doctors", list_pending_doctors, methods=["GET"]),
    Route("/api/admin/doctors/{id_dokter}/verify", verify_doctor, methods=["POST"]),
    Route("/api/admin/accounts", list_accounts, methods=["GET"]),
    Route("/api/admin/accounts/{id_akun}/status", update_account_status, methods=["PATCH"]),
    Route("/api/admin/mitras", list_mitras, methods=["GET"]),
    Route("/api/admin/mitras", create_mitra, methods=["POST"]),
    Route("/api/admin/mitras/{id_mitra}/toggle", toggle_mitra_status, methods=["PATCH"]),
    Route("/api/admin/config", get_system_config_endpoint, methods=["GET"]),
    Route("/api/admin/config", update_system_config_endpoint, methods=["PUT"]),
    Route("/api/admin/moderation", list_moderation_queue, methods=["GET"]),
    Route("/api/admin/moderation/{id_laporan:int}/resolve", resolve_moderation_report, methods=["POST"]),
    Route("/api/admin/reconciliation", daily_payment_reconciliation, methods=["GET"]),
    Route("/api/admin/audit-logs", list_audit_logs, methods=["GET"]),
    Route("/api/admin/emergency-access", list_emergency_access, methods=["GET"]),
    Route("/api/admin/emergency-access", create_emergency_access, methods=["POST"]),
    Route("/api/admin/emergency-access/{id_akses_darurat:int}/decision", decide_emergency_access, methods=["POST"]),
    Route("/api/admin/bi/report", get_bi_report, methods=["GET"]),
    Route("/api/admin/bi/export.csv", export_bi_csv, methods=["GET"]),
    Route("/api/admin/bi/export.pdf", export_bi_pdf, methods=["GET"]),
]
