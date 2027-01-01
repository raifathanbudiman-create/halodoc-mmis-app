"""Profile, BMI/health metrics, reminders, Family Care (FR-01.10), PDP consent/account deletion (FR-01.11),
addresses with GPS (FR-07.5), locked notifications (FR-11.6), transactions & Receipt PDF (FR-09.7)."""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import desc, or_, select
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from backend.database import get_db
from backend.models import (
    Akun,
    AlamatPengiriman,
    Dokter,
    Konsultasi,
    Mitra,
    Notifikasi,
    Pasien,
    Pembayaran,
    Persetujuan,
    PesananLab,
    PesananObat,
    PreferensiNotifikasi,
    ProfilKeluarga,
    ProfilKesehatan,
    Ulasan,
)
from backend.pdf_utils import build_pdf_bytes
from backend.routes.auth import serialize_account
from backend.schemas import (
    AddressCreateRequest,
    FamilyMemberRequest,
    UpdateProfileMetricsRequest,
    UpdateRemindersRequest,
    UpdateSettingsRequest,
)
from backend.security import (
    clear_session_cookie,
    get_client_ip,
    require_auth,
    write_audit_log,
)

LOCKED_NOTIFICATION_TYPES = {"keamanan", "pembayaran"}


async def get_profile(request: Request) -> JSONResponse:
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err
        return JSONResponse({"user": serialize_account(db, akun)})


async def update_metrics(request: Request) -> JSONResponse:
    try:
        data = UpdateProfileMetricsRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data tinggi/berat tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        prof = db.execute(
            select(ProfilKesehatan).where(ProfilKesehatan.id_akun == akun.id_akun)
        ).scalar_one_or_none()
        if not prof:
            prof = ProfilKesehatan(id_akun=akun.id_akun)
            db.add(prof)

        old_val = f"tinggi={prof.tinggi_cm},berat={prof.berat_kg}"
        prof.tinggi_cm = data.tinggi_cm
        prof.berat_kg = Decimal(str(data.berat_kg))

        if data.alergi is not None:
            pas = db.execute(select(Pasien).where(Pasien.id_akun == akun.id_akun)).scalar_one_or_none()
            if pas:
                pas.alergi = data.alergi.strip() or "Tidak ada data alergi"

        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"profil_kesehatan:{akun.id_akun}",
            get_client_ip(request),
            old_val,
            f"tinggi={data.tinggi_cm},berat={data.berat_kg}",
        )
        db.commit()
        return JSONResponse({"message": "Metrik kesehatan diperbarui.", "user": serialize_account(db, akun)})


async def update_reminders(request: Request) -> JSONResponse:
    try:
        data = UpdateRemindersRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Format pengingat obat tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        prof = db.execute(
            select(ProfilKesehatan).where(ProfilKesehatan.id_akun == akun.id_akun)
        ).scalar_one_or_none()
        if not prof:
            prof = ProfilKesehatan(id_akun=akun.id_akun)
            db.add(prof)
        prof.pengingat_obat_json = json.dumps(data.reminders)
        db.commit()
        return JSONResponse({"message": "Pengingat obat disimpan.", "reminders": data.reminders})


async def list_family_members(request: Request) -> JSONResponse:
    """FR-01.10: List Family Care sub-profiles under the patient account."""
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err
        rows = db.execute(
            select(ProfilKeluarga)
            .where(ProfilKeluarga.id_pasien == akun.id_akun)
            .order_by(ProfilKeluarga.id_keluarga.asc())
        ).scalars().all()
        return JSONResponse(
            {
                "family": [
                    {
                        "id_keluarga": f.id_keluarga,
                        "nama": f.nama,
                        "hubungan": f.hubungan,
                        "tanggal_lahir": f.tanggal_lahir.isoformat(),
                        "jenis_kelamin": f.jenis_kelamin,
                        "alergi": f.alergi or "Tidak ada data alergi",
                    }
                    for f in rows
                ]
            }
        )


async def add_family_member(request: Request) -> JSONResponse:
    try:
        data = FamilyMemberRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data anggota keluarga tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err
        row = ProfilKeluarga(
            id_pasien=akun.id_akun,
            nama=data.nama.strip(),
            hubungan=data.hubungan.strip(),
            tanggal_lahir=data.tanggal_lahir,
            jenis_kelamin=data.jenis_kelamin,
            alergi=(data.alergi or "Tidak ada data alergi").strip(),
        )
        db.add(row)
        db.flush()
        write_audit_log(db, akun.id_akun, "ubah", f"profil_keluarga:{row.id_keluarga}", get_client_ip(request), None, row.nama)
        db.commit()
        return JSONResponse(
            {
                "message": f"Profil keluarga '{row.nama}' ditambahkan.",
                "member": {
                    "id_keluarga": row.id_keluarga,
                    "nama": row.nama,
                    "hubungan": row.hubungan,
                    "tanggal_lahir": row.tanggal_lahir.isoformat(),
                    "jenis_kelamin": row.jenis_kelamin,
                    "alergi": row.alergi,
                },
            },
            status_code=201,
        )


async def delete_family_member(request: Request) -> JSONResponse:
    fam_id = int(request.path_params["id_keluarga"])
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err
        row = db.execute(
            select(ProfilKeluarga).where(
                ProfilKeluarga.id_keluarga == fam_id, ProfilKeluarga.id_pasien == akun.id_akun
            )
        ).scalar_one_or_none()
        if not row:
            return JSONResponse({"error": "Profil keluarga tidak ditemukan."}, status_code=404)
        db.delete(row)
        db.commit()
        return JSONResponse({"message": "Profil keluarga dihapus."})


async def revoke_pdp_consent(request: Request) -> JSONResponse:
    """FR-01.11 / SC-01: Record PDP consent revocation (persetujuan.status = 'dicabut')."""
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err
        db.add(
            Persetujuan(
                id_akun=akun.id_akun,
                versi_teks="v1.2",
                waktu=datetime.utcnow(),
                status="dicabut",
            )
        )
        write_audit_log(
            db,
            akun.id_akun,
            "konfigurasi",
            f"persetujuan:{akun.id_akun}",
            get_client_ip(request),
            "status=diberikan",
            "status=dicabut (UU PDP)",
        )
        db.commit()
        return JSONResponse(
            {
                "message": "Pencabutan persetujuan pemrosesan data non-wajib (UU PDP) telah dicatat. RME tetap dipertahankan sesuai Permenkes 24/2022.",
                "user": serialize_account(db, akun),
            }
        )


async def delete_patient_account(request: Request) -> JSONResponse:
    """FR-01.11 / SC-01: Soft-delete patient account while retaining mandatory RME per Permenkes 24/2022."""
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        old_status = akun.status_akun
        akun.status_akun = "dihapus"
        db.add(
            Persetujuan(
                id_akun=akun.id_akun,
                versi_teks="v1.2",
                waktu=datetime.utcnow(),
                status="dicabut",
            )
        )
        write_audit_log(
            db,
            akun.id_akun,
            "hapus",
            f"akun:{akun.id_akun}",
            get_client_ip(request),
            f"status={old_status}",
            "status=dihapus (RME tetap diretensi sesuai regulasi)",
        )
        db.commit()
        resp = JSONResponse(
            {
                "message": "Akun Anda telah dinonaktifkan/dihapus sesuai hak UU PDP. Data RME tetap diretensi secara aman sesuai Permenkes No. 24/2022."
            }
        )
        clear_session_cookie(resp)
        return resp


async def list_addresses(request: Request) -> JSONResponse:
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err
        rows = db.execute(
            select(AlamatPengiriman)
            .where(AlamatPengiriman.id_pasien == akun.id_akun)
            .order_by(AlamatPengiriman.id_alamat.asc())
        ).scalars().all()
        return JSONResponse(
            {
                "addresses": [
                    {
                        "id_alamat": a.id_alamat,
                        "label": a.label,
                        "alamat_lengkap": a.alamat_lengkap,
                        "lintang": float(a.lintang) if a.lintang is not None else None,
                        "bujur": float(a.bujur) if a.bujur is not None else None,
                        "catatan": a.catatan,
                        "telepon_penerima": a.telepon_penerima,
                    }
                    for a in rows
                ]
            }
        )


async def create_address(request: Request) -> JSONResponse:
    try:
        data = AddressCreateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data alamat tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        addr = AlamatPengiriman(
            id_pasien=akun.id_akun,
            label=data.label.strip(),
            alamat_lengkap=data.alamat_lengkap.strip(),
            lintang=Decimal(str(round(data.lintang, 6))) if data.lintang is not None else None,
            bujur=Decimal(str(round(data.bujur, 6))) if data.bujur is not None else None,
            catatan=(data.catatan or "").strip() or None,
            telepon_penerima=data.telepon_penerima.strip(),
        )
        db.add(addr)
        db.flush()
        write_audit_log(
            db, akun.id_akun, "ubah", f"alamat_pengiriman:{addr.id_alamat}", get_client_ip(request), None, addr.label
        )
        db.commit()
        return JSONResponse(
            {
                "message": "Alamat pengiriman ditambahkan.",
                "address": {
                    "id_alamat": addr.id_alamat,
                    "label": addr.label,
                    "alamat_lengkap": addr.alamat_lengkap,
                    "lintang": float(addr.lintang) if addr.lintang is not None else None,
                    "bujur": float(addr.bujur) if addr.bujur is not None else None,
                    "catatan": addr.catatan,
                    "telepon_penerima": addr.telepon_penerima,
                },
            },
            status_code=201,
        )


async def delete_address(request: Request) -> JSONResponse:
    addr_id = int(request.path_params["id_alamat"])
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        addr = db.execute(
            select(AlamatPengiriman).where(
                AlamatPengiriman.id_alamat == addr_id,
                AlamatPengiriman.id_pasien == akun.id_akun,
            )
        ).scalar_one_or_none()
        if not addr:
            return JSONResponse({"error": "Alamat tidak ditemukan."}, status_code=404)

        used = db.execute(
            select(PesananObat).where(PesananObat.id_alamat == addr_id)
        ).scalars().first()
        if used:
            return JSONResponse(
                {"error": "Alamat sudah dipakai pada riwayat pesanan dan tidak dapat dihapus."},
                status_code=409,
            )

        db.delete(addr)
        write_audit_log(
            db, akun.id_akun, "hapus", f"alamat_pengiriman:{addr_id}", get_client_ip(request), addr.label, None
        )
        db.commit()
        return JSONResponse({"message": "Alamat dihapus."})


async def list_notifications(request: Request) -> JSONResponse:
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err
        rows = db.execute(
            select(Notifikasi)
            .where(Notifikasi.id_akun == akun.id_akun)
            .order_by(desc(Notifikasi.waktu))
            .limit(30)
        ).scalars().all()
        prefs = db.execute(
            select(PreferensiNotifikasi).where(PreferensiNotifikasi.id_akun == akun.id_akun)
        ).scalars().all()
        # Ensure mandatory security & payment prefs exist for user (FR-11.6)
        existing_types = {p.jenis for p in prefs}
        added = False
        for req_type in ("keamanan", "pembayaran"):
            if req_type not in existing_types:
                p = PreferensiNotifikasi(id_akun=akun.id_akun, jenis=req_type, kanal="dalam_aplikasi", aktif=True)
                db.add(p)
                added = True
        if added:
            db.commit()
            prefs = db.execute(
                select(PreferensiNotifikasi).where(PreferensiNotifikasi.id_akun == akun.id_akun)
            ).scalars().all()

        return JSONResponse(
            {
                "notifications": [
                    {
                        "id_notifikasi": n.id_notifikasi,
                        "jenis": n.jenis,
                        "isi_singkat": n.isi_singkat,
                        "status_kirim": n.status_kirim,
                        "waktu": n.waktu.strftime("%Y-%m-%d %H:%M"),
                    }
                    for n in rows
                ],
                "preferences": [
                    {
                        "id_preferensi": p.id_preferensi,
                        "jenis": p.jenis,
                        "kanal": p.kanal,
                        "aktif": True if p.jenis in LOCKED_NOTIFICATION_TYPES else p.aktif,
                        "locked": p.jenis in LOCKED_NOTIFICATION_TYPES,
                    }
                    for p in prefs
                ],
            }
        )


async def update_settings(request: Request) -> JSONResponse:
    try:
        data = UpdateSettingsRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Pengaturan tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        if data.bahasa and akun.peran == "pasien":
            prof = db.execute(
                select(ProfilKesehatan).where(ProfilKesehatan.id_akun == akun.id_akun)
            ).scalar_one_or_none()
            if prof:
                prof.bahasa = data.bahasa

        if data.preferensi:
            for item in data.preferensi:
                pref = db.execute(
                    select(PreferensiNotifikasi).where(
                        PreferensiNotifikasi.id_preferensi == item.get("id_preferensi"),
                        PreferensiNotifikasi.id_akun == akun.id_akun,
                    )
                ).scalar_one_or_none()
                if pref:
                    # FR-11.6: Security & payment notifications cannot be disabled
                    if pref.jenis in LOCKED_NOTIFICATION_TYPES:
                        pref.aktif = True
                    else:
                        pref.aktif = bool(item.get("aktif", True))

        db.commit()
        return JSONResponse({"message": "Pengaturan disimpan.", "user": serialize_account(db, akun)})


async def list_transactions(request: Request) -> JSONResponse:
    """Unified patient transaction timeline across Konsultasi, PesananObat, and PesananLab."""
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        filter_type = request.query_params.get("type", "Semua")
        items: list[dict] = []

        # 1. Consultations
        if filter_type in ("Semua", "Konsultasi"):
            q = (
                select(Konsultasi, Akun.nama, Dokter.spesialisasi, Pembayaran, Ulasan)
                .join(Dokter, Dokter.id_akun == Konsultasi.id_dokter)
                .join(Akun, Akun.id_akun == Dokter.id_akun)
                .outerjoin(Pembayaran, Pembayaran.id_konsultasi == Konsultasi.id_konsultasi)
                .outerjoin(Ulasan, Ulasan.id_konsultasi == Konsultasi.id_konsultasi)
            )
            if akun.peran == "pasien":
                q = q.where(Konsultasi.id_pasien == akun.id_akun)
            elif akun.peran == "dokter":
                q = q.where(Konsultasi.id_dokter == akun.id_akun)
            for k, doc_nama, spec, pay, ulasan in db.execute(q.order_by(desc(Konsultasi.waktu_mulai))).all():
                items.append(
                    {
                        "id": k.id_konsultasi,
                        "type": "Konsultasi",
                        "title": f"{k.jenis.upper()} dengan {doc_nama} ({spec})",
                        "date": k.waktu_mulai.strftime("%Y-%m-%d %H:%M"),
                        "amount": float(pay.jumlah if pay else k.biaya),
                        "payment_id": pay.id_pembayaran if pay else None,
                        "payment_ref": pay.referensi_penyedia if pay else "-",
                        "payment_status": pay.status if pay else "menunggu",
                        "status": k.status,
                        "rating": ulasan.peringkat if ulasan else None,
                        "review_text": ulasan.teks if ulasan else None,
                        "tracking_step": None,
                    }
                )

        # 2. Pharmacy orders
        if filter_type in ("Semua", "Obat"):
            q = (
                select(PesananObat, Mitra.nama_mitra, Pembayaran, AlamatPengiriman.label)
                .join(Mitra, Mitra.id_akun == PesananObat.id_mitra)
                .join(AlamatPengiriman, AlamatPengiriman.id_alamat == PesananObat.id_alamat)
                .outerjoin(Pembayaran, Pembayaran.id_pesanan_obat == PesananObat.id_pesanan)
            )
            if akun.peran == "pasien":
                q = q.where(PesananObat.id_pasien == akun.id_akun)
            elif akun.peran == "mitra":
                q = q.where(PesananObat.id_mitra == akun.id_akun)

            step_map = {"diterima": 0, "disiapkan": 1, "dikirim": 2, "selesai": 3, "dibatalkan": -1}
            for po, mitra_nama, pay, addr_label in db.execute(q.order_by(desc(PesananObat.waktu))).all():
                items.append(
                    {
                        "id": po.id_pesanan,
                        "type": "Obat",
                        "title": f"Pesanan Apotek — {mitra_nama} (Ke: {addr_label})",
                        "date": po.waktu.strftime("%Y-%m-%d %H:%M"),
                        "amount": float(pay.jumlah if pay else 0),
                        "payment_id": pay.id_pembayaran if pay else None,
                        "payment_ref": pay.referensi_penyedia if pay else "-",
                        "payment_status": pay.status if pay else "menunggu",
                        "status": po.status,
                        "rating": po.penilaian,
                        "tracking_step": step_map.get(po.status, 0),
                    }
                )

        # 3. Lab & Homecare orders
        if filter_type in ("Semua", "Lab"):
            q = (
                select(PesananLab, Mitra.nama_mitra, Pembayaran)
                .join(Mitra, Mitra.id_akun == PesananLab.id_mitra)
                .outerjoin(Pembayaran, Pembayaran.id_pesanan_lab == PesananLab.id_pesanan_lab)
            )
            if akun.peran == "pasien":
                q = q.where(PesananLab.id_pasien == akun.id_akun)
            elif akun.peran == "mitra":
                q = q.where(PesananLab.id_mitra == akun.id_akun)
            for pl, mitra_nama, pay in db.execute(q.order_by(desc(PesananLab.jadwal))).all():
                items.append(
                    {
                        "id": pl.id_pesanan_lab,
                        "type": "Lab",
                        "title": f"{pl.jenis_tes} — {mitra_nama}",
                        "date": pl.jadwal.strftime("%Y-%m-%d %H:%M"),
                        "amount": float(pay.jumlah if pay else 0),
                        "payment_id": pay.id_pembayaran if pay else None,
                        "payment_ref": pay.referensi_penyedia if pay else "-",
                        "payment_status": pay.status if pay else "menunggu",
                        "status": pl.status,
                        "metode": pl.metode,
                        "rating": None,
                        "tracking_step": None,
                    }
                )

        items.sort(key=lambda x: x["date"], reverse=True)
        return JSONResponse({"transactions": items})


async def download_payment_receipt_pdf(request: Request) -> Response:
    """FR-09.7 / NFR-21: Download official Payment Receipt PDF."""
    ref_or_id = request.path_params["ref"]
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        pay = db.execute(
            select(Pembayaran).where(Pembayaran.referensi_penyedia == ref_or_id)
        ).scalar_one_or_none()
        if not pay:
            try:
                import uuid as _uuid
                _uuid.UUID(ref_or_id)
                pay = db.execute(
                    select(Pembayaran).where(Pembayaran.id_pembayaran == ref_or_id)
                ).scalar_one_or_none()
            except ValueError:
                pay = None
        if not pay:
            return JSONResponse({"error": "Transaksi pembayaran tidak ditemukan."}, status_code=404)
        if akun.peran == "pasien" and pay.id_pasien != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        pas_akun = db.execute(select(Akun).where(Akun.id_akun == pay.id_pasien)).scalar_one()
        layanan_desc = pay.jenis_referensi.upper()
        if pay.id_konsultasi:
            kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == pay.id_konsultasi)).scalar_one_or_none()
            if kons:
                doc = db.execute(select(Akun).where(Akun.id_akun == kons.id_dokter)).scalar_one_or_none()
                layanan_desc = f"Konsultasi {kons.jenis.upper()} dengan {doc.nama if doc else 'Dokter'}"
        elif pay.id_pesanan_obat:
            po = db.execute(select(PesananObat).where(PesananObat.id_pesanan == pay.id_pesanan_obat)).scalar_one_or_none()
            if po:
                mit = db.execute(select(Mitra).where(Mitra.id_akun == po.id_mitra)).scalar_one_or_none()
                layanan_desc = f"Pesanan Obat Farmasi ({mit.nama_mitra if mit else 'Apotek Mitra'})"
        elif pay.id_pesanan_lab:
            pl = db.execute(select(PesananLab).where(PesananLab.id_pesanan_lab == pay.id_pesanan_lab)).scalar_one_or_none()
            if pl:
                layanan_desc = f"Layanan Laboratorium / Homecare: {pl.jenis_tes}"

        pdf_bytes = build_pdf_bytes(
            title="BUKTI PEMBAYARAN RESMI (RECEIPT)",
            subtitle="PT Media Dokter Investama — Halodoc MMIS Payment Gateway",
            doc_number=pay.referensi_penyedia,
            lines=[
                "## Detail Transaksi",
                f"ID Pembayaran        : {pay.id_pembayaran}",
                f"Referensi Penyedia   : {pay.referensi_penyedia}",
                f"Nama Pasien          : {pas_akun.nama} ({pas_akun.nomor_ponsel})",
                f"Jenis Layanan        : {layanan_desc}",
                f"Status Pembayaran    : {pay.status.upper()}",
                f"Waktu Bayar          : {pay.waktu_bayar.strftime('%Y-%m-%d %H:%M UTC') if pay.waktu_bayar else '-'}",
                "",
                "## Rincian Nominal (IDR)",
                f"Total Dibayarkan     : Rp {int(pay.jumlah):,}".replace(",", "."),
                "",
                "Catatan Keamanan (FR-09.2): Sistem tidak menyimpan nomor kartu kredit atau kode CVV.",
                "Bukti pembayaran ini sah tanpa tanda tangan basah.",
            ],
        )
        write_audit_log(db, akun.id_akun, "akses", f"pembayaran_receipt:{pay.id_pembayaran}", get_client_ip(request))
        db.commit()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="Bukti_Bayar_{pay.referensi_penyedia}.pdf"'},
        )


routes = [
    Route("/api/profile", get_profile, methods=["GET"]),
    Route("/api/profile/metrics", update_metrics, methods=["PUT"]),
    Route("/api/profile/reminders", update_reminders, methods=["PUT"]),
    Route("/api/profile/settings", update_settings, methods=["PUT"]),
    Route("/api/profile/family", list_family_members, methods=["GET"]),
    Route("/api/profile/family", add_family_member, methods=["POST"]),
    Route("/api/profile/family/{id_keluarga:int}", delete_family_member, methods=["DELETE"]),
    Route("/api/profile/consent/revoke", revoke_pdp_consent, methods=["POST"]),
    Route("/api/profile/account", delete_patient_account, methods=["DELETE"]),
    Route("/api/addresses", list_addresses, methods=["GET"]),
    Route("/api/addresses", create_address, methods=["POST"]),
    Route("/api/addresses/{id_alamat:int}", delete_address, methods=["DELETE"]),
    Route("/api/notifications", list_notifications, methods=["GET"]),
    Route("/api/transactions", list_transactions, methods=["GET"]),
    Route("/api/payments/{ref}/receipt.pdf", download_payment_receipt_pdf, methods=["GET"]),
]
