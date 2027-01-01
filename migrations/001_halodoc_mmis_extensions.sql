-- =====================================================================
-- MIGRATION 001: Halodoc MMIS Full-Stack Schema Refinements & Extensions
-- Target DBMS: PostgreSQL 15+ (compatible with halodoc_mmis_database.sql)
-- Purpose:
--   1. Preserve all 27 original tables, PKs, FKs, and constraints.
--   2. Allow physical uploaded prescriptions (UC06, sumber='fisik') without
--      an in-app consultation (resep.id_konsultasi NULLABLE).
--   3. Allow OTC pharmacy orders (UC07) without a doctor prescription
--      (pesanan_obat.id_resep NULLABLE) and store item summary/notes.
--   4. Add supplementary catalog & patient metrics tables without mutating
--      existing core table definitions.
-- =====================================================================

ALTER TABLE resep ALTER COLUMN id_konsultasi DROP NOT NULL;
ALTER TABLE pesanan_obat ALTER COLUMN id_resep DROP NOT NULL;

CREATE TABLE IF NOT EXISTS profil_kesehatan (
    id_akun UUID PRIMARY KEY REFERENCES pasien(id_akun) ON DELETE CASCADE,
    tinggi_cm SMALLINT NOT NULL DEFAULT 165 CHECK (tinggi_cm BETWEEN 50 AND 250),
    berat_kg NUMERIC(5,2) NOT NULL DEFAULT 60.0 CHECK (berat_kg BETWEEN 10 AND 300),
    halocoins INTEGER NOT NULL DEFAULT 12500 CHECK (halocoins >= 0),
    bahasa VARCHAR(5) NOT NULL DEFAULT 'ID' CHECK (bahasa IN ('ID','EN')),
    pengingat_obat_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS produk_farmasi (
    id_produk VARCHAR(40) PRIMARY KEY,
    nama_produk VARCHAR(200) NOT NULL,
    kategori VARCHAR(40) NOT NULL,
    tags_json TEXT NOT NULL DEFAULT '[]',
    satuan VARCHAR(50) NOT NULL,
    harga NUMERIC(12,2) NOT NULL CHECK (harga >= 0),
    harga_asli NUMERIC(12,2) NOT NULL CHECK (harga_asli >= 0),
    wajib_resep BOOLEAN NOT NULL DEFAULT FALSE,
    badge VARCHAR(50),
    stok INTEGER NOT NULL DEFAULT 0 CHECK (stok >= 0),
    deskripsi TEXT NOT NULL,
    warna VARCHAR(20) NOT NULL DEFAULT '#E0004D',
    id_mitra_default UUID REFERENCES mitra(id_akun)
);

CREATE TABLE IF NOT EXISTS layanan_homecare (
    id_layanan VARCHAR(40) PRIMARY KEY,
    grup VARCHAR(20) NOT NULL CHECK (grup IN ('homecare','offline','halofit')),
    tipe VARCHAR(60) NOT NULL,
    nama_layanan VARCHAR(200) NOT NULL,
    harga NUMERIC(12,2) NOT NULL CHECK (harga >= 0),
    durasi_info VARCHAR(80),
    kunjungan_rumah BOOLEAN NOT NULL DEFAULT TRUE,
    penyedia VARCHAR(150) NOT NULL,
    alamat_penyedia VARCHAR(300),
    jarak_km NUMERIC(5,2),
    rating NUMERIC(3,2),
    halo_assist BOOLEAN NOT NULL DEFAULT FALSE,
    spesialisasi_json TEXT NOT NULL DEFAULT '[]',
    deskripsi TEXT NOT NULL,
    badge VARCHAR(50),
    id_mitra_default UUID REFERENCES mitra(id_akun)
);

CREATE TABLE IF NOT EXISTS detail_pesanan_obat (
    id_detail BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_pesanan UUID NOT NULL REFERENCES pesanan_obat(id_pesanan) ON DELETE CASCADE,
    id_produk VARCHAR(40) REFERENCES produk_farmasi(id_produk),
    nama_produk VARCHAR(200) NOT NULL,
    qty SMALLINT NOT NULL CHECK (qty > 0),
    harga_satuan NUMERIC(12,2) NOT NULL CHECK (harga_satuan >= 0)
);
