-- =====================================================================
-- MIGRATION 002: AI Health Prediction History Table
-- Target DBMS: PostgreSQL 15+ (compatible with SQLite via SQLAlchemy)
-- Purpose:
--   Persist user health predictions (symptom triage, cardiometabolic risk
--   & BMI projection, personal healthcare cost & refill forecast) linked
--   to akun(id_akun) without altering existing MMIS core tables.
-- =====================================================================

CREATE TABLE IF NOT EXISTS riwayat_prediksi (
    id_prediksi UUID PRIMARY KEY,
    id_akun UUID NOT NULL REFERENCES akun(id_akun) ON DELETE CASCADE,
    jenis_prediksi VARCHAR(30) NOT NULL
        CHECK (jenis_prediksi IN ('gejala_triage','risiko_kardiometabolik','biaya_kontrol')),
    ringkasan VARCHAR(250) NOT NULL,
    tingkat_risiko VARCHAR(20) NOT NULL
        CHECK (tingkat_risiko IN ('rendah','sedang','tinggi','darurat')),
    skor_utama NUMERIC(5,2) NOT NULL,
    input_json TEXT NOT NULL,
    hasil_json TEXT NOT NULL,
    waktu_dibuat TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_riwayat_prediksi_akun_waktu
    ON riwayat_prediksi(id_akun, waktu_dibuat DESC);
