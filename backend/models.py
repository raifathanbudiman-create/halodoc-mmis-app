"""SQLAlchemy 2.0 ORM models strictly matching halodoc_mmis_database.sql (27 core tables)
plus documented extension tables from migrations/001_halodoc_mmis_extensions.sql.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class GUID(TypeDecorator):
    """Platform-independent UUID type: native PostgreSQL UUID, String(36) on SQLite."""

    impl = String(36)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=False))
        return dialect.type_descriptor(String(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return str(uuid.UUID(str(value)))

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return str(value)


def new_uuid() -> str:
    return str(uuid.uuid4())


# =====================================================================
# 1. CORE ACCOUNT & SUBCLASS TABLES (halodoc_mmis_database.sql)
# =====================================================================


class Akun(Base):
    __tablename__ = "akun"
    __table_args__ = (
        CheckConstraint("peran IN ('pasien','dokter','mitra','admin')", name="ck_akun_peran"),
        CheckConstraint(
            "status_akun IN ('aktif','menunggu_verifikasi','ditangguhkan','dihapus')",
            name="ck_akun_status",
        ),
    )

    id_akun: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    peran: Mapped[str] = mapped_column(String(10), nullable=False)
    nama: Mapped[str] = mapped_column(String(100), nullable=False)
    nomor_ponsel: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    email: Mapped[Optional[str]] = mapped_column(String(150), unique=True, nullable=True)
    hash_kata_sandi: Mapped[str] = mapped_column(String(255), nullable=False)
    status_akun: Mapped[str] = mapped_column(String(25), nullable=False, default="aktif")
    waktu_dibuat: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

    pasien: Mapped[Optional["Pasien"]] = relationship(back_populates="akun", uselist=False)
    dokter: Mapped[Optional["Dokter"]] = relationship(back_populates="akun", uselist=False)
    mitra: Mapped[Optional["Mitra"]] = relationship(back_populates="akun", uselist=False)
    admin: Mapped[Optional["Admin"]] = relationship(back_populates="akun", uselist=False)


class Pasien(Base):
    __tablename__ = "pasien"
    __table_args__ = (
        CheckConstraint("jenis_kelamin IN ('L','P')", name="ck_pasien_jk"),
    )

    id_akun: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), primary_key=True)
    tanggal_lahir: Mapped[date] = mapped_column(Date, nullable=False)
    jenis_kelamin: Mapped[str] = mapped_column(String(1), nullable=False)
    alergi: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    akun: Mapped["Akun"] = relationship(back_populates="pasien")
    profil_kesehatan: Mapped[Optional["ProfilKesehatan"]] = relationship(
        back_populates="pasien", uselist=False
    )


class Dokter(Base):
    __tablename__ = "dokter"
    __table_args__ = (
        CheckConstraint(
            "status_verifikasi IN ('menunggu','disetujui','ditolak')",
            name="ck_dokter_verif",
        ),
        CheckConstraint("tarif >= 0", name="ck_dokter_tarif"),
    )

    id_akun: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), primary_key=True)
    spesialisasi: Mapped[str] = mapped_column(String(100), nullable=False)
    nomor_str: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    nomor_sip: Mapped[str] = mapped_column(String(50), nullable=False)
    status_verifikasi: Mapped[str] = mapped_column(String(15), nullable=False, default="menunggu")
    tarif: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    akun: Mapped["Akun"] = relationship(back_populates="dokter")


class Mitra(Base):
    __tablename__ = "mitra"
    __table_args__ = (
        CheckConstraint("jenis IN ('apotek','laboratorium')", name="ck_mitra_jenis"),
    )

    id_akun: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), primary_key=True)
    jenis: Mapped[str] = mapped_column(String(20), nullable=False)
    nama_mitra: Mapped[str] = mapped_column(String(150), nullable=False)
    kredensial_api: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status_aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    akun: Mapped["Akun"] = relationship(back_populates="mitra")


class Admin(Base):
    __tablename__ = "admin"
    __table_args__ = (
        CheckConstraint(
            "peran_admin IN ('Operasional','Klinis','Keamanan')",
            name="ck_admin_peran",
        ),
    )

    id_akun: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), primary_key=True)
    peran_admin: Mapped[str] = mapped_column(String(20), nullable=False)

    akun: Mapped["Akun"] = relationship(back_populates="admin")


class Persetujuan(Base):
    __tablename__ = "persetujuan"
    __table_args__ = (
        CheckConstraint("status IN ('diberikan','dicabut')", name="ck_persetujuan_status"),
    )

    id_persetujuan: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_akun: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    versi_teks: Mapped[str] = mapped_column(String(20), nullable=False)
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    status: Mapped[str] = mapped_column(String(10), nullable=False)


# =====================================================================
# 2. SCHEDULE, CONSULTATION, REVIEW, MULTIMEDIA & CALL SESSION
# =====================================================================


class JadwalDokter(Base):
    __tablename__ = "jadwal_dokter"
    __table_args__ = (
        UniqueConstraint("id_dokter", "waktu_mulai", name="uq_jadwal_dokter_waktu"),
        CheckConstraint("durasi > 0 AND durasi % 15 = 0", name="ck_jadwal_durasi"),
        CheckConstraint("status IN ('tersedia','terpesan','nonaktif')", name="ck_jadwal_status"),
    )

    id_slot: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_dokter: Mapped[str] = mapped_column(GUID(), ForeignKey("dokter.id_akun"), nullable=False)
    waktu_mulai: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    durasi: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(15), nullable=False)


class Konsultasi(Base):
    __tablename__ = "konsultasi"
    __table_args__ = (
        CheckConstraint("jenis IN ('chat','video','audio')", name="ck_konsultasi_jenis"),
        CheckConstraint(
            "status IN ('menunggu_pembayaran','menunggu_dokter','berlangsung','selesai','dibatalkan')",
            name="ck_konsultasi_status",
        ),
        CheckConstraint("biaya >= 0", name="ck_konsultasi_biaya"),
        CheckConstraint("batas_tindak_lanjut > 0", name="ck_konsultasi_batas"),
        CheckConstraint(
            "waktu_selesai IS NULL OR waktu_selesai >= waktu_mulai",
            name="ck_konsultasi_waktu",
        ),
        Index("idx_konsultasi_pasien", "id_pasien"),
        Index("idx_konsultasi_dokter", "id_dokter"),
        Index("idx_konsultasi_waktu", "waktu_mulai"),
    )

    id_konsultasi: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_pasien: Mapped[str] = mapped_column(GUID(), ForeignKey("pasien.id_akun"), nullable=False)
    id_dokter: Mapped[str] = mapped_column(GUID(), ForeignKey("dokter.id_akun"), nullable=False)
    id_slot: Mapped[str] = mapped_column(
        GUID(), ForeignKey("jadwal_dokter.id_slot"), nullable=False, unique=True
    )
    jenis: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    waktu_mulai: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    waktu_selesai: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    biaya: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    batas_tindak_lanjut: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=7)


class Ulasan(Base):
    __tablename__ = "ulasan"
    __table_args__ = (
        CheckConstraint("peringkat BETWEEN 1 AND 5", name="ck_ulasan_peringkat"),
    )

    id_ulasan: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_konsultasi: Mapped[str] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=False, unique=True
    )
    peringkat: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    teks: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class Media(Base):
    __tablename__ = "media"
    __table_args__ = (
        CheckConstraint(
            "jenis_mime IN ('image/jpeg','image/png','image/heic','audio/aac','audio/opus','application/pdf')",
            name="ck_media_mime",
        ),
        CheckConstraint("ukuran BETWEEN 0 AND 20971520", name="ck_media_ukuran"),
    )

    id_media: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_konsultasi: Mapped[str] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=False
    )
    jenis_mime: Mapped[str] = mapped_column(String(100), nullable=False)
    ukuran: Mapped[int] = mapped_column(BigInteger, nullable=False)
    lokasi_penyimpanan: Mapped[str] = mapped_column(String(500), nullable=False)
    hash: Mapped[str] = mapped_column(String(64), nullable=False)
    waktu_unggah: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class Pesan(Base):
    __tablename__ = "pesan"
    __table_args__ = (
        CheckConstraint("tipe IN ('teks','gambar','audio','dokumen')", name="ck_pesan_tipe"),
        CheckConstraint(
            "status_kirim IN ('antre','terkirim','dibaca','gagal')",
            name="ck_pesan_status",
        ),
        CheckConstraint(
            "(tipe = 'teks' AND isi IS NOT NULL) OR (tipe <> 'teks' AND id_media IS NOT NULL)",
            name="ck_pesan_konten",
        ),
    )

    id_pesan: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_konsultasi: Mapped[str] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=False
    )
    id_pengirim: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    tipe: Mapped[str] = mapped_column(String(10), nullable=False)
    isi: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    id_media: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("media.id_media"), nullable=True
    )
    status_kirim: Mapped[str] = mapped_column(String(15), nullable=False, default="terkirim")
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class SesiPanggilan(Base):
    __tablename__ = "sesi_panggilan"
    __table_args__ = (
        CheckConstraint("mode IN ('video','audio')", name="ck_sesi_mode"),
        CheckConstraint("durasi >= 0", name="ck_sesi_durasi"),
        CheckConstraint(
            "resolusi IN ('240p','360p','480p','720p') OR resolusi IS NULL",
            name="ck_sesi_resolusi",
        ),
        CheckConstraint(
            "laju_bingkai BETWEEN 15 AND 30 OR laju_bingkai IS NULL",
            name="ck_sesi_fps",
        ),
    )

    id_sesi: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_konsultasi: Mapped[str] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(10), nullable=False)
    waktu_mulai: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    durasi: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resolusi: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    laju_bingkai: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    direkam: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


# =====================================================================
# 3. ELECTRONIC MEDICAL RECORD (RME), ADDENDUM & ACCESS
# =====================================================================


class EntriRME(Base):
    __tablename__ = "entri_rme"
    __table_args__ = (
        CheckConstraint("versi >= 1", name="ck_rme_versi"),
        CheckConstraint("status_rme IN ('draf','ditutup')", name="ck_rme_status"),
    )

    id_entri: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_konsultasi: Mapped[str] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=False, unique=True
    )
    keluhan_utama: Mapped[str] = mapped_column(Text, nullable=False)
    anamnesis: Mapped[str] = mapped_column(Text, nullable=False)
    hasil_pengamatan: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    diagnosis_icd10: Mapped[str] = mapped_column(String(10), nullable=False)
    rencana_tata_laksana: Mapped[str] = mapped_column(Text, nullable=False)
    versi: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    status_rme: Mapped[str] = mapped_column(String(10), nullable=False, default="draf")
    waktu_dibuat: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class Addendum(Base):
    __tablename__ = "addendum"

    id_addendum: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_entri: Mapped[str] = mapped_column(GUID(), ForeignKey("entri_rme.id_entri"), nullable=False)
    penulis: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    nilai_sebelum: Mapped[str] = mapped_column(Text, nullable=False)
    nilai_sesudah: Mapped[str] = mapped_column(Text, nullable=False)


class AksesRME(Base):
    __tablename__ = "akses_rme"
    __table_args__ = (
        CheckConstraint(
            "status IN ('diminta','disetujui','ditolak','dicabut')",
            name="ck_akses_rme_status",
        ),
    )

    id_akses: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_pasien: Mapped[str] = mapped_column(GUID(), ForeignKey("pasien.id_akun"), nullable=False)
    id_dokter: Mapped[str] = mapped_column(GUID(), ForeignKey("dokter.id_akun"), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


# =====================================================================
# 4. PRESCRIPTIONS, PHARMACY ORDERS, LAB & PAYMENTS
# =====================================================================


class Resep(Base):
    __tablename__ = "resep"
    __table_args__ = (
        CheckConstraint("sumber IN ('elektronik','fisik')", name="ck_resep_sumber"),
        CheckConstraint("masa_berlaku > 0", name="ck_resep_masa"),
        CheckConstraint(
            "status IN ('terbit','diteruskan','kedaluwarsa','selesai')",
            name="ck_resep_status",
        ),
    )

    id_resep: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_konsultasi: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=True, unique=True
    )
    sumber: Mapped[str] = mapped_column(String(10), nullable=False)
    tanggal_terbit: Mapped[date] = mapped_column(Date, nullable=False)
    masa_berlaku: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=30)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="terbit")
    kode_verifikasi: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)


class ItemResep(Base):
    __tablename__ = "item_resep"
    __table_args__ = (
        CheckConstraint("jumlah BETWEEN 1 AND 1000", name="ck_item_resep_jumlah"),
        CheckConstraint("durasi > 0", name="ck_item_resep_durasi"),
        Index("idx_item_resep_nama", "nama_obat"),
    )

    id_item: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_resep: Mapped[str] = mapped_column(GUID(), ForeignKey("resep.id_resep"), nullable=False)
    nama_obat: Mapped[str] = mapped_column(String(150), nullable=False)
    bentuk_sediaan: Mapped[str] = mapped_column(String(50), nullable=False)
    kekuatan: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    dosis: Mapped[str] = mapped_column(String(100), nullable=False)
    aturan_pakai: Mapped[str] = mapped_column(String(250), nullable=False)
    jumlah: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    durasi: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class AlamatPengiriman(Base):
    __tablename__ = "alamat_pengiriman"

    id_alamat: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_pasien: Mapped[str] = mapped_column(GUID(), ForeignKey("pasien.id_akun"), nullable=False)
    label: Mapped[str] = mapped_column(String(50), nullable=False)
    alamat_lengkap: Mapped[str] = mapped_column(String(500), nullable=False)
    lintang: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7), nullable=True)
    bujur: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7), nullable=True)
    catatan: Mapped[Optional[str]] = mapped_column(String(250), nullable=True)
    telepon_penerima: Mapped[str] = mapped_column(String(20), nullable=False)


class PesananObat(Base):
    __tablename__ = "pesanan_obat"
    __table_args__ = (
        CheckConstraint(
            "status IN ('diterima','disiapkan','dikirim','selesai','dibatalkan')",
            name="ck_pesanan_obat_status",
        ),
        CheckConstraint("penilaian BETWEEN 1 AND 5 OR penilaian IS NULL", name="ck_pesanan_obat_penilaian"),
        Index("idx_pesanan_obat_waktu", "waktu"),
        Index("idx_pesanan_obat_status", "status"),
    )

    id_pesanan: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_resep: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("resep.id_resep"), nullable=True
    )
    id_pasien: Mapped[str] = mapped_column(GUID(), ForeignKey("pasien.id_akun"), nullable=False)
    id_mitra: Mapped[str] = mapped_column(GUID(), ForeignKey("mitra.id_akun"), nullable=False)
    id_alamat: Mapped[int] = mapped_column(
        Integer, ForeignKey("alamat_pengiriman.id_alamat"), nullable=False
    )
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="diterima")
    penilaian: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)


class PesananLab(Base):
    __tablename__ = "pesanan_lab"
    __table_args__ = (
        CheckConstraint("metode IN ('kunjungan','sampel_di_rumah')", name="ck_pesanan_lab_metode"),
        CheckConstraint(
            "status IN ('dijadwalkan','sampel_diambil','hasil_terbit','dibatalkan')",
            name="ck_pesanan_lab_status",
        ),
    )

    id_pesanan_lab: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_pasien: Mapped[str] = mapped_column(GUID(), ForeignKey("pasien.id_akun"), nullable=False)
    id_dokter: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("dokter.id_akun"), nullable=True
    )
    id_mitra: Mapped[str] = mapped_column(GUID(), ForeignKey("mitra.id_akun"), nullable=False)
    jenis_tes: Mapped[str] = mapped_column(String(150), nullable=False)
    jadwal: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    metode: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="dijadwalkan")


class HasilLab(Base):
    __tablename__ = "hasil_lab"
    __table_args__ = (
        CheckConstraint("versi >= 1", name="ck_hasil_lab_versi"),
        CheckConstraint("status IN ('berlaku','digantikan')", name="ck_hasil_lab_status"),
    )

    id_hasil: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_pesanan_lab: Mapped[str] = mapped_column(
        GUID(), ForeignKey("pesanan_lab.id_pesanan_lab"), nullable=False
    )
    id_entri_rme: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("entri_rme.id_entri"), nullable=True
    )
    berkas_pdf: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    versi: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="berlaku")
    tanggal_pemeriksaan: Mapped[date] = mapped_column(Date, nullable=False)


class Pembayaran(Base):
    __tablename__ = "pembayaran"
    __table_args__ = (
        CheckConstraint("jenis_referensi IN ('konsultasi','obat','lab')", name="ck_pembayaran_ref"),
        CheckConstraint("jumlah > 0", name="ck_pembayaran_jumlah"),
        CheckConstraint(
            "status IN ('menunggu','berhasil','gagal','kedaluwarsa','dikembalikan')",
            name="ck_pembayaran_status",
        ),
        CheckConstraint(
            "(jenis_referensi = 'konsultasi' AND id_konsultasi IS NOT NULL AND id_pesanan_obat IS NULL AND id_pesanan_lab IS NULL) "
            "OR (jenis_referensi = 'obat' AND id_konsultasi IS NULL AND id_pesanan_obat IS NOT NULL AND id_pesanan_lab IS NULL) "
            "OR (jenis_referensi = 'lab' AND id_konsultasi IS NULL AND id_pesanan_obat IS NULL AND id_pesanan_lab IS NOT NULL)",
            name="ck_pembayaran_target",
        ),
        Index("idx_pembayaran_status_waktu", "status", "waktu_bayar"),
    )

    id_pembayaran: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_pasien: Mapped[str] = mapped_column(GUID(), ForeignKey("pasien.id_akun"), nullable=False)
    jenis_referensi: Mapped[str] = mapped_column(String(15), nullable=False)
    id_konsultasi: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=True
    )
    id_pesanan_obat: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("pesanan_obat.id_pesanan"), nullable=True
    )
    id_pesanan_lab: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("pesanan_lab.id_pesanan_lab"), nullable=True
    )
    jumlah: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="menunggu")
    referensi_penyedia: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    batas_waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    waktu_bayar: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


# =====================================================================
# 5. ARTICLES, NOTIFICATIONS, AUDIT TRAIL & EMERGENCY ACCESS
# =====================================================================


class Artikel(Base):
    __tablename__ = "artikel"
    __table_args__ = (
        CheckConstraint("status IN ('draf','ditinjau','terbit','ditarik')", name="ck_artikel_status"),
        CheckConstraint("versi >= 1", name="ck_artikel_versi"),
    )

    id_artikel: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_penulis: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    judul: Mapped[str] = mapped_column(String(250), nullable=False)
    isi: Mapped[str] = mapped_column(Text, nullable=False)
    kategori: Mapped[str] = mapped_column(String(100), nullable=False)
    gambar_utama: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    teks_alternatif: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="terbit")
    versi: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    tanggal_terbit: Mapped[Optional[date]] = mapped_column(Date, nullable=True)


class PreferensiNotifikasi(Base):
    __tablename__ = "preferensi_notifikasi"
    __table_args__ = (
        UniqueConstraint("id_akun", "jenis", "kanal", name="uq_pref_notif"),
        CheckConstraint(
            "kanal IN ('push','sms','email','dalam_aplikasi')",
            name="ck_pref_notif_kanal",
        ),
    )

    id_preferensi: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_akun: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    jenis: Mapped[str] = mapped_column(String(50), nullable=False)
    kanal: Mapped[str] = mapped_column(String(20), nullable=False)
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Notifikasi(Base):
    __tablename__ = "notifikasi"
    __table_args__ = (
        CheckConstraint("status_kirim IN ('antre','terkirim','gagal')", name="ck_notif_status"),
        CheckConstraint("percobaan BETWEEN 0 AND 3", name="ck_notif_percobaan"),
    )

    id_notifikasi: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_akun: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    jenis: Mapped[str] = mapped_column(String(50), nullable=False)
    isi_singkat: Mapped[str] = mapped_column(String(160), nullable=False)
    status_kirim: Mapped[str] = mapped_column(String(10), nullable=False, default="terkirim")
    percobaan: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class JejakAudit(Base):
    __tablename__ = "jejak_audit"
    __table_args__ = (
        CheckConstraint(
            "aksi IN ('akses','ubah','hapus','masuk','konfigurasi')",
            name="ck_audit_aksi",
        ),
    )

    id_log: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    pelaku: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    aksi: Mapped[str] = mapped_column(String(15), nullable=False)
    objek: Mapped[str] = mapped_column(String(150), nullable=False)
    waktu: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    alamat_jaringan: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    nilai_sebelum: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    nilai_sesudah: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class AksesDarurat(Base):
    __tablename__ = "akses_darurat"
    __table_args__ = (
        CheckConstraint(
            "persetujuan_admin_keamanan IN ('menunggu','disetujui','ditolak')",
            name="ck_darurat_status",
        ),
        CheckConstraint(
            "waktu_selesai IS NULL OR waktu_mulai IS NULL OR waktu_selesai >= waktu_mulai",
            name="ck_darurat_waktu",
        ),
    )

    id_akses_darurat: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_admin_pengaju: Mapped[str] = mapped_column(
        GUID(), ForeignKey("admin.id_akun"), nullable=False
    )
    id_admin_penyetuju: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("admin.id_akun"), nullable=True
    )
    id_konsultasi: Mapped[str] = mapped_column(
        GUID(), ForeignKey("konsultasi.id_konsultasi"), nullable=False
    )
    alasan_tertulis: Mapped[str] = mapped_column(Text, nullable=False)
    persetujuan_admin_keamanan: Mapped[str] = mapped_column(
        String(10), nullable=False, default="menunggu"
    )
    waktu_mulai: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    waktu_selesai: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


# =====================================================================
# 6. DOCUMENTED EXTENSION TABLES (migrations/001_halodoc_mmis_extensions.sql)
# =====================================================================


class ProfilKesehatan(Base):
    __tablename__ = "profil_kesehatan"

    id_akun: Mapped[str] = mapped_column(
        GUID(), ForeignKey("pasien.id_akun", ondelete="CASCADE"), primary_key=True
    )
    tinggi_cm: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=165)
    berat_kg: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("60.0"))
    halocoins: Mapped[int] = mapped_column(Integer, nullable=False, default=12500)
    bahasa: Mapped[str] = mapped_column(String(5), nullable=False, default="ID")
    pengingat_obat_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    pasien: Mapped["Pasien"] = relationship(back_populates="profil_kesehatan")


class ProdukFarmasi(Base):
    __tablename__ = "produk_farmasi"

    id_produk: Mapped[str] = mapped_column(String(40), primary_key=True)
    nama_produk: Mapped[str] = mapped_column(String(200), nullable=False)
    kategori: Mapped[str] = mapped_column(String(40), nullable=False)
    tags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    satuan: Mapped[str] = mapped_column(String(50), nullable=False)
    harga: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    harga_asli: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    wajib_resep: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    badge: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    stok: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deskripsi: Mapped[str] = mapped_column(Text, nullable=False)
    warna: Mapped[str] = mapped_column(String(20), nullable=False, default="#E0004D")
    id_mitra_default: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("mitra.id_akun"), nullable=True
    )


class LayananHomecare(Base):
    __tablename__ = "layanan_homecare"

    id_layanan: Mapped[str] = mapped_column(String(40), primary_key=True)
    grup: Mapped[str] = mapped_column(String(20), nullable=False)
    tipe: Mapped[str] = mapped_column(String(60), nullable=False)
    nama_layanan: Mapped[str] = mapped_column(String(200), nullable=False)
    harga: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    durasi_info: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    kunjungan_rumah: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    penyedia: Mapped[str] = mapped_column(String(150), nullable=False)
    alamat_penyedia: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    jarak_km: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2), nullable=True)
    rating: Mapped[Optional[Decimal]] = mapped_column(Numeric(3, 2), nullable=True)
    halo_assist: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    spesialisasi_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    deskripsi: Mapped[str] = mapped_column(Text, nullable=False)
    badge: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    id_mitra_default: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("mitra.id_akun"), nullable=True
    )


class DetailPesananObat(Base):
    __tablename__ = "detail_pesanan_obat"

    id_detail: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_pesanan: Mapped[str] = mapped_column(
        GUID(), ForeignKey("pesanan_obat.id_pesanan", ondelete="CASCADE"), nullable=False
    )
    id_produk: Mapped[Optional[str]] = mapped_column(
        String(40), ForeignKey("produk_farmasi.id_produk"), nullable=True
    )
    nama_produk: Mapped[str] = mapped_column(String(200), nullable=False)
    qty: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    harga_satuan: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class RiwayatPrediksi(Base):
    __tablename__ = "riwayat_prediksi"
    __table_args__ = (
        CheckConstraint(
            "jenis_prediksi IN ('gejala_triage','risiko_kardiometabolik','biaya_kontrol')",
            name="ck_prediksi_jenis",
        ),
        CheckConstraint(
            "tingkat_risiko IN ('rendah','sedang','tinggi','darurat')",
            name="ck_prediksi_risiko",
        ),
        Index("idx_riwayat_prediksi_akun_waktu", "id_akun", "waktu_dibuat"),
    )

    id_prediksi: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    id_akun: Mapped[str] = mapped_column(
        GUID(), ForeignKey("akun.id_akun", ondelete="CASCADE"), nullable=False
    )
    jenis_prediksi: Mapped[str] = mapped_column(String(30), nullable=False)
    ringkasan: Mapped[str] = mapped_column(String(250), nullable=False)
    tingkat_risiko: Mapped[str] = mapped_column(String(20), nullable=False)
    skor_utama: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    input_json: Mapped[str] = mapped_column(Text, nullable=False)
    hasil_json: Mapped[str] = mapped_column(Text, nullable=False)
    waktu_dibuat: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


# =====================================================================
# 7. SRS / IS-RS / DPPL PARITY TABLES (migrations/003_srs_parity_tables.sql)
# =====================================================================


class OtpVerifikasi(Base):
    __tablename__ = "otp_verifikasi"
    __table_args__ = (
        CheckConstraint(
            "keperluan IN ('register','login_2fa','reset_password')",
            name="ck_otp_keperluan",
        ),
    )

    id_otp: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tujuan: Mapped[str] = mapped_column(String(150), nullable=False)
    kode_otp: Mapped[str] = mapped_column(String(6), nullable=False)
    keperluan: Mapped[str] = mapped_column(String(20), nullable=False)
    percobaan_gagal: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    terkunci_hingga: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    kedaluwarsa: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    terpakai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    waktu_dibuat: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class KonfigurasiSistem(Base):
    __tablename__ = "konfigurasi_sistem"

    kunci: Mapped[str] = mapped_column(String(60), primary_key=True)
    nilai: Mapped[str] = mapped_column(Text, nullable=False)
    deskripsi: Mapped[str] = mapped_column(String(250), nullable=False)
    diperbarui_oleh: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("akun.id_akun"), nullable=True
    )
    waktu_diperbarui: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class LaporanModerasi(Base):
    __tablename__ = "laporan_moderasi"
    __table_args__ = (
        CheckConstraint("tipe_target IN ('pesan','ulasan')", name="ck_mod_tipe"),
        CheckConstraint("status IN ('menunggu','ditindaklanjuti','ditolak')", name="ck_mod_status"),
    )

    id_laporan: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pelapor: Mapped[str] = mapped_column(GUID(), ForeignKey("akun.id_akun"), nullable=False)
    tipe_target: Mapped[str] = mapped_column(String(15), nullable=False)
    id_target: Mapped[str] = mapped_column(String(60), nullable=False)
    alasan: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="menunggu")
    tindakan_admin: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ditangani_oleh: Mapped[Optional[str]] = mapped_column(
        GUID(), ForeignKey("akun.id_akun"), nullable=True
    )
    waktu_dibuat: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class ProfilKeluarga(Base):
    __tablename__ = "profil_keluarga"
    __table_args__ = (
        CheckConstraint("jenis_kelamin IN ('L','P')", name="ck_keluarga_jk"),
    )

    id_keluarga: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_pasien: Mapped[str] = mapped_column(
        GUID(), ForeignKey("pasien.id_akun", ondelete="CASCADE"), nullable=False
    )
    nama: Mapped[str] = mapped_column(String(100), nullable=False)
    hubungan: Mapped[str] = mapped_column(String(40), nullable=False)
    tanggal_lahir: Mapped[date] = mapped_column(Date, nullable=False)
    jenis_kelamin: Mapped[str] = mapped_column(String(1), nullable=False)
    alergi: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default="Tidak ada data alergi")


class DokumenDokter(Base):
    __tablename__ = "dokumen_dokter"
    __table_args__ = (
        CheckConstraint("jenis IN ('STR','SIP')", name="ck_dokumen_jenis"),
    )

    id_dokumen: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_dokter: Mapped[str] = mapped_column(
        GUID(), ForeignKey("dokter.id_akun", ondelete="CASCADE"), nullable=False
    )
    jenis: Mapped[str] = mapped_column(String(10), nullable=False)
    nama_file: Mapped[str] = mapped_column(String(255), nullable=False)
    jenis_mime: Mapped[str] = mapped_column(String(100), nullable=False)
    lokasi_file: Mapped[str] = mapped_column(String(500), nullable=False)
    hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    waktu_unggah: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
