"""Pharmacy catalog, partner pharmacies (FR-07.1), physical/electronic prescriptions & PDF (UC06),
checkout, patient cancel-before-prepared + refund (FR-07.3), & order tracking (UC07)."""
from __future__ import annotations

import json
import mimetypes
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import desc, select
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from backend.config import MAX_UPLOAD_SIZE_BYTES, UPLOAD_DIR
from backend.database import get_db
from backend.models import (
    Akun,
    AlamatPengiriman,
    DetailPesananObat,
    Dokter,
    ItemResep,
    Konsultasi,
    Mitra,
    Pembayaran,
    PesananObat,
    ProdukFarmasi,
    ProfilKesehatan,
    Resep,
)
from backend.pdf_utils import build_pdf_bytes, scan_malware_bytes
from backend.schemas import PharmacyCheckoutRequest, RateOrderRequest, UpdateOrderStatusRequest
from backend.security import (
    get_client_ip,
    require_auth,
    write_audit_log,
    write_notification,
)

PHARMACY_CATEGORIES = [
    {"id": "all", "name": "Semua Produk", "sub": []},
    {"id": "obat", "name": "Obat & Perawatan", "sub": ["Demam & Nyeri", "Batuk & Flu", "Pencernaan", "P3K"]},
    {"id": "weight", "name": "Weight Management", "sub": ["Kontrol Asupan", "Olahraga & Pendukung", "Diet Sehat", "Paket Hemat"]},
    {"id": "murah", "name": "Pasti Murah", "sub": ["Serba di bawah 20rb", "Hemat Borongan"]},
    {"id": "mental", "name": "Kesehatan Mental & Tidur", "sub": ["Suplemen Relaksasi", "Tidur Berkualitas"]},
    {"id": "susu", "name": "Susu & Nutrisi", "sub": ["Susu Dewasa", "Nutrisi Anak"]},
]

MAX_PHYS_RX_BYTES = 10 * 1024 * 1024  # 10 MB per FR-06.6


def _find_physical_rx_file(rx_id: str) -> Path | None:
    rx_dir = UPLOAD_DIR / "prescriptions"
    if not rx_dir.exists():
        return None
    matches = list(rx_dir.glob(f"{rx_id}_*"))
    return matches[0] if matches else None


async def list_pharmacy_mitras(request: Request) -> JSONResponse:
    """FR-07.1: List active partner pharmacies sorted by availability."""
    with get_db() as db:
        _, err = require_auth(request, db)
        if err:
            return err
        rows = db.execute(
            select(Mitra, Akun)
            .join(Akun, Akun.id_akun == Mitra.id_akun)
            .where(Mitra.jenis == "apotek", Mitra.status_aktif == True, Akun.status_akun == "aktif")  # noqa: E712
            .order_by(Mitra.nama_mitra.asc())
        ).all()
        return JSONResponse(
            {
                "mitras": [
                    {
                        "id_mitra": m.id_akun,
                        "nama_mitra": m.nama_mitra,
                        "jarak_estimasi_km": round(1.2 + idx * 1.4, 1),
                        "eta_menit": 25 + idx * 10,
                    }
                    for idx, (m, _a) in enumerate(rows)
                ]
            }
        )


async def list_products(request: Request) -> JSONResponse:
    q = (request.query_params.get("q") or "").strip().lower()
    cat = (request.query_params.get("category") or "all").strip().lower()
    tag = (request.query_params.get("tag") or "Semua").strip()

    with get_db() as db:
        _, err = require_auth(request, db)
        if err:
            return err

        rows = db.execute(select(ProdukFarmasi).order_by(ProdukFarmasi.id_produk.asc())).scalars().all()
        products = []
        for p in rows:
            tags = json.loads(p.tags_json or "[]")
            if cat != "all":
                if cat == "murah":
                    if "Pasti Murah" not in tags and "Serba di bawah 20rb" not in tags:
                        continue
                elif p.kategori != cat:
                    continue
            if tag != "Semua" and tag not in tags:
                continue
            if q and q not in p.nama_produk.lower() and q not in p.deskripsi.lower():
                continue
            products.append(
                {
                    "id": p.id_produk,
                    "name": p.nama_produk,
                    "category": p.kategori,
                    "tags": tags,
                    "unit": p.satuan,
                    "price": float(p.harga),
                    "originalPrice": float(p.harga_asli),
                    "requiresPrescription": p.wajib_resep,
                    "badge": p.badge,
                    "stock": p.stok,
                    "description": p.deskripsi,
                    "color": p.warna,
                    "id_mitra_default": p.id_mitra_default,
                }
            )
        return JSONResponse({"categories": PHARMACY_CATEGORIES, "products": products})


async def list_prescriptions(request: Request) -> JSONResponse:
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        q = select(Resep).outerjoin(Konsultasi, Konsultasi.id_konsultasi == Resep.id_konsultasi)
        if akun.peran == "pasien":
            q = q.where(
                (Konsultasi.id_pasien == akun.id_akun)
                | (Resep.kode_verifikasi.like(f"FISIK-{akun.id_akun[:8]}%"))
            )
        elif akun.peran == "dokter":
            q = q.where(Konsultasi.id_dokter == akun.id_akun)
        elif akun.peran == "mitra":
            mitra = db.execute(select(Mitra).where(Mitra.id_akun == akun.id_akun)).scalar_one_or_none()
            if not mitra or mitra.jenis != "apotek":
                return JSONResponse({"prescriptions": []})

        rx_rows = db.execute(q.order_by(desc(Resep.tanggal_terbit)).limit(50)).scalars().all()
        today = date.today()
        changed_expiry = False
        out = []
        for rx in rx_rows:
            expires = rx.tanggal_terbit + timedelta(days=rx.masa_berlaku)
            # FR-06.8: Automatically mark expired prescriptions
            if today > expires and rx.status in ("terbit", "diteruskan"):
                rx.status = "kedaluwarsa"
                changed_expiry = True

            items = db.execute(select(ItemResep).where(ItemResep.id_resep == rx.id_resep)).scalars().all()
            doc_name = "Resep Luar / Fisik"
            if rx.id_konsultasi:
                doc_akun = db.execute(
                    select(Akun)
                    .join(Konsultasi, Konsultasi.id_dokter == Akun.id_akun)
                    .where(Konsultasi.id_konsultasi == rx.id_konsultasi)
                ).scalar_one_or_none()
                if doc_akun:
                    doc_name = doc_akun.nama

            phys_file = _find_physical_rx_file(rx.id_resep) if rx.sumber == "fisik" else None
            out.append(
                {
                    "id_resep": rx.id_resep,
                    "sumber": rx.sumber,
                    "tanggal_terbit": rx.tanggal_terbit.isoformat(),
                    "berlaku_hingga": expires.isoformat(),
                    "expired": today > expires or rx.status == "kedaluwarsa",
                    "status": rx.status,
                    "kode_verifikasi": rx.kode_verifikasi,
                    "nama_dokter": doc_name,
                    "pdf_url": f"/api/prescriptions/{rx.id_resep}/pdf",
                    "file_url": f"/api/prescriptions/{rx.id_resep}/file" if phys_file else None,
                    "items": [
                        {
                            "id_item": it.id_item,
                            "nama_obat": it.nama_obat,
                            "bentuk_sediaan": it.bentuk_sediaan,
                            "kekuatan": it.kekuatan,
                            "dosis": it.dosis,
                            "aturan_pakai": it.aturan_pakai,
                            "jumlah": it.jumlah,
                            "durasi": it.durasi,
                        }
                        for it in items
                    ],
                }
            )
        if changed_expiry:
            db.commit()
        return JSONResponse({"prescriptions": out})


async def download_prescription_pdf(request: Request) -> Response:
    """FR-06.2 / FR-06.5 / NFR-21: Download official Prescription PDF with Doctor STR/SIP & Verification Code."""
    rx_id = request.path_params["id_resep"]
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        rx = db.execute(select(Resep).where(Resep.id_resep == rx_id)).scalar_one_or_none()
        if not rx:
            return JSONResponse({"error": "Resep tidak ditemukan."}, status_code=404)

        items = db.execute(select(ItemResep).where(ItemResep.id_resep == rx.id_resep)).scalars().all()
        doc_name, doc_str, doc_sip, pas_name = "Resep Luar / Fisik", "-", "-", akun.nama
        if rx.id_konsultasi:
            kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == rx.id_konsultasi)).scalar_one_or_none()
            if kons:
                if akun.peran == "pasien" and kons.id_pasien != akun.id_akun:
                    return JSONResponse({"error": "Akses ditolak."}, status_code=403)
                d_akun = db.execute(select(Akun).where(Akun.id_akun == kons.id_dokter)).scalar_one_or_none()
                dok = db.execute(select(Dokter).where(Dokter.id_akun == kons.id_dokter)).scalar_one_or_none()
                p_akun = db.execute(select(Akun).where(Akun.id_akun == kons.id_pasien)).scalar_one_or_none()
                if d_akun:
                    doc_name = d_akun.nama
                if dok:
                    doc_str, doc_sip = dok.nomor_str, dok.nomor_sip
                if p_akun:
                    pas_name = p_akun.nama

        expires = rx.tanggal_terbit + timedelta(days=rx.masa_berlaku)
        lines = [
            "## Identitas Penerbit & Pasien",
            f"Kode Verifikasi  : {rx.kode_verifikasi}",
            f"Sumber Resep     : {rx.sumber.upper()}   |   Status: {rx.status.upper()}",
            f"Tanggal Terbit   : {rx.tanggal_terbit.isoformat()}   |   Berlaku s.d.: {expires.isoformat()}",
            f"Dokter Penerbit  : {doc_name}",
            f"Nomor STR / SIP  : {doc_str} / {doc_sip}",
            f"Nama Pasien      : {pas_name}",
            "",
            "## Daftar Obat (R/)",
        ]
        for idx, it in enumerate(items, 1):
            lines.append(f"{idx}. {it.nama_obat} ({it.bentuk_sediaan}, {it.kekuatan or '-'}) — Jumlah: {it.jumlah} | Durasi: {it.durasi} hari")
            lines.append(f"   Dosis: {it.dosis}  |  Aturan Pakai: {it.aturan_pakai}")

        lines.append("")
        lines.append("Tanda Tangan Elektronik Terverifikasi Halodoc MMIS (FR-06.2). Resep hanya dapat ditebus sebelum tanggal kedaluwarsa.")

        pdf_bytes = build_pdf_bytes(
            title="RESEP ELEKTRONIK RESMI (E-PRESCRIPTION)",
            subtitle="Sah untuk penebusan di Apotek Mitra Halodoc MMIS",
            doc_number=rx.kode_verifikasi,
            lines=lines,
        )
        write_audit_log(db, akun.id_akun, "akses", f"resep_pdf:{rx.id_resep}", get_client_ip(request))
        db.commit()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="Resep_{rx.kode_verifikasi}.pdf"'},
        )


async def view_physical_prescription_file(request: Request):
    """FR-06.7: Pharmacist/Patient/Admin views uploaded physical prescription at full resolution."""
    rx_id = request.path_params["id_resep"]
    with get_db() as db:
        _, err = require_auth(request, db, allowed_roles=["pasien", "mitra", "admin"])
        if err:
            return err
        fpath = _find_physical_rx_file(rx_id)
        if not fpath or not fpath.exists():
            return JSONResponse({"error": "File resep fisik tidak ditemukan."}, status_code=404)
        mime, _ = mimetypes.guess_type(str(fpath))
        return FileResponse(fpath, media_type=mime or "image/jpeg")


async def upload_physical_prescription(request: Request) -> JSONResponse:
    """Patient uploads a physical prescription photo/PDF for pharmacist verification (UC06 / FR-06.6)."""
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        form = await request.form()
        upload = form.get("file")
        notes = str(form.get("notes") or "").strip()

        filename = "resep-fisik.jpg"
        file_bytes = None
        if upload is not None and hasattr(upload, "read"):
            file_bytes = await upload.read()
            if len(file_bytes) > MAX_PHYS_RX_BYTES:
                return JSONResponse({"error": "Ukuran file resep fisik maksimal 10 MB (FR-06.6)."}, status_code=400)
            clean, mal_msg = scan_malware_bytes(file_bytes)
            if not clean:
                return JSONResponse({"error": mal_msg}, status_code=400)
            filename = getattr(upload, "filename", "resep-fisik.jpg") or "resep-fisik.jpg"

        code = f"FISIK-{akun.id_akun[:8]}-{uuid.uuid4().hex[:5].upper()}"
        rx = Resep(
            id_konsultasi=None,
            sumber="fisik",
            tanggal_terbit=date.today(),
            masa_berlaku=14,
            status="terbit",
            kode_verifikasi=code,
        )
        db.add(rx)
        db.flush()

        if file_bytes:
            rx_dir = UPLOAD_DIR / "prescriptions"
            rx_dir.mkdir(parents=True, exist_ok=True)
            safe_name = Path(filename).name.replace(" ", "_")
            (rx_dir / f"{rx.id_resep}_{safe_name}").write_bytes(file_bytes)

        db.add(
            ItemResep(
                id_resep=rx.id_resep,
                nama_obat=notes or f"Verifikasi Resep Fisik ({filename})",
                bentuk_sediaan="Resep Fisik",
                kekuatan="-",
                dosis="Sesuai verifikasi apoteker",
                aturan_pakai="Menunggu pembacaan apoteker mitra",
                jumlah=1,
                durasi=7,
            )
        )
        write_notification(
            db,
            akun.id_akun,
            "resep",
            f"Resep fisik ({code}) telah masuk ke antrean verifikasi Apoteker Mitra.",
        )
        write_audit_log(
            db, akun.id_akun, "ubah", f"resep:{rx.id_resep}", get_client_ip(request), None, f"sumber=fisik,file={filename}"
        )
        db.commit()
        return JSONResponse(
            {
                "message": "Resep fisik berhasil diunggah ke antrean Apoteker Mitra!",
                "id_resep": rx.id_resep,
                "kode_verifikasi": code,
            },
            status_code=201,
        )


async def verify_prescription(request: Request) -> JSONResponse:
    """Pharmacist (Mitra Apotek) or Admin verifies a prescription with optional rejection reason (UC06 / FR-06.7)."""
    rx_id = request.path_params["id_resep"]
    body = await request.json()
    readable = bool(body.get("readable", True))
    alasan = str(body.get("alasan") or "").strip()

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["mitra", "admin"])
        if err:
            return err

        rx = db.execute(select(Resep).where(Resep.id_resep == rx_id)).scalar_one_or_none()
        if not rx:
            return JSONResponse({"error": "Resep tidak ditemukan."}, status_code=404)

        old_status = rx.status
        rx.status = "diteruskan" if readable else "kedaluwarsa"

        # Notify patient if physical/electronic prescription owner can be resolved
        patient_id = None
        if rx.id_konsultasi:
            kons = db.execute(select(Konsultasi).where(Konsultasi.id_konsultasi == rx.id_konsultasi)).scalar_one_or_none()
            if kons:
                patient_id = kons.id_pasien
        elif rx.kode_verifikasi.startswith("FISIK-"):
            prefix = rx.kode_verifikasi.split("-")[1]
            for pid in db.execute(select(Akun.id_akun).where(Akun.peran == "pasien")).scalars().all():
                if str(pid).startswith(prefix):
                    patient_id = pid
                    break

        if patient_id:
            if readable:
                write_notification(
                    db, patient_id, "resep", f"Resep {rx.kode_verifikasi} terverifikasi terbaca oleh Apoteker dan siap ditebus."
                )
            else:
                reason_txt = f" Alasan: {alasan[:70]}." if alasan else " Mohon unggah ulang foto yang lebih jelas."
                write_notification(
                    db, patient_id, "resep", f"Resep {rx.kode_verifikasi} tidak terbaca.{reason_txt}"
                )

        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"resep:{rx.id_resep}",
            get_client_ip(request),
            f"status={old_status}",
            f"status={rx.status} readable={readable} alasan={alasan or '-'}",
        )
        db.commit()
        return JSONResponse(
            {
                "message": "Resep diverifikasi dan diteruskan ke pemrosesan apotek."
                if readable
                else f"Resep ditandai tidak terbaca ({alasan or 'unggah ulang diperlukan'}). Pasien telah diberitahu.",
                "status": rx.status,
            }
        )


async def checkout_pharmacy(request: Request) -> JSONResponse:
    """Atomic pharmacy checkout: validates stock & rx expiry, selects partner pharmacy, creates pesanan_obat + pembayaran."""
    try:
        data = PharmacyCheckoutRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data checkout tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        addr = db.execute(
            select(AlamatPengiriman).where(
                AlamatPengiriman.id_alamat == data.id_alamat,
                AlamatPengiriman.id_pasien == akun.id_akun,
            )
        ).scalar_one_or_none()
        if not addr:
            return JSONResponse({"error": "Alamat pengiriman tidak ditemukan."}, status_code=404)

        subtotal = Decimal("0")
        resolved_items: list[tuple[ProdukFarmasi, int]] = []
        mitra_id = data.id_mitra
        needs_rx = False

        if mitra_id:
            m_check = db.execute(
                select(Mitra).where(Mitra.id_akun == mitra_id, Mitra.jenis == "apotek", Mitra.status_aktif == True)  # noqa: E712
            ).scalar_one_or_none()
            if not m_check:
                return JSONResponse({"error": "Apotek mitra terpilih tidak aktif atau tidak ditemukan."}, status_code=404)

        for item in data.items:
            prod = db.execute(
                select(ProdukFarmasi).where(ProdukFarmasi.id_produk == item.id_produk)
            ).scalar_one_or_none()
            if not prod:
                return JSONResponse({"error": f"Produk {item.id_produk} tidak ditemukan."}, status_code=404)
            if prod.stok < item.qty:
                return JSONResponse(
                    {"error": f"Stok {prod.nama_produk} tidak mencukupi (tersisa {prod.stok})."},
                    status_code=409,
                )
            if prod.wajib_resep:
                needs_rx = True
            subtotal += prod.harga * item.qty
            resolved_items.append((prod, item.qty))
            if not mitra_id and prod.id_mitra_default:
                mitra_id = prod.id_mitra_default

        if not mitra_id:
            mitra = db.execute(select(Mitra).where(Mitra.jenis == "apotek", Mitra.status_aktif == True)).scalars().first()  # noqa: E712
            mitra_id = mitra.id_akun

        # Validate prescription (including FR-06.8 expiry check!)
        rx_id = data.id_resep
        if rx_id:
            rx_obj = db.execute(select(Resep).where(Resep.id_resep == rx_id)).scalar_one_or_none()
            if not rx_obj:
                return JSONResponse({"error": "Resep tidak ditemukan."}, status_code=404)
            if rx_obj.status == "kedaluwarsa" or date.today() > (rx_obj.tanggal_terbit + timedelta(days=rx_obj.masa_berlaku)):
                rx_obj.status = "kedaluwarsa"
                db.commit()
                return JSONResponse({"error": "Resep sudah kedaluwarsa dan tidak dapat ditebus (FR-06.8)."}, status_code=400)
        elif needs_rx:
            existing_rx = db.execute(
                select(Resep)
                .outerjoin(Konsultasi, Konsultasi.id_konsultasi == Resep.id_konsultasi)
                .where(
                    (
                        (Konsultasi.id_pasien == akun.id_akun)
                        | (Resep.kode_verifikasi.like(f"FISIK-{akun.id_akun[:8]}%"))
                    ),
                    Resep.status != "kedaluwarsa",
                )
                .order_by(desc(Resep.tanggal_terbit))
            ).scalars().first()
            if not existing_rx:
                return JSONResponse(
                    {
                        "error": "Keranjang mengandung obat keras (Wajib Resep). Silakan konsultasi dokter atau unggah foto resep fisik terlebih dahulu.",
                    },
                    status_code=400,
                )
            rx_id = existing_rx.id_resep

        shipping = Decimal("10000")
        coin_discount = Decimal("0")
        prof = db.execute(
            select(ProfilKesehatan).where(ProfilKesehatan.id_akun == akun.id_akun)
        ).scalar_one_or_none()
        if data.use_coins and prof and prof.halocoins > 0:
            usable = min(Decimal(prof.halocoins), subtotal)
            coin_discount = usable
            prof.halocoins -= int(usable)

        total = max(Decimal("1000"), subtotal + shipping - coin_discount)
        now = datetime.utcnow()

        for prod, qty in resolved_items:
            prod.stok -= qty

        order = PesananObat(
            id_resep=rx_id,
            id_pasien=akun.id_akun,
            id_mitra=mitra_id,
            id_alamat=addr.id_alamat,
            waktu=now,
            status="diterima",
        )
        db.add(order)
        db.flush()

        for prod, qty in resolved_items:
            db.add(
                DetailPesananObat(
                    id_pesanan=order.id_pesanan,
                    id_produk=prod.id_produk,
                    nama_produk=prod.nama_produk,
                    qty=qty,
                    harga_satuan=prod.harga,
                )
            )

        pay_ref = f"PAY-OBAT-{uuid.uuid4().hex[:8].upper()}"
        db.add(
            Pembayaran(
                id_pasien=akun.id_akun,
                jenis_referensi="obat",
                id_pesanan_obat=order.id_pesanan,
                jumlah=total,
                status="berhasil",
                referensi_penyedia=pay_ref,
                batas_waktu=now + timedelta(minutes=15),
                waktu_bayar=now,
            )
        )
        write_notification(
            db,
            akun.id_akun,
            "pesanan_obat",
            f"Pesanan obat ({pay_ref}) berhasil dibayar dan diteruskan ke apotek mitra.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"pesanan_obat:{order.id_pesanan}",
            get_client_ip(request),
            None,
            f"total={total},metode={data.metode_bayar},items={len(resolved_items)},mitra={mitra_id}",
        )
        db.commit()

        return JSONResponse(
            {
                "message": "Pesanan obat berhasil dibuat dan diteruskan ke apotek mitra!",
                "id_pesanan": order.id_pesanan,
                "payment_ref": pay_ref,
                "total": float(total),
            },
            status_code=201,
        )


async def list_pharmacy_orders(request: Request) -> JSONResponse:
    """List pharmacy orders for Mitra Apotek, Admin, or Patient (FR-07.6: Apoteker never sees full RME)."""
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "mitra", "admin"])
        if err:
            return err

        q = (
            select(PesananObat, Akun.nama, Mitra.nama_mitra, AlamatPengiriman.alamat_lengkap, Pembayaran)
            .join(Akun, Akun.id_akun == PesananObat.id_pasien)
            .join(Mitra, Mitra.id_akun == PesananObat.id_mitra)
            .join(AlamatPengiriman, AlamatPengiriman.id_alamat == PesananObat.id_alamat)
            .outerjoin(Pembayaran, Pembayaran.id_pesanan_obat == PesananObat.id_pesanan)
        )
        if akun.peran == "pasien":
            q = q.where(PesananObat.id_pasien == akun.id_akun)
        elif akun.peran == "mitra":
            q = q.where(PesananObat.id_mitra == akun.id_akun)

        rows = db.execute(q.order_by(desc(PesananObat.waktu)).limit(50)).all()
        out = []
        for po, pas_nama, mitra_nama, alamat, pay in rows:
            details = db.execute(
                select(DetailPesananObat).where(DetailPesananObat.id_pesanan == po.id_pesanan)
            ).scalars().all()
            out.append(
                {
                    "id_pesanan": po.id_pesanan,
                    "nama_pasien": pas_nama,
                    "nama_mitra": mitra_nama,
                    "alamat": alamat,
                    "waktu": po.waktu.strftime("%Y-%m-%d %H:%M"),
                    "status": po.status,
                    "penilaian": po.penilaian,
                    "total": float(pay.jumlah) if pay else 0,
                    "payment_status": pay.status if pay else "menunggu",
                    "items": [
                        {"nama_produk": d.nama_produk, "qty": d.qty, "harga_satuan": float(d.harga_satuan)}
                        for d in details
                    ],
                }
            )
        return JSONResponse({"orders": out})


async def update_pharmacy_order_status(request: Request) -> JSONResponse:
    """Update order fulfillment status (UC07 / Statechart): diterima -> disiapkan -> dikirim -> selesai;
    Patient may cancel ONLY while status == 'diterima' (before 'disiapkan'), triggering automatic refund & stock restore!"""
    order_id = request.path_params["id_pesanan"]
    try:
        data = UpdateOrderStatusRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Status pesanan tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["mitra", "admin", "pasien"])
        if err:
            return err

        order = db.execute(select(PesananObat).where(PesananObat.id_pesanan == order_id)).scalar_one_or_none()
        if not order:
            return JSONResponse({"error": "Pesanan obat tidak ditemukan."}, status_code=404)

        if akun.peran == "pasien":
            if order.id_pasien != akun.id_akun:
                return JSONResponse({"error": "Akses ditolak."}, status_code=403)
            if data.status == "dibatalkan":
                if order.status != "diterima":
                    return JSONResponse(
                        {"error": "Pesanan sudah mulai disiapkan/dikirim oleh apotek dan tidak dapat dibatalkan (FR-07.3)."},
                        status_code=409,
                    )
            elif data.status != "selesai":
                return JSONResponse(
                    {"error": "Pasien hanya dapat mengonfirmasi penerimaan (selesai) atau membatalkan sebelum disiapkan."},
                    status_code=403,
                )
        elif akun.peran == "mitra" and order.id_mitra != akun.id_akun:
            return JSONResponse({"error": "Pesanan ini milik apotek mitra lain."}, status_code=403)

        old_status = order.status
        order.status = data.status
        if data.status == "dibatalkan":
            # Restore product stock
            details = db.execute(
                select(DetailPesananObat).where(DetailPesananObat.id_pesanan == order.id_pesanan)
            ).scalars().all()
            for det in details:
                if det.id_produk:
                    prod = db.execute(select(ProdukFarmasi).where(ProdukFarmasi.id_produk == det.id_produk)).scalar_one_or_none()
                    if prod:
                        prod.stok += det.qty
            pay = db.execute(
                select(Pembayaran).where(Pembayaran.id_pesanan_obat == order.id_pesanan)
            ).scalar_one_or_none()
            if pay and pay.status == "berhasil":
                pay.status = "dikembalikan"

        write_notification(
            db,
            order.id_pasien,
            "pesanan_obat",
            f"Status pesanan obat Anda diperbarui menjadi: {data.status.upper()}."
            + (" Dana dikembalikan." if data.status == "dibatalkan" else ""),
        )
        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"pesanan_obat:{order.id_pesanan}",
            get_client_ip(request),
            f"status={old_status}",
            f"status={data.status}",
        )
        db.commit()
        return JSONResponse({"message": f"Status pesanan diperbarui ke {data.status}.", "status": order.status})


async def rate_pharmacy_order(request: Request) -> JSONResponse:
    order_id = request.path_params["id_pesanan"]
    try:
        data = RateOrderRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Penilaian harus 1-5.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err
        order = db.execute(
            select(PesananObat).where(
                PesananObat.id_pesanan == order_id, PesananObat.id_pasien == akun.id_akun
            )
        ).scalar_one_or_none()
        if not order:
            return JSONResponse({"error": "Pesanan tidak ditemukan."}, status_code=404)
        order.penilaian = data.penilaian
        db.commit()
        return JSONResponse({"message": "Penilaian pesanan tersimpan."})


routes = [
    Route("/api/pharmacy/mitra", list_pharmacy_mitras, methods=["GET"]),
    Route("/api/pharmacy/products", list_products, methods=["GET"]),
    Route("/api/prescriptions", list_prescriptions, methods=["GET"]),
    Route("/api/prescriptions/upload", upload_physical_prescription, methods=["POST"]),
    Route("/api/prescriptions/{id_resep}/pdf", download_prescription_pdf, methods=["GET"]),
    Route("/api/prescriptions/{id_resep}/file", view_physical_prescription_file, methods=["GET"]),
    Route("/api/prescriptions/{id_resep}/verify", verify_prescription, methods=["POST"]),
    Route("/api/pharmacy/checkout", checkout_pharmacy, methods=["POST"]),
    Route("/api/pharmacy/orders", list_pharmacy_orders, methods=["GET"]),
    Route("/api/pharmacy/orders/{id_pesanan}/status", update_pharmacy_order_status, methods=["PATCH"]),
    Route("/api/pharmacy/orders/{id_pesanan}/rate", rate_pharmacy_order, methods=["POST"]),
]
