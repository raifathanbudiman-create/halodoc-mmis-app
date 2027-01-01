"""Pydantic v2 request validation schemas."""
from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=150, description="Email atau nomor ponsel")
    password: str = Field(..., min_length=6, max_length=128)
    otp_code: Optional[str] = Field(None, min_length=6, max_length=6)


class OtpRequestSchema(BaseModel):
    tujuan: str = Field(..., min_length=5, max_length=150)
    keperluan: Literal["register", "login_2fa", "reset_password"] = "register"


class OtpVerifySchema(BaseModel):
    tujuan: str = Field(..., min_length=5, max_length=150)
    kode_otp: str = Field(..., min_length=6, max_length=6)
    keperluan: Literal["register", "login_2fa", "reset_password"] = "register"


class ResetPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=5, max_length=150)
    kode_otp: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=8, max_length=128)


class RegisterRequest(BaseModel):
    peran: Literal["pasien", "dokter", "mitra"] = "pasien"
    nama: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150)
    nomor_ponsel: str = Field(..., min_length=8, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)
    persetujuan_pdp: bool = Field(..., description="Persetujuan UU PDP wajib dicentang")
    otp_code: Optional[str] = Field(None, min_length=6, max_length=6)

    # Patient-specific fields
    tanggal_lahir: Optional[date] = None
    jenis_kelamin: Optional[Literal["L", "P"]] = None
    alergi: Optional[str] = "Tidak ada data alergi"

    # Doctor-specific fields
    spesialisasi: Optional[str] = None
    nomor_str: Optional[str] = None
    nomor_sip: Optional[str] = None
    tarif: Optional[float] = 50000

    # Mitra-specific fields
    jenis_mitra: Optional[Literal["apotek", "laboratorium"]] = None
    nama_mitra: Optional[str] = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Format email tidak valid.")
        return v

    @field_validator("nomor_ponsel")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = v.strip().replace(" ", "").replace("-", "")
        if len(cleaned) < 8:
            raise ValueError("Nomor ponsel minimal 8 digit.")
        return cleaned


class UpdateProfileMetricsRequest(BaseModel):
    tinggi_cm: int = Field(..., ge=50, le=250)
    berat_kg: float = Field(..., ge=10, le=300)
    alergi: Optional[str] = Field(None, max_length=500)


class UpdateRemindersRequest(BaseModel):
    reminders: list[dict]


class UpdateSettingsRequest(BaseModel):
    bahasa: Optional[Literal["ID", "EN"]] = None
    preferensi: Optional[list[dict]] = None


class AddressCreateRequest(BaseModel):
    label: str = Field(..., min_length=2, max_length=50)
    alamat_lengkap: str = Field(..., min_length=5, max_length=500)
    lintang: Optional[float] = Field(None, ge=-90, le=90)
    bujur: Optional[float] = Field(None, ge=-180, le=180)
    catatan: Optional[str] = Field(None, max_length=250)
    telepon_penerima: str = Field(..., min_length=8, max_length=20)


class FamilyMemberRequest(BaseModel):
    nama: str = Field(..., min_length=2, max_length=100)
    hubungan: str = Field(..., min_length=2, max_length=40)
    tanggal_lahir: date
    jenis_kelamin: Literal["L", "P"]
    alergi: Optional[str] = "Tidak ada data alergi"


class SlotCreateRequest(BaseModel):
    waktu_mulai: str = Field(..., description="ISO timestamp YYYY-MM-DDTHH:MM")
    durasi: int = Field(30, ge=15, le=120)

    @field_validator("durasi")
    @classmethod
    def check_multiple_15(cls, v: int) -> int:
        if v % 15 != 0:
            raise ValueError("Durasi slot wajib kelipatan 15 menit (UC02).")
        return v


class BookConsultationRequest(BaseModel):
    id_dokter: str
    id_slot: Optional[str] = None
    jenis: Literal["chat", "video", "audio"] = "chat"
    metode_bayar: str = "QRIS"


class SendMessageRequest(BaseModel):
    isi: str = Field(..., min_length=1, max_length=2000)


class CallSessionRequest(BaseModel):
    mode: Literal["video", "audio"] = "video"
    durasi: int = Field(60, ge=0)
    resolusi: Optional[Literal["240p", "360p", "480p", "720p"]] = "720p"
    laju_bingkai: Optional[float] = Field(30.0, ge=15, le=30)
    direkam: bool = False


class RecommendLabRequest(BaseModel):
    id_layanan: str
    catatan: Optional[str] = Field("", max_length=300)


class ModerationReportRequest(BaseModel):
    tipe_target: Literal["pesan", "ulasan"]
    id_target: str = Field(..., min_length=1, max_length=60)
    alasan: str = Field(..., min_length=5, max_length=500)


class ModerationResolveRequest(BaseModel):
    status: Literal["ditindaklanjuti", "ditolak"]
    tindakan_admin: str = Field(..., min_length=3, max_length=500)


class RxItemInput(BaseModel):
    nama_obat: str = Field(..., min_length=2, max_length=150)
    bentuk_sediaan: str = Field("Tablet", max_length=50)
    kekuatan: Optional[str] = Field("500 mg", max_length=50)
    dosis: str = Field("1 tablet", max_length=100)
    aturan_pakai: str = Field("3 kali sehari sesudah makan", max_length=250)
    jumlah: int = Field(10, ge=1, le=1000)
    durasi: int = Field(5, ge=1, le=90)


class CloseConsultationRequest(BaseModel):
    keluhan_utama: str = Field(..., min_length=3)
    anamnesis: str = Field(..., min_length=3)
    hasil_pengamatan: Optional[str] = ""
    diagnosis_icd10: str = Field(..., min_length=2, max_length=10)
    rencana_tata_laksana: str = Field(..., min_length=3)
    resep_items: List[RxItemInput] = []


class ReviewConsultationRequest(BaseModel):
    peringkat: int = Field(..., ge=1, le=5)
    teks: Optional[str] = Field(None, max_length=500)


class AddendumCreateRequest(BaseModel):
    nilai_sesudah: str = Field(..., min_length=3)


class RmeAccessRequest(BaseModel):
    id_dokter: str
    status: Literal["diminta", "disetujui", "ditolak", "dicabut"]


class CartItemInput(BaseModel):
    id_produk: str
    qty: int = Field(..., ge=1, le=100)


class PharmacyCheckoutRequest(BaseModel):
    items: List[CartItemInput] = Field(..., min_length=1)
    id_alamat: int
    id_resep: Optional[str] = None
    id_mitra: Optional[str] = None
    use_coins: bool = False
    metode_bayar: str = "QRIS"


class UpdateOrderStatusRequest(BaseModel):
    status: Literal["diterima", "disiapkan", "dikirim", "selesai", "dibatalkan"]


class RateOrderRequest(BaseModel):
    penilaian: int = Field(..., ge=1, le=5)


class LabOrderCreateRequest(BaseModel):
    id_layanan: str
    tanggal: str
    jam: str
    metode: Literal["kunjungan", "sampel_di_rumah"] = "sampel_di_rumah"
    metode_bayar: str = "QRIS"
    id_mitra: Optional[str] = None
    id_dokter: Optional[str] = None


class LabStatusUpdateRequest(BaseModel):
    status: Literal["dijadwalkan", "sampel_diambil", "hasil_terbit", "dibatalkan"]


class ArticleCreateRequest(BaseModel):
    judul: str = Field(..., min_length=5, max_length=250)
    kategori: str = Field(..., min_length=2, max_length=100)
    isi: str = Field(..., min_length=20)
    teks_alternatif: str = Field(..., min_length=3, max_length=255)
    status: Literal["draf", "ditinjau", "terbit", "ditarik"] = "draf"


class ArticleReviewRequest(BaseModel):
    action: Literal["submit", "approve", "reject", "withdraw"]
    catatan_revisi: Optional[str] = Field("", max_length=500)


class AccountStatusRequest(BaseModel):
    status_akun: Literal["aktif", "ditangguhkan"]
    alasan: str = Field(..., min_length=5, max_length=300)


class MitraCreateRequest(BaseModel):
    nama: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150)
    nomor_ponsel: str = Field(..., min_length=8, max_length=20)
    password: str = Field("Mitra123!", min_length=8, max_length=128)
    jenis: Literal["apotek", "laboratorium"]
    nama_mitra: str = Field(..., min_length=2, max_length=150)
    kredensial_api: Optional[str] = None


class SystemConfigUpdateRequest(BaseModel):
    durasi_konsultasi_menit: Optional[int] = Field(None, ge=15, le=120)
    batas_tindak_lanjut_hari: Optional[int] = Field(None, ge=1, le=30)
    maks_upload_mb: Optional[int] = Field(None, ge=5, le=50)
    retensi_rme_tahun: Optional[int] = Field(None, ge=5, le=100)
    masa_berlaku_resep_hari: Optional[int] = Field(None, ge=7, le=90)
    obat_terlarang_telemedisin: Optional[List[str]] = None


class VerifyDoctorRequest(BaseModel):
    approved: bool
    catatan: Optional[str] = ""


class EmergencyAccessCreateRequest(BaseModel):
    id_konsultasi: str
    alasan_tertulis: str = Field(..., min_length=10)


class EmergencyAccessDecisionRequest(BaseModel):
    status: Literal["disetujui", "ditolak"]


class HildaAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)


class SymptomPredictionRequest(BaseModel):
    symptoms: List[str] = Field(default_factory=list)
    keluhan_teks: Optional[str] = Field("", max_length=1000)
    durasi_hari: int = Field(2, ge=1, le=90)
    suhu_tubuh: Optional[float] = Field(37.0, ge=34.0, le=43.0)
    tingkat_keparahan: int = Field(4, ge=1, le=10)


class CardiometabolicPredictionRequest(BaseModel):
    usia: int = Field(..., ge=10, le=110)
    jenis_kelamin: Literal["L", "P"] = "L"
    tinggi_cm: float = Field(..., ge=100, le=240)
    berat_kg: float = Field(..., ge=25, le=250)
    tekanan_sistolik: int = Field(120, ge=80, le=240)
    gula_darah_puasa: int = Field(95, ge=50, le=400)
    olahraga_per_minggu: int = Field(2, ge=0, le=7)
    jam_tidur: float = Field(7.0, ge=3.0, le=14.0)
    merokok: bool = False
    riwayat_keluarga: bool = False
    target_defisit_kkal_harian: int = Field(300, ge=0, le=1000)
