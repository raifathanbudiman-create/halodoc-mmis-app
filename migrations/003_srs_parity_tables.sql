-- Migration 003: SRS / IS-RS / DPPL Full Parity Supporting Tables
-- Preserves all 27 core tables from halodoc_mmis_database.sql without destructive changes.
-- Adds persistence for:
--   1. otp_verifikasi       (FR-01.2, FR-01.3, FR-01.8, FR-01.9: 6-digit OTP, 2FA, reset password, 5-fail lockout)
--   2. konfigurasi_sistem   (FR-12.4, NFR-61: Admin-configurable operational parameters & prohibited telemedicine drugs)
--   3. laporan_moderasi     (FR-03.12, FR-12.5: Reported messages & reviews moderation queue)
--   4. profil_keluarga      (FR-01.10: Family Care sub-profiles under patient account)
--   5. dokumen_dokter       (FR-01.5, UC13: Uploaded STR & SIP verification files for Doctors)

CREATE TABLE IF NOT EXISTS otp_verifikasi (
    id_otp          INTEGER PRIMARY KEY AUTOINCREMENT,
    tujuan          VARCHAR(150) NOT NULL,
    kode_otp        VARCHAR(6) NOT NULL,
    keperluan       VARCHAR(20) NOT NULL CHECK (keperluan IN ('register','login_2fa','reset_password')),
    percobaan_gagal SMALLINT NOT NULL DEFAULT 0,
    terkunci_hingga TIMESTAMP NULL,
    kedaluwarsa     TIMESTAMP NOT NULL,
    terpakai        BOOLEAN NOT NULL DEFAULT FALSE,
    waktu_dibuat    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS konfigurasi_sistem (
    kunci            VARCHAR(60) PRIMARY KEY,
    nilai            TEXT NOT NULL,
    deskripsi        VARCHAR(250) NOT NULL,
    diperbarui_oleh  VARCHAR(36) REFERENCES akun(id_akun),
    waktu_diperbarui TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS laporan_moderasi (
    id_laporan     INTEGER PRIMARY KEY AUTOINCREMENT,
    pelapor        VARCHAR(36) NOT NULL REFERENCES akun(id_akun),
    tipe_target    VARCHAR(15) NOT NULL CHECK (tipe_target IN ('pesan','ulasan')),
    id_target      VARCHAR(60) NOT NULL,
    alasan         TEXT NOT NULL,
    status         VARCHAR(20) NOT NULL DEFAULT 'menunggu' CHECK (status IN ('menunggu','ditindaklanjuti','ditolak')),
    tindakan_admin TEXT NULL,
    ditangani_oleh VARCHAR(36) REFERENCES akun(id_akun),
    waktu_dibuat   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profil_keluarga (
    id_keluarga    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_pasien      VARCHAR(36) NOT NULL REFERENCES pasien(id_akun) ON DELETE CASCADE,
    nama           VARCHAR(100) NOT NULL,
    hubungan       VARCHAR(40) NOT NULL,
    tanggal_lahir  DATE NOT NULL,
    jenis_kelamin  VARCHAR(1) NOT NULL CHECK (jenis_kelamin IN ('L','P')),
    alergi         TEXT DEFAULT 'Tidak ada data alergi'
);

CREATE TABLE IF NOT EXISTS dokumen_dokter (
    id_dokumen    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_dokter     VARCHAR(36) NOT NULL REFERENCES dokter(id_akun) ON DELETE CASCADE,
    jenis         VARCHAR(10) NOT NULL CHECK (jenis IN ('STR','SIP')),
    nama_file     VARCHAR(255) NOT NULL,
    jenis_mime    VARCHAR(100) NOT NULL,
    lokasi_file   VARCHAR(500) NOT NULL,
    hash_sha256   VARCHAR(64) NOT NULL,
    waktu_unggah  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
