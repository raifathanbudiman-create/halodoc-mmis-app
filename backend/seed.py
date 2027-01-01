"""Database seeder aligned 100% with halodoc_mmis_database.sql + UI domain catalog.
All demo account passwords are securely hashed via PBKDF2-SHA256 before insertion.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import (
    Addendum,
    Admin,
    AksesDarurat,
    AksesRME,
    Akun,
    AlamatPengiriman,
    Artikel,
    DetailPesananObat,
    Dokter,
    EntriRME,
    HasilLab,
    ItemResep,
    JadwalDokter,
    JejakAudit,
    Konsultasi,
    LayananHomecare,
    Mitra,
    Notifikasi,
    Pasien,
    Pembayaran,
    Persetujuan,
    Pesan,
    PesananLab,
    PesananObat,
    PreferensiNotifikasi,
    ProdukFarmasi,
    ProfilKesehatan,
    Resep,
    SesiPanggilan,
    Ulasan,
)
from backend.security import hash_password
from backend.sys_config import ensure_default_config


def _minimal_pdf_bytes(title: str, lines: list[str]) -> bytes:
    """Create a valid minimal single-page PDF document for demo lab results."""
    text_ops = [f"BT /F1 14 Tf 50 750 Td ({title}) Tj ET"]
    y = 720
    for line in lines:
        safe = line.replace("(", "[").replace(")", "]")
        text_ops.append(f"BT /F1 11 Tf 50 {y} Td ({safe}) Tj ET")
        y -= 18
    stream = "\n".join(text_ops).encode("latin-1", errors="replace")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode() + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    body = b"%PDF-1.4\n"
    offsets = []
    for obj in objs:
        offsets.append(len(body))
        body += obj
    xref_pos = len(body)
    body += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        body += f"{off:010d} 00000 n \n".encode()
    body += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    return body


def seed_database(db: Session) -> bool:
    """Seed database once if `akun` table is empty. Returns True if seeded."""
    ensure_default_config(db)
    existing = db.execute(select(func.count()).select_from(Akun)).scalar_one()
    if existing and existing > 0:
        return False

    # Pre-hash role demo passwords (strong salted PBKDF2-SHA256)
    pw_pasien = hash_password("Pasien123!")
    pw_dokter = hash_password("Dokter123!")
    pw_mitra = hash_password("Mitra123!")
    pw_admin = hash_password("Admin123!")

    # =====================================================================
    # 1. MASTER AKUN (Exact UUIDs from halodoc_mmis_database.sql + extra specialists)
    # =====================================================================
    pasien_defs = [
        ("00000000-0000-0000-0000-000000000001", "Andi Pratama", "+6281200000001", "andi.demo@example.com", date(2002, 3, 14), "L", "Tidak ada data alergi", 170, 64, 15000),
        ("00000000-0000-0000-0000-000000000002", "Bunga Lestari", "+6281200000002", "bunga.demo@example.com", date(2001, 6, 21), "P", "Debu", 160, 52, 8500),
        ("00000000-0000-0000-0000-000000000003", "Citra Amelia", "+6281200000003", "citra.demo@example.com", date(2003, 1, 9), "P", "Tidak ada data alergi", 158, 50, 10000),
        ("00000000-0000-0000-0000-000000000004", "Dimas Saputra", "+6281200000004", "dimas.demo@example.com", date(2000, 11, 30), "L", "Seafood", 174, 72, 12000),
        ("00000000-0000-0000-0000-000000000005", "Eka Putri", "+6281200000005", "eka.demo@example.com", date(2002, 8, 17), "P", "Tidak ada data alergi", 162, 54, 7500),
        ("00000000-0000-0000-0000-000000000006", "Farhan Akbar", "+6281200000006", "farhan.demo@example.com", date(2001, 4, 5), "L", "Tidak ada data alergi", 172, 68, 5000),
        ("00000000-0000-0000-0000-000000000007", "Gita Maharani", "+6281200000007", "gita.demo@example.com", date(2003, 10, 12), "P", "Lateks", 159, 49, 9000),
        ("00000000-0000-0000-0000-000000000008", "Hadi Wijaya", "+6281200000008", "hadi.demo@example.com", date(2000, 2, 27), "L", "Tidak ada data alergi", 169, 65, 6000),
        ("00000000-0000-0000-0000-000000000009", "Intan Permata", "+6281200000009", "intan.demo@example.com", date(2002, 12, 3), "P", "Tidak ada data alergi", 161, 53, 11000),
        ("00000000-0000-0000-0000-000000000010", "Joko Santoso", "+6281200000010", "joko.demo@example.com", date(2001, 7, 19), "L", "Tidak ada data alergi", 175, 76, 4500),
        ("00000000-0000-0000-0000-000000000011", "Rai Fathan Budiman", "+6281234567890", "rai.fathan@example.com", date(2006, 5, 14), "L", "Penisilin, Sulfa", 155, 49, 12500),
    ]

    for idx, (uid, nama, hp, email, dob, jk, alergi, tinggi, berat, coins) in enumerate(pasien_defs):
        created = datetime(2026, 7, 20, 8, 0) + timedelta(minutes=idx * 10)
        db.add(
            Akun(
                id_akun=uid,
                peran="pasien",
                nama=nama,
                nomor_ponsel=hp,
                email=email,
                hash_kata_sandi=pw_pasien,
                status_akun="aktif",
                waktu_dibuat=created,
            )
        )
        db.add(Pasien(id_akun=uid, tanggal_lahir=dob, jenis_kelamin=jk, alergi=alergi))
        db.add(
            ProfilKesehatan(
                id_akun=uid,
                tinggi_cm=tinggi,
                berat_kg=Decimal(str(berat)),
                halocoins=coins,
                bahasa="ID",
                pengingat_obat_json=json.dumps(
                    [
                        {"id": 1, "name": "Vitamin D3 1000 IU", "time": "08:00 WIB", "taken": True},
                        {"id": 2, "name": "Paracetamol 500 mg (bila demam)", "time": "13:00 WIB", "taken": False},
                    ]
                ),
            )
        )
        db.add(
            Persetujuan(
                id_akun=uid,
                versi_teks="v1.2",
                waktu=datetime(2026, 7, 21, 10, 0),
                status="diberikan",
            )
        )
        for jns in ("konsultasi", "pesanan_obat", "pembayaran"):
            for knl in ("push", "dalam_aplikasi"):
                db.add(PreferensiNotifikasi(id_akun=uid, jenis=jns, kanal=knl, aktif=True))

    # 3 core doctors from halodoc_mmis_database.sql + 3 UI specialist doctors + 1 pending verification doctor
    dokter_defs = [
        ("10000000-0000-0000-0000-000000000001", "dr. Nadia Putri", "+6281300000001", "nadia.demo@example.com", "Dokter Umum", "STR-DEMO-001", "SIP-DEMO-001", "disetujui", 75000, "aktif"),
        ("10000000-0000-0000-0000-000000000002", "dr. Rizky Maulana, Sp.PD", "+6281300000002", "rizky.demo@example.com", "Penyakit Dalam", "STR-DEMO-002", "SIP-DEMO-002", "disetujui", 100000, "aktif"),
        ("10000000-0000-0000-0000-000000000003", "dr. Sarah Anindya, Sp.A", "+6281300000003", "sarah.demo@example.com", "Kesehatan Anak", "STR-DEMO-003", "SIP-DEMO-003", "disetujui", 90000, "aktif"),
        ("10000000-0000-0000-0000-000000000004", "dr. Clara Santoso, Sp.KK", "+6281300000004", "clara.demo@example.com", "Spesialis Kulit", "STR-3121602321077310", "SIP-332/DINKES-BDG/2025", "disetujui", 55000, "aktif"),
        ("10000000-0000-0000-0000-000000000005", "dr. Maya Sari, Sp.KJ", "+6281300000005", "maya.demo@example.com", "Psikiater & Mental", "STR-3121703320088120", "SIP-512/DINKES-BDG/2025", "disetujui", 85000, "aktif"),
        ("10000000-0000-0000-0000-000000000006", "dr. Reza Mahendra, Sp.THT-KL", "+6281300000006", "reza.demo@example.com", "Spesialis THT", "STR-3111504320012904", "SIP-187/DINKES-BDG/2024", "disetujui", 60000, "aktif"),
        ("10000000-0000-0000-0000-000000000007", "dr. Arif Rahman Hakim", "+6281300000007", "arif.pending@example.com", "Dokter Umum", "STR-3111100226099102", "SIP-602/DINKES-BDG/2026", "menunggu", 45000, "menunggu_verifikasi"),
    ]
    for idx, (uid, nama, hp, email, spec, str_no, sip_no, verif, tarif, st_akun) in enumerate(dokter_defs):
        db.add(
            Akun(
                id_akun=uid,
                peran="dokter",
                nama=nama,
                nomor_ponsel=hp,
                email=email,
                hash_kata_sandi=pw_dokter,
                status_akun=st_akun,
                waktu_dibuat=datetime(2026, 7, 10, 8, 0) + timedelta(minutes=idx * 10),
            )
        )
        db.add(
            Dokter(
                id_akun=uid,
                spesialisasi=spec,
                nomor_str=str_no,
                nomor_sip=sip_no,
                status_verifikasi=verif,
                tarif=Decimal(str(tarif)),
            )
        )

    # 4 Apotek + 2 Laboratorium Mitra (exact IDs from halodoc_mmis_database.sql)
    mitra_defs = [
        ("20000000-0000-0000-0000-000000000001", "Apoteker Sehat Farma", "+6281400000001", "sehatfarma.demo@example.com", "apotek", "Apoteker Sehat Farma"),
        ("20000000-0000-0000-0000-000000000002", "Apotek Medika", "+6281400000002", "medika.demo@example.com", "apotek", "Apotek Medika"),
        ("20000000-0000-0000-0000-000000000003", "Apotek Keluarga", "+6281400000003", "keluarga.demo@example.com", "apotek", "Apotek Keluarga"),
        ("20000000-0000-0000-0000-000000000004", "Apotek Sentosa", "+6281400000004", "sentosa.demo@example.com", "apotek", "Apotek Sentosa"),
        ("20000000-0000-0000-0000-000000000005", "Laboratorium Diagnos", "+6281400000005", "diagnos.demo@example.com", "laboratorium", "Laboratorium Diagnos"),
        ("20000000-0000-0000-0000-000000000006", "Lab Klinik Prima", "+6281400000006", "prima.demo@example.com", "laboratorium", "Lab Klinik Prima"),
    ]
    for idx, (uid, nama, hp, email, jenis, nama_mitra) in enumerate(mitra_defs):
        db.add(
            Akun(
                id_akun=uid,
                peran="mitra",
                nama=nama,
                nomor_ponsel=hp,
                email=email,
                hash_kata_sandi=pw_mitra,
                status_akun="aktif",
                waktu_dibuat=datetime(2026, 7, 1, 8, 0) + timedelta(minutes=idx * 10),
            )
        )
        db.add(
            Mitra(
                id_akun=uid,
                jenis=jenis,
                nama_mitra=nama_mitra,
                kredensial_api=None,
                status_aktif=True,
            )
        )

    # 2 Admins
    admin_defs = [
        ("30000000-0000-0000-0000-000000000001", "Admin Operasional", "+6281500000001", "admin.ops@example.com", "Operasional"),
        ("30000000-0000-0000-0000-000000000002", "Admin Keamanan", "+6281500000002", "admin.sec@example.com", "Keamanan"),
    ]
    for idx, (uid, nama, hp, email, peran_adm) in enumerate(admin_defs):
        db.add(
            Akun(
                id_akun=uid,
                peran="admin",
                nama=nama,
                nomor_ponsel=hp,
                email=email,
                hash_kata_sandi=pw_admin,
                status_akun="aktif",
                waktu_dibuat=datetime(2026, 7, 1, 9, 0) + timedelta(minutes=idx * 10),
            )
        )
        db.add(Admin(id_akun=uid, peran_admin=peran_adm))

    db.flush()

    # =====================================================================
    # 2. SHIPPING ADDRESSES (10 core pasien + 2 for Rai Fathan)
    # =====================================================================
    alamat_by_pasien: dict[str, int] = {}
    for idx, (uid, _nama, hp, *_rest) in enumerate(pasien_defs[:10], start=1):
        addr = AlamatPengiriman(
            id_pasien=uid,
            label="Rumah",
            alamat_lengkap=f"Alamat demo pasien {idx}, Bandung",
            lintang=Decimal(str(-6.9000000 + idx * 0.001)),
            bujur=Decimal(str(107.6000000 + idx * 0.001)),
            catatan="Data alamat fiktif untuk tugas basis data",
            telepon_penerima=hp,
        )
        db.add(addr)
        db.flush()
        alamat_by_pasien[uid] = addr.id_alamat

    rai_uid = "00000000-0000-0000-0000-000000000011"
    rai_addr1 = AlamatPengiriman(
        id_pasien=rai_uid,
        label="Kos Sukapura",
        alamat_lengkap="Jalan Sukapura No. 26, Dayeuhkolot, Kab. Bandung, Jawa Barat 40257",
        lintang=Decimal("-6.9765120"),
        bujur=Decimal("107.6324110"),
        catatan="Gerbang hitam sebelah minimarket",
        telepon_penerima="+6281234567890",
    )
    rai_addr2 = AlamatPengiriman(
        id_pasien=rai_uid,
        label="Rumah Utama",
        alamat_lengkap="Jl. Buah Batu No. 114, Turangga, Kec. Lengkong, Kota Bandung 40264",
        lintang=Decimal("-6.9421000"),
        bujur=Decimal("107.6245000"),
        catatan="Titip satpam jika tidak ada orang",
        telepon_penerima="+6281234567890",
    )
    db.add_all([rai_addr1, rai_addr2])
    db.flush()
    alamat_by_pasien[rai_uid] = rai_addr1.id_alamat

    # =====================================================================
    # 3. 30 CORE TRANSACTIONS FROM halodoc_mmis_database.sql (Aug-Oct 2026)
    # =====================================================================
    core_doctors = [
        "10000000-0000-0000-0000-000000000001",
        "10000000-0000-0000-0000-000000000002",
        "10000000-0000-0000-0000-000000000003",
    ]
    core_apotek = [
        "20000000-0000-0000-0000-000000000001",
        "20000000-0000-0000-0000-000000000002",
        "20000000-0000-0000-0000-000000000003",
        "20000000-0000-0000-0000-000000000004",
    ]
    base_dt = datetime(2026, 8, 1, 8, 0, 0)

    for g in range(1, 31):
        slot_id = f"40000000-0000-0000-0000-{g:012d}"
        kons_id = f"50000000-0000-0000-0000-{g:012d}"
        rme_id = f"60000000-0000-0000-0000-{g:012d}"
        rx_id = f"70000000-0000-0000-0000-{g:012d}"
        po_id = f"80000000-0000-0000-0000-{g:012d}"
        pay_obat_id = f"90000000-0000-0000-0000-{g:012d}"
        pay_kons_id = f"91000000-0000-0000-0000-{g:012d}"

        pas_uid = f"00000000-0000-0000-0000-{((g - 1) % 10) + 1:012d}"
        doc_uid = core_doctors[(g - 1) % 3]
        mitra_uid = core_apotek[(g - 1) % 4]
        dt_start = base_dt + timedelta(days=(g - 1) * 3, hours=(g % 4) * 3)
        dt_end = dt_start + timedelta(minutes=30)

        jenis = "video" if g % 3 == 0 else ("chat" if g % 3 == 1 else "audio")
        biaya_kons = Decimal("90000" if g % 3 == 0 else ("75000" if g % 3 == 1 else "100000"))

        db.add(JadwalDokter(id_slot=slot_id, id_dokter=doc_uid, waktu_mulai=dt_start, durasi=30, status="terpesan"))
        db.flush()
        db.add(
            Konsultasi(
                id_konsultasi=kons_id,
                id_pasien=pas_uid,
                id_dokter=doc_uid,
                id_slot=slot_id,
                jenis=jenis,
                status="selesai",
                waktu_mulai=dt_start,
                waktu_selesai=dt_end,
                biaya=biaya_kons,
                batas_tindak_lanjut=7,
            )
        )
        db.flush()
        db.add(
            Pembayaran(
                id_pembayaran=pay_kons_id,
                id_pasien=pas_uid,
                jenis_referensi="konsultasi",
                id_konsultasi=kons_id,
                jumlah=biaya_kons,
                status="berhasil",
                referensi_penyedia=f"PAY-KONS-{g:04d}",
                batas_waktu=dt_start + timedelta(minutes=15),
                waktu_bayar=dt_start - timedelta(minutes=2),
            )
        )
        db.add(
            Ulasan(
                id_konsultasi=kons_id,
                peringkat=5 if g % 4 != 0 else 4,
                teks="Dokter sangat informatif dan responsif.",
                waktu=dt_end + timedelta(minutes=10),
            )
        )
        if jenis in ("video", "audio"):
            db.add(
                SesiPanggilan(
                    id_konsultasi=kons_id,
                    mode=jenis,
                    waktu_mulai=dt_start + timedelta(minutes=1),
                    durasi=1380,
                    resolusi="720p" if jenis == "video" else None,
                    laju_bingkai=Decimal("30.00") if jenis == "video" else None,
                    direkam=False,
                )
            )
        db.add(
            EntriRME(
                id_entri=rme_id,
                id_konsultasi=kons_id,
                keluhan_utama="Demam dan nyeri kepala" if g % 2 == 0 else "Batuk dan pilek ringan",
                anamnesis="Data anamnesis simulasi untuk kebutuhan akademik.",
                hasil_pengamatan="Pemeriksaan awal dilakukan melalui konsultasi jarak jauh.",
                diagnosis_icd10="R50.9" if g % 2 == 0 else "J06.9",
                rencana_tata_laksana="Istirahat, cukup cairan, dan mengikuti instruksi dokter.",
                versi=1,
                status_rme="ditutup",
                waktu_dibuat=dt_end,
            )
        )
        db.add(
            Resep(
                id_resep=rx_id,
                id_konsultasi=kons_id,
                sumber="elektronik",
                tanggal_terbit=dt_start.date(),
                masa_berlaku=30,
                status="terbit",
                kode_verifikasi=f"RX-DEMO-{g:03d}",
            )
        )
        db.flush()
        db.add_all(
            [
                ItemResep(
                    id_resep=rx_id,
                    nama_obat="Paracetamol",
                    bentuk_sediaan="Tablet",
                    kekuatan="500 mg",
                    dosis="1 tablet",
                    aturan_pakai="3 kali sehari setelah makan",
                    jumlah=10,
                    durasi=5,
                ),
                ItemResep(
                    id_resep=rx_id,
                    nama_obat="Vitamin C",
                    bentuk_sediaan="Tablet",
                    kekuatan="500 mg",
                    dosis="1 tablet",
                    aturan_pakai="1 kali sehari setelah makan",
                    jumlah=10,
                    durasi=10,
                ),
            ]
        )
        po_waktu = dt_start + timedelta(hours=1, minutes=30)
        po_status = (
            "dibatalkan"
            if g % 10 == 0
            else ("disiapkan" if g % 7 == 0 else ("dikirim" if g % 5 == 0 else "selesai"))
        )
        po_rating = None if g % 10 == 0 else ((g - 1) % 5) + 1
        db.add(
            PesananObat(
                id_pesanan=po_id,
                id_resep=rx_id,
                id_pasien=pas_uid,
                id_mitra=mitra_uid,
                id_alamat=alamat_by_pasien[pas_uid],
                waktu=po_waktu,
                status=po_status,
                penilaian=po_rating,
            )
        )
        db.flush()
        db.add(
            Pembayaran(
                id_pembayaran=pay_obat_id,
                id_pasien=pas_uid,
                jenis_referensi="obat",
                id_pesanan_obat=po_id,
                jumlah=Decimal(str(50000 + g * 2500)),
                status="dikembalikan" if g % 10 == 0 else "berhasil",
                referensi_penyedia=f"PAY-DEMO-{g:04d}",
                batas_waktu=po_waktu + timedelta(minutes=15),
                waktu_bayar=po_waktu + timedelta(minutes=5),
            )
        )

    # =====================================================================
    # 4. AVAILABLE FUTURE SLOTS FOR ALL APPROVED DOCTORS (for live booking!)
    # =====================================================================
    approved_doc_ids = [d[0] for d in dokter_defs if d[7] == "disetujui"]
    slot_base = datetime.utcnow().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    for d_idx, doc_uid in enumerate(approved_doc_ids):
        for s_idx in range(6):
            slot_time = slot_base + timedelta(minutes=s_idx * 30 + d_idx * 15)
            db.add(
                JadwalDokter(
                    id_dokter=doc_uid,
                    waktu_mulai=slot_time,
                    durasi=30,
                    status="tersedia",
                )
            )

    # Extra November 2026 consultation + RME + Addendum + Lab order for Rai Fathan
    rai_slot = JadwalDokter(
        id_dokter="10000000-0000-0000-0000-000000000001",
        waktu_mulai=datetime(2026, 11, 12, 10, 0),
        durasi=30,
        status="terpesan",
    )
    db.add(rai_slot)
    db.flush()

    rai_kons = Konsultasi(
        id_pasien=rai_uid,
        id_dokter="10000000-0000-0000-0000-000000000001",
        id_slot=rai_slot.id_slot,
        jenis="chat",
        status="selesai",
        waktu_mulai=datetime(2026, 11, 12, 10, 5),
        waktu_selesai=datetime(2026, 11, 12, 10, 30),
        biaya=Decimal("75000"),
        batas_tindak_lanjut=7,
    )
    db.add(rai_kons)
    db.flush()

    db.add(
        Pembayaran(
            id_pasien=rai_uid,
            jenis_referensi="konsultasi",
            id_konsultasi=rai_kons.id_konsultasi,
            jumlah=Decimal("75000"),
            status="berhasil",
            referensi_penyedia="PAY-RAI-0001",
            batas_waktu=datetime(2026, 11, 12, 10, 15),
            waktu_bayar=datetime(2026, 11, 12, 10, 4),
        )
    )
    db.add_all(
        [
            Pesan(
                id_konsultasi=rai_kons.id_konsultasi,
                id_pengirim=rai_uid,
                tipe="teks",
                isi="Selamat pagi dok, saya mengalami demam ringan dan nyeri menelan sejak 2 hari lalu.",
                status_kirim="dibaca",
                waktu=datetime(2026, 11, 12, 10, 6),
            ),
            Pesan(
                id_konsultasi=rai_kons.id_konsultasi,
                id_pengirim="10000000-0000-0000-0000-000000000001",
                tipe="teks",
                isi="Baik, karena ada riwayat alergi penisilin, saya resepkan Paracetamol 500 mg dan kumur antiseptik.",
                status_kirim="dibaca",
                waktu=datetime(2026, 11, 12, 10, 12),
            ),
        ]
    )
    rai_rme = EntriRME(
        id_konsultasi=rai_kons.id_konsultasi,
        keluhan_utama="Demam ringan dan radang tenggorokan sejak 2 hari",
        anamnesis="Pasien mengeluh nyeri menelan, batuk kering sesekali, tidak ada sesak napas. Riwayat alergi penisilin.",
        hasil_pengamatan="Kondisi umum baik, komunikasi lancar melalui chat telemedisin.",
        diagnosis_icd10="J02.9",
        rencana_tata_laksana="Istirahat cukup, hidrasi air hangat, Paracetamol 500 mg bila demam > 38C, kumur antiseptik.",
        versi=2,
        status_rme="ditutup",
        waktu_dibuat=datetime(2026, 11, 12, 10, 30),
    )
    db.add(rai_rme)
    db.flush()

    db.add(
        Addendum(
            id_entri=rai_rme.id_entri,
            penulis="10000000-0000-0000-0000-000000000001",
            waktu=datetime(2026, 11, 12, 11, 0),
            nilai_sebelum="Paracetamol 500 mg 3 hari",
            nilai_sesudah="Paracetamol 500 mg bila demam > 38C, hindari antibiotik golongan penisilin",
        )
    )
    db.add(
        AksesRME(
            id_pasien=rai_uid,
            id_dokter="10000000-0000-0000-0000-000000000002",
            status="disetujui",
            waktu=datetime(2026, 11, 12, 12, 0),
        )
    )
    rai_rx = Resep(
        id_konsultasi=rai_kons.id_konsultasi,
        sumber="elektronik",
        tanggal_terbit=date(2026, 11, 12),
        masa_berlaku=30,
        status="terbit",
        kode_verifikasi="HLDC-8841-VER",
    )
    db.add(rai_rx)
    db.flush()
    db.add(
        ItemResep(
            id_resep=rai_rx.id_resep,
            nama_obat="Paracetamol 500 mg",
            bentuk_sediaan="Tablet",
            kekuatan="500 mg",
            dosis="1 tablet",
            aturan_pakai="3 x 1 tablet sesudah makan (bila demam)",
            jumlah=10,
            durasi=3,
        )
    )

    # Sample Lab Orders + PDF Hasil Lab
    lab_orders_seed = [
        ("00000000-0000-0000-0000-000000000001", "20000000-0000-0000-0000-000000000005", "Medical Check Up Hemat (Kolesterol, Gula, Asam Urat)", datetime(2026, 9, 15, 9, 0), "sampel_di_rumah", "hasil_terbit", Decimal("299000")),
        ("00000000-0000-0000-0000-000000000002", "20000000-0000-0000-0000-000000000006", "Hematologi Lengkap & CRP", datetime(2026, 10, 10, 10, 0), "kunjungan", "hasil_terbit", Decimal("245000")),
        (rai_uid, "20000000-0000-0000-0000-000000000005", "Medical Check Up Hemat (Kolesterol, Gula, Asam Urat)", datetime(2026, 11, 14, 9, 0), "sampel_di_rumah", "hasil_terbit", Decimal("299000")),
        ("00000000-0000-0000-0000-000000000004", "20000000-0000-0000-0000-000000000005", "Vaksinasi Influenza 4 Strain (Influvac Tetra)", datetime(2026, 11, 20, 14, 0), "sampel_di_rumah", "dijadwalkan", Decimal("440000")),
    ]
    for l_idx, (p_uid, m_uid, tes, jad, met, st, amt) in enumerate(lab_orders_seed, start=1):
        pl = PesananLab(
            id_pasien=p_uid,
            id_dokter="10000000-0000-0000-0000-000000000001",
            id_mitra=m_uid,
            jenis_tes=tes,
            jadwal=jad,
            metode=met,
            status=st,
        )
        db.add(pl)
        db.flush()
        db.add(
            Pembayaran(
                id_pasien=p_uid,
                jenis_referensi="lab",
                id_pesanan_lab=pl.id_pesanan_lab,
                jumlah=amt,
                status="berhasil",
                referensi_penyedia=f"PAY-LAB-{l_idx:04d}",
                batas_waktu=jad - timedelta(hours=1),
                waktu_bayar=jad - timedelta(hours=2),
            )
        )
        if st == "hasil_terbit":
            pdf_bytes = _minimal_pdf_bytes(
                "HALODOC MMIS - HASIL LABORATORIUM",
                [
                    f"Jenis Pemeriksaan: {tes}",
                    f"Tanggal: {jad.date().isoformat()}",
                    "Glukosa Puasa: 92 mg/dL (Normal: 70-100)",
                    "Kolesterol Total: 178 mg/dL (Normal: <200)",
                    "Asam Urat: 5.4 mg/dL (Normal: 3.5-7.2)",
                    "Status Verifikasi: Tervalidasi Dokter Patologi Klinik",
                ],
            )
            db.add(
                HasilLab(
                    id_pesanan_lab=pl.id_pesanan_lab,
                    id_entri_rme=rai_rme.id_entri if p_uid == rai_uid else None,
                    berkas_pdf=pdf_bytes,
                    hash_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
                    versi=1,
                    status="berlaku",
                    tanggal_pemeriksaan=jad.date(),
                )
            )

    # =====================================================================
    # 5. ARTICLES (UC10)
    # =====================================================================
    articles_seed = [
        (
            "10000000-0000-0000-0000-000000000001",
            "Mengenal Gejala Infeksi Pernapasan Akut dan Kapan Harus Konsultasi Dokter",
            "Kesehatan Paru",
            "Infeksi saluran pernapasan akut (ISPA) merupakan salah satu keluhan yang paling sering ditemui pada musim pancaroba. Gejala awal meliputi hidung tersumbat, nyeri tenggorokan, batuk kering atau berdahak, serta demam ringan.\n\nPada layanan telemedisin, dokter dapat melakukan anamnesis awal melalui chat atau video call, termasuk mengevaluasi rekaman suara batuk (voice note) atau foto tenggorokan dengan pencahayaan yang baik.\n\nSegera kunjungi instalasi gawat darurat apabila muncul tanda bahaya seperti sesak napas berat, nyeri dada, bibir membiru, atau demam tinggi yang tidak turun setelah 3 hari.",
            "Ilustrasi seseorang memeriksa kondisi pernapasan bersama dokter",
            date(2026, 11, 20),
        ),
        (
            "10000000-0000-0000-0000-000000000004",
            "Cara Memotret Ruam Kulit yang Jelas untuk Konsultasi Telemedisin",
            "Dermatitis & Eksim",
            "Gunakan pencahayaan alami di dekat jendela atau lampu putih terang, hindari penggunaan flash langsung yang dapat memantulkan cahaya dan mengubah warna asli ruam.\n\nPastikan kamera fokus pada area kulit yang bermasalah dengan jarak 15-25 cm, serta sertakan satu foto yang menunjukkan lokasi anatomis secara lebih luas.\n\nHindari mengoleskan krim berwarna atau menggunakan filter kamera sebelum memotret agar dokter melihat kondisi kulit yang akurat.",
            "Panduan pencahayaan dan jarak saat mengambil foto gejala kulit",
            date(2026, 11, 18),
        ),
        (
            "10000000-0000-0000-0000-000000000005",
            "Mengatasi Sulit Tidur dan Stres Akademik dengan Kebiasaan Sleep Hygiene",
            "Kesehatan Mental",
            "Sleep hygiene mencakup menjaga jam tidur dan bangun yang konsisten setiap hari, membatasi paparan layar ponsel 45 menit sebelum tidur, serta menghindari kafein setelah pukul 15.00.\n\nJika gangguan tidur berlangsung lebih dari 2 minggu dan mengganggu aktivitas harian, jangan ragu berkonsultasi dengan psikiater atau psikolog klinis melalui layanan chat privat Halodoc.",
            "Ilustrasi manajemen tidur sehat dan relaksasi malam hari",
            date(2026, 11, 15),
        ),
        (
            "10000000-0000-0000-0000-000000000003",
            "Pentingnya Vaksinasi Influenza Tahunan untuk Keluarga",
            "Vaksin & Imunisasi",
            "Vaksinasi influenza direkomendasikan setiap tahun bagi anak usia di atas 6 bulan, dewasa produktif, hingga lansia karena virus influenza terus bermutasi setiap musim.\n\nKini layanan vaksinasi dapat dilakukan dengan nyaman di rumah melalui Halodoc Homecare oleh tenaga medis berizin dengan standar rantai dingin terjaga.",
            "Keluarga berkonsultasi mengenai jadwal vaksinasi influenza",
            date(2026, 11, 10),
        ),
    ]
    for penulis, judul, kat, isi, alt, tgl in articles_seed:
        db.add(
            Artikel(
                id_penulis=penulis,
                judul=judul,
                isi=isi,
                kategori=kat,
                teks_alternatif=alt,
                status="terbit",
                versi=1,
                tanggal_terbit=tgl,
            )
        )

    # =====================================================================
    # 6. PHARMACY CATALOG & HOMECARE CATALOG (from UI reference)
    # =====================================================================
    products_seed = [
        ("prod-1", "FreshCare Smash Inhaler Sakura 8 ml", "obat", ["Serba di bawah 20rb", "Hemat Borongan"], "Botol", 14000, 18500, False, "Hemat Borongan", 42, "Minyak angin aromaterapi inhaler 4-in-1 dengan aroma sakura untuk meredakan mual, hidung tersumbat, dan masuk angin.", "#F472B6", "20000000-0000-0000-0000-000000000001"),
        ("prod-2", "Cap Lang Minyak Kayu Putih 30 ml", "obat", ["Serba di bawah 20rb", "Pasti Murah"], "Botol", 13700, 16100, False, "Pasti Murah", 65, "Minyak kayu putih alami untuk membantu meredakan perut kembung, mual, masuk angin, dan gatal akibat gigitan serangga.", "#10B981", "20000000-0000-0000-0000-000000000001"),
        ("prod-3", "Paracetamol 500 mg (Strip 10 Tablet)", "obat", ["Serba di bawah 20rb", "Pasti Murah"], "Strip", 6500, 8000, False, "Pasti Murah", 120, "Analgesik dan antipiretik untuk meredakan demam serta nyeri ringan hingga sedang seperti sakit kepala dan sakit gigi.", "#3B82F6", "20000000-0000-0000-0000-000000000002"),
        ("prod-4", "Sangobion Kapsul Tambah Darah (Strip 10)", "susu", ["Pasti Murah"], "Strip", 22500, 26000, False, None, 38, "Suplemen zat besi, vitamin B12, dan asam folat untuk membantu mencegah dan mengatasi anemia defisiensi besi.", "#EF4444", "20000000-0000-0000-0000-000000000002"),
        ("prod-5", "Paket Kontrol Kalori & Serat Halofit", "weight", ["Diet GLP-1", "Hemat Borongan"], "Paket 14 Hari", 185000, 220000, False, "Hasil Optimal", 8, "Suplemen serat larut air dan panduan nutrisi harian yang diawasi ahli gizi untuk mendukung program penurunan berat badan sehat.", "#0A7143", "20000000-0000-0000-0000-000000000003"),
        ("prod-6", "Lelap Kaplet Tidur Berkualitas (Strip 4)", "mental", ["Serba di bawah 20rb"], "Strip", 17900, 21000, False, None, 30, "Suplemen herbal ekstrak valerian dan pala untuk membantu meringankan gangguan sulit tidur.", "#8B5CF6", "20000000-0000-0000-0000-000000000003"),
        ("prod-7", "Cetirizine 10 mg Antihistamin (Strip 10)", "obat", ["Serba di bawah 20rb"], "Strip", 12000, 15000, False, None, 7, "Membantu meredakan gejala alergi seperti rinitis alergi, bersin-bersin, dan urtikaria (biduran).", "#06B6D4", "20000000-0000-0000-0000-000000000004"),
        ("prod-8", "Amoxicillin 500 mg (Resep Dokter)", "obat", ["Obat Keras"], "Strip 10", 19500, 22000, True, "Wajib Resep", 25, "Antibiotik golongan penisilin. Hanya dapat dibeli menggunakan resep elektronik dokter atau unggah resep fisik terverifikasi.", "#E0004D", "20000000-0000-0000-0000-000000000004"),
        ("prod-9", "Vitamin C 500 mg (Strip 10 Tablet)", "susu", ["Serba di bawah 20rb", "Pasti Murah"], "Strip", 11500, 14000, False, "Terlaris", 0, "Suplemen Vitamin C harian untuk membantu menjaga daya tahan tubuh.", "#F59E0B", "20000000-0000-0000-0000-000000000001"),
    ]
    for pid, nama, kat, tags, sat, harga, harga_asli, rx, badge, stok, desk, warna, mitra_id in products_seed:
        db.add(
            ProdukFarmasi(
                id_produk=pid,
                nama_produk=nama,
                kategori=kat,
                tags_json=json.dumps(tags),
                satuan=sat,
                harga=Decimal(str(harga)),
                harga_asli=Decimal(str(harga_asli)),
                wajib_resep=rx,
                badge=badge,
                stok=stok,
                deskripsi=desk,
                warna=warna,
                id_mitra_default=mitra_id,
            )
        )

    homecare_seed = [
        ("hc-1", "homecare", "Vaksin di Rumah", "Vaksinasi Influenza 4 Strain (Influvac Tetra)", 440000, "30 Menit", True, "Halodoc Homecare Bandung", None, None, None, False, [], "Perlindungan terhadap 4 strain virus influenza. Dilakukan oleh tenaga medis tersertifikasi di rumah Anda.", "Sering Dipesan", "20000000-0000-0000-0000-000000000005"),
        ("hc-2", "homecare", "Vaksin di Rumah", "Vaksinasi HPV Nonavalen (Gardasil 9)", 2559000, "30 Menit", True, "Halodoc Homecare Bandung", None, None, None, False, [], "Vaksin HPV 9-valen untuk pencegahan kanker serviks dan infeksi HPV. Jadwal fleksibel di rumah.", "Sering Dipesan", "20000000-0000-0000-0000-000000000005"),
        ("hc-3", "homecare", "Paket Tes Lab", "Medical Check Up Hemat (Kolesterol, Gula, Asam Urat)", 299000, "Hasil 24 Jam (PDF)", True, "Laboratorium Diagnos", None, None, None, False, [], "Meliputi pemeriksaan Kolesterol Total, Trigliserida, Asam Urat, dan Glukosa Puasa. Hasil PDF otomatis masuk ke RME.", "Terlaris", "20000000-0000-0000-0000-000000000005"),
        ("hc-4", "homecare", "Vitamin Booster", "Infus Vitamin C + B-Complex Immune Booster", 385000, "45 Menit", True, "Lab Klinik Prima", None, None, None, False, [], "Membantu memulihkan stamina dan daya tahan tubuh dengan pengawasan dokter sebelum tindakan.", "Baru", "20000000-0000-0000-0000-000000000006"),
        ("hosp-1", "offline", "Rumah Sakit Umum", "Mayapada Hospital Bandung", 150000, "Janji Tatap Muka", False, "Mayapada Hospital Bandung", "Jl. Terusan Buah Batu No. 5, Bandung", Decimal("2.2"), Decimal("5.0"), True, ["Penyakit Dalam", "THT", "Kandungan", "Jantung"], "Layanan janji tatap muka tanpa antre dengan pendampingan gratis haloAssist.", "haloAssist", "20000000-0000-0000-0000-000000000006"),
        ("hosp-2", "offline", "Rumah Sakit Umum", "RS Immanuel Bandung", 150000, "Janji Tatap Muka", False, "RS Immanuel Bandung", "Jl. Kopo No. 161, Situsaeur, Bandung", Decimal("5.6"), Decimal("5.0"), False, ["Kulit & Kelamin", "Anak", "Bedah Umum"], "Rumah sakit umum rujukan lengkap dengan jadwal dokter spesialis fleksibel.", None, "20000000-0000-0000-0000-000000000006"),
        ("hosp-3", "offline", "Rumah Sakit Umum", "RS Santosa Bandung Central", 150000, "Janji Tatap Muka", False, "RS Santosa Bandung Central", "Jl. Kebon Jati No. 38, Bandung", Decimal("6.4"), Decimal("4.9"), True, ["Anak", "Saraf", "Mata", "Gigi"], "Layanan spesialis terpadu dengan gratis pendampingan haloAssist.", "haloAssist", "20000000-0000-0000-0000-000000000006"),
        ("fit-1", "halofit", "Pemula", "Paket Obat Fat Blocker", 390000, "Program 14 Hari", True, "Halofit by Halodoc", None, None, None, False, [], "Kombinasi konsultasi dokter & suplemen penghambat penyerapan lemak.", "Pemula", "20000000-0000-0000-0000-000000000005"),
        ("fit-2", "halofit", "Hasil Optimal", "Paket Injeksi GLP-1", 1450000, "Program 8 Minggu", True, "Halofit by Halodoc", None, None, None, False, [], "Program medis intensif dengan pemantauan dokter & ahli gizi berkala.", "Hasil Optimal", "20000000-0000-0000-0000-000000000005"),
        ("fit-3", "halofit", "Fleksibel", "Konsultasi Diet & Gizi Personal", 120000, "Sesi 30 Menit", True, "Halofit by Halodoc", None, None, None, False, [], "Sesi konsultasi penyusunan meal plan harian bersama dokter spesialis gizi.", "Fleksibel", "20000000-0000-0000-0000-000000000005"),
    ]
    for lid, grp, tipe, nama, harga, dur, home_v, peny, almt, jrk, rat, ha, sp, desk, bdg, mid in homecare_seed:
        db.add(
            LayananHomecare(
                id_layanan=lid,
                grup=grp,
                tipe=tipe,
                nama_layanan=nama,
                harga=Decimal(str(harga)),
                durasi_info=dur,
                kunjungan_rumah=home_v,
                penyedia=peny,
                alamat_penyedia=almt,
                jarak_km=jrk,
                rating=rat,
                halo_assist=ha,
                spesialisasi_json=json.dumps(sp),
                deskripsi=desk,
                badge=bdg,
                id_mitra_default=mid,
            )
        )

    # =====================================================================
    # 7. INITIAL NOTIFICATIONS, AUDIT LOGS & EMERGENCY ACCESS SAMPLE
    # =====================================================================
    db.add(
        Notifikasi(
            id_akun=rai_uid,
            jenis="konsultasi",
            isi_singkat="Ringkasan konsultasi terbaru Anda telah tersedia. Buka menu RME untuk rincian.",
            status_kirim="terkirim",
            percobaan=1,
            waktu=datetime(2026, 11, 12, 10, 35),
        )
    )
    db.add_all(
        [
            JejakAudit(
                pelaku="10000000-0000-0000-0000-000000000001",
                aksi="ubah",
                objek=f"entri_rme:{rai_rme.id_entri}",
                waktu=datetime(2026, 11, 12, 10, 32),
                alamat_jaringan="103.24.10.12",
                nilai_sebelum="status_rme=draf",
                nilai_sesudah="status_rme=ditutup, icd10=J02.9",
            ),
            JejakAudit(
                pelaku="30000000-0000-0000-0000-000000000001",
                aksi="konfigurasi",
                objek="dokter:10000000-0000-0000-0000-000000000004",
                waktu=datetime(2026, 11, 14, 8, 45),
                alamat_jaringan="10.12.0.44",
                nilai_sebelum="status_verifikasi=menunggu",
                nilai_sesudah="status_verifikasi=disetujui",
            ),
        ]
    )
    db.add(
        AksesDarurat(
            id_admin_pengaju="30000000-0000-0000-0000-000000000001",
            id_admin_penyetuju=None,
            id_konsultasi=rai_kons.id_konsultasi,
            alasan_tertulis="Audit kepatuhan sengketa pembayaran konsultasi #KONS-RAI (simulasi UC14).",
            persetujuan_admin_keamanan="menunggu",
        )
    )

    db.commit()
    return True
