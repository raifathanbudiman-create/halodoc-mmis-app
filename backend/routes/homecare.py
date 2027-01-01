"""Homecare, Lab Orders (UC08), Lab Partner Selection (FR-08.3), PDF BLOB Validation/Malware Scan (FR-08.5),
Auto-Link to RME (FR-08.6), & SHA-256 Read Integrity Check (REL-04)."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import desc, select
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from backend.config import MAX_UPLOAD_SIZE_BYTES
from backend.database import get_db
from backend.models import (
    Akun,
    EntriRME,
    HasilLab,
    Konsultasi,
    LayananHomecare,
    Mitra,
    Pembayaran,
    PesananLab,
)
from backend.pdf_utils import validate_pdf_bytes
from backend.schemas import LabOrderCreateRequest, LabStatusUpdateRequest
from backend.security import (
    get_client_ip,
    require_auth,
    write_audit_log,
    write_notification,
)


async def list_lab_mitras(request: Request) -> JSONResponse:
    """FR-08.3: List active partner laboratories."""
    with get_db() as db:
        _, err = require_auth(request, db)
        if err:
            return err
        rows = db.execute(
            select(Mitra, Akun)
            .join(Akun, Akun.id_akun == Mitra.id_akun)
            .where(Mitra.jenis == "laboratorium", Mitra.status_aktif == True, Akun.status_akun == "aktif")  # noqa: E712
            .order_by(Mitra.nama_mitra.asc())
        ).all()
        return JSONResponse(
            {
                "mitras": [
                    {
                        "id_mitra": m.id_akun,
                        "nama_mitra": m.nama_mitra,
                    }
                    for m, _a in rows
                ]
            }
        )


async def list_services(request: Request) -> JSONResponse:
    grup = request.query_params.get("grup")
    with get_db() as db:
        _, err = require_auth(request, db)
        if err:
            return err

        q = select(LayananHomecare).order_by(LayananHomecare.id_layanan.asc())
        if grup:
            q = q.where(LayananHomecare.grup == grup)
        rows = db.execute(q).scalars().all()
        return JSONResponse(
            {
                "services": [
                    {
                        "id": s.id_layanan,
                        "grup": s.grup,
                        "type": s.tipe,
                        "name": s.nama_layanan,
                        "price": float(s.harga),
                        "duration": s.durasi_info,
                        "homeVisit": s.kunjungan_rumah,
                        "provider": s.penyedia,
                        "address": s.alamat_penyedia,
                        "distanceKm": float(s.jarak_km) if s.jarak_km is not None else None,
                        "rating": float(s.rating) if s.rating is not None else None,
                        "haloAssist": s.halo_assist,
                        "specialties": json.loads(s.spesialisasi_json or "[]"),
                        "desc": s.deskripsi,
                        "prepInfo": (
                            "Puasa 8–10 jam sebelum pengambilan sampel darah (air putih diperbolehkan)."
                            if ("darah" in s.nama_layanan.lower() or "lipid" in s.nama_layanan.lower() or "check" in s.nama_layanan.lower() or "lab" in s.tipe.lower())
                            else "Pastikan kondisi tubuh cukup istirahat dan siapkan identitas pasien."
                        ),
                        "badge": s.badge,
                    }
                    for s in rows
                ]
            }
        )


async def book_lab_service(request: Request) -> JSONResponse:
    try:
        data = LabOrderCreateRequest(**(await request.json()))
        jadwal_dt = datetime.fromisoformat(f"{data.tanggal}T{data.jam}:00")
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Jadwal atau layanan tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        svc = db.execute(
            select(LayananHomecare).where(LayananHomecare.id_layanan == data.id_layanan)
        ).scalar_one_or_none()
        if not svc:
            return JSONResponse({"error": "Layanan tidak ditemukan."}, status_code=404)

        mitra_id = data.id_mitra or svc.id_mitra_default
        if mitra_id:
            m_check = db.execute(
                select(Mitra).where(Mitra.id_akun == mitra_id, Mitra.jenis == "laboratorium", Mitra.status_aktif == True)  # noqa: E712
            ).scalar_one_or_none()
            if not m_check:
                mitra_id = None
        if not mitra_id:
            lab_m = db.execute(select(Mitra).where(Mitra.jenis == "laboratorium", Mitra.status_aktif == True)).scalars().first()  # noqa: E712
            mitra_id = lab_m.id_akun

        now = datetime.utcnow()
        order = PesananLab(
            id_pasien=akun.id_akun,
            id_dokter=data.id_dokter,
            id_mitra=mitra_id,
            jenis_tes=svc.nama_layanan[:150],
            jadwal=jadwal_dt,
            metode="kunjungan" if svc.grup == "offline" else data.metode,
            status="dijadwalkan",
        )
        db.add(order)
        db.flush()

        pay_ref = f"PAY-LAB-{uuid.uuid4().hex[:8].upper()}"
        db.add(
            Pembayaran(
                id_pasien=akun.id_akun,
                jenis_referensi="lab",
                id_pesanan_lab=order.id_pesanan_lab,
                jumlah=svc.harga,
                status="berhasil",
                referensi_penyedia=pay_ref,
                batas_waktu=now + timedelta(minutes=15),
                waktu_bayar=now,
            )
        )
        write_notification(
            db,
            akun.id_akun,
            "lab",
            f"Layanan {svc.nama_layanan[:80]} terjadwal pada {data.tanggal} {data.jam}.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"pesanan_lab:{order.id_pesanan_lab}",
            get_client_ip(request),
            None,
            f"layanan={svc.id_layanan},metode={order.metode},mitra={mitra_id},bayar={pay_ref}",
        )
        db.commit()
        return JSONResponse(
            {
                "message": "Pemesanan layanan Homecare/Lab berhasil dijadwalkan!",
                "id_pesanan_lab": order.id_pesanan_lab,
                "payment_ref": pay_ref,
            },
            status_code=201,
        )


async def list_lab_orders(request: Request) -> JSONResponse:
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "mitra", "admin", "dokter"])
        if err:
            return err

        q = (
            select(PesananLab, Akun.nama, Mitra.nama_mitra, Pembayaran)
            .join(Akun, Akun.id_akun == PesananLab.id_pasien)
            .join(Mitra, Mitra.id_akun == PesananLab.id_mitra)
            .outerjoin(Pembayaran, Pembayaran.id_pesanan_lab == PesananLab.id_pesanan_lab)
        )
        if akun.peran == "pasien":
            q = q.where(PesananLab.id_pasien == akun.id_akun)
        elif akun.peran == "mitra":
            q = q.where(PesananLab.id_mitra == akun.id_akun)

        rows = db.execute(q.order_by(desc(PesananLab.jadwal)).limit(50)).all()
        out = []
        for pl, pas_nama, mitra_nama, pay in rows:
            hasil = db.execute(
                select(HasilLab)
                .where(HasilLab.id_pesanan_lab == pl.id_pesanan_lab, HasilLab.status == "berlaku")
                .order_by(desc(HasilLab.versi))
            ).scalars().first()
            out.append(
                {
                    "id_pesanan_lab": pl.id_pesanan_lab,
                    "nama_pasien": pas_nama,
                    "nama_mitra": mitra_nama,
                    "jenis_tes": pl.jenis_tes,
                    "jadwal": pl.jadwal.strftime("%Y-%m-%d %H:%M"),
                    "metode": pl.metode,
                    "status": pl.status,
                    "total": float(pay.jumlah) if pay else 0,
                    "hasil_lab": (
                        {
                            "id_hasil": hasil.id_hasil,
                            "id_entri_rme": hasil.id_entri_rme,
                            "hash_sha256": hasil.hash_sha256,
                            "versi": hasil.versi,
                            "tanggal_pemeriksaan": hasil.tanggal_pemeriksaan.isoformat(),
                            "download_url": f"/api/lab/results/{hasil.id_hasil}/pdf",
                        }
                        if hasil
                        else None
                    ),
                }
            )
        return JSONResponse({"lab_orders": out})


async def update_lab_status(request: Request) -> JSONResponse:
    lab_id = request.path_params["id_pesanan_lab"]
    try:
        data = LabStatusUpdateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Status lab tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["mitra", "admin"])
        if err:
            return err

        pl = db.execute(select(PesananLab).where(PesananLab.id_pesanan_lab == lab_id)).scalar_one_or_none()
        if not pl:
            return JSONResponse({"error": "Pesanan lab tidak ditemukan."}, status_code=404)
        if akun.peran == "mitra" and pl.id_mitra != akun.id_akun:
            return JSONResponse({"error": "Pesanan ini milik laboratorium lain."}, status_code=403)

        old = pl.status
        pl.status = data.status
        write_notification(
            db, pl.id_pasien, "lab", f"Status pemeriksaan lab Anda diperbarui: {data.status}."
        )
        write_audit_log(
            db, akun.id_akun, "ubah", f"pesanan_lab:{pl.id_pesanan_lab}", get_client_ip(request), old, data.status
        )
        db.commit()
        return JSONResponse({"message": "Status pesanan lab diperbarui.", "status": pl.status})


async def upload_lab_result_pdf(request: Request) -> JSONResponse:
    """Lab Mitra uploads PDF result stored in `hasil_lab` BLOB with %PDF- & malware check (FR-08.5),
    SHA-256 hash, versioning, and auto-link to latest RME entry (FR-08.6)."""
    lab_id = request.path_params["id_pesanan_lab"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["mitra", "admin"])
        if err:
            return err

        pl = db.execute(select(PesananLab).where(PesananLab.id_pesanan_lab == lab_id)).scalar_one_or_none()
        if not pl:
            return JSONResponse({"error": "Pesanan lab tidak ditemukan."}, status_code=404)

        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"error": "File PDF hasil lab wajib dilampirkan."}, status_code=400)

        pdf_bytes = await upload.read()
        if len(pdf_bytes) == 0 or len(pdf_bytes) > MAX_UPLOAD_SIZE_BYTES:
            return JSONResponse({"error": "Ukuran PDF tidak valid (maks. 20 MB)."}, status_code=400)

        # FR-08.5: Strict %PDF- header + EICAR malware validation
        ok, err_msg = validate_pdf_bytes(pdf_bytes)
        if not ok:
            write_audit_log(db, akun.id_akun, "akses", f"lab_pdf_rejected:{lab_id}", get_client_ip(request), None, err_msg)
            db.commit()
            return JSONResponse({"error": err_msg}, status_code=400)

        # Mark previous version as digantikan (FR-08.8)
        prev = db.execute(
            select(HasilLab)
            .where(HasilLab.id_pesanan_lab == lab_id, HasilLab.status == "berlaku")
            .order_by(desc(HasilLab.versi))
        ).scalars().first()
        next_versi = 1
        if prev:
            prev.status = "digantikan"
            next_versi = prev.versi + 1

        # FR-08.6: Automatically link lab result to patient's latest RME entry
        latest_rme = db.execute(
            select(EntriRME.id_entri)
            .join(Konsultasi, Konsultasi.id_konsultasi == EntriRME.id_konsultasi)
            .where(Konsultasi.id_pasien == pl.id_pasien)
            .order_by(desc(EntriRME.waktu_dibuat))
        ).scalars().first()

        digest = hashlib.sha256(pdf_bytes).hexdigest()
        hasil = HasilLab(
            id_pesanan_lab=lab_id,
            id_entri_rme=latest_rme,
            berkas_pdf=pdf_bytes,
            hash_sha256=digest,
            versi=next_versi,
            status="berlaku",
            tanggal_pemeriksaan=date.today(),
        )
        db.add(hasil)
        pl.status = "hasil_terbit"
        write_notification(
            db, pl.id_pasien, "lab", "Hasil pemeriksaan laboratorium PDF Anda telah terbit dan ditautkan ke RME."
        )
        write_audit_log(
            db, akun.id_akun, "ubah", f"hasil_lab:{hasil.id_hasil}", get_client_ip(request), None, f"versi={next_versi},rme={latest_rme or '-'},sha256={digest[:12]}"
        )
        db.commit()
        return JSONResponse(
            {
                "message": "Hasil lab PDF berhasil diunggah, diverifikasi SHA-256 & ditautkan ke RME.",
                "id_hasil": hasil.id_hasil,
                "id_entri_rme": latest_rme,
                "versi": next_versi,
                "hash_sha256": digest,
            },
            status_code=201,
        )


async def download_lab_result_pdf(request: Request) -> Response:
    hasil_id = request.path_params["id_hasil"]
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        hasil = db.execute(select(HasilLab).where(HasilLab.id_hasil == hasil_id)).scalar_one_or_none()
        if not hasil:
            return JSONResponse({"error": "Hasil lab tidak ditemukan."}, status_code=404)

        pl = db.execute(
            select(PesananLab).where(PesananLab.id_pesanan_lab == hasil.id_pesanan_lab)
        ).scalar_one()
        if akun.peran == "pasien" and pl.id_pasien != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)
        if akun.peran == "mitra" and pl.id_mitra != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        # REL-04 / NFR-36: Verify SHA-256 integrity on BLOB read
        actual_digest = hashlib.sha256(hasil.berkas_pdf).hexdigest()
        if actual_digest != hasil.hash_sha256:
            write_audit_log(db, akun.id_akun, "akses", f"integrity_mismatch:hasil_lab:{hasil.id_hasil}", get_client_ip(request), hasil.hash_sha256, actual_digest)
            db.commit()
            return JSONResponse({"error": "Insiden integritas BLOB PDF terdeteksi (hash SHA-256 tidak cocok)."}, status_code=500)

        write_audit_log(db, akun.id_akun, "akses", f"hasil_lab:{hasil.id_hasil}", get_client_ip(request))
        db.commit()
        return Response(
            content=hasil.berkas_pdf,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="hasil_lab_{hasil.id_hasil[:8]}.pdf"'},
        )


routes = [
    Route("/api/lab/mitra", list_lab_mitras, methods=["GET"]),
    Route("/api/homecare/services", list_services, methods=["GET"]),
    Route("/api/lab/orders", list_lab_orders, methods=["GET"]),
    Route("/api/lab/orders", book_lab_service, methods=["POST"]),
    Route("/api/lab/orders/{id_pesanan_lab}/status", update_lab_status, methods=["PATCH"]),
    Route("/api/lab/orders/{id_pesanan_lab}/result", upload_lab_result_pdf, methods=["POST"]),
    Route("/api/lab/results/{id_hasil}/pdf", download_lab_result_pdf, methods=["GET"]),
]
