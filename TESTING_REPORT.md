# Testing & Validation Report — Halodoc MMIS Full-Stack

- **Tanggal Pengujian**: 2026-12-20
- **Test Runner**: `python tests/test_e2e.py` (Starlette `TestClient` + isolated SQLite DB dengan `PRAGMA foreign_keys=ON`) + Live Uvicorn HTTP Probe (`http://127.0.0.1:8000`) + Static ES Module Import Validator.
- **Status Keseluruhan**: **PASSED (18/18 End-to-End Suites + Live HTTP Probe + 24/24 JS Imports Valid)**

---

## 1. Ringkasan Hasil Pengujian Otomatis (`tests/test_e2e.py`)

| # | Kategori | Skenario Uji | Hasil |
| --- | --- | --- | --- |
| 1 | Frontend & Health | `/api/health`, `/`, dan seluruh 14 modul halaman/komponen JS merespons `HTTP 200` | **PASS** |
| 2 | Protected Routes | Akses tanpa login ke `/api/auth/me`, `/api/profile`, `/api/doctors`, `/api/rme`, `/api/admin/bi/report` mengembalikan `401` | **PASS** |
| 3 | Auth Validation | Kredensial salah mengembalikan `401`; akun dokter `menunggu_verifikasi` (`arif.pending@example.com`) diblokir `403` | **PASS** |
| 4 | Registration & Security | Registrasi menolak jika `persetujuan_pdp=false` (`400`), menyimpan hash `pbkdf2:sha256` (bukan plaintext), dan mengaktifkan cookie sesi | **PASS** |
| 5 | RBAC (Pasien) | Pasien ditolak (`403`) saat mengakses BI Report, Audit Logs, Slot Dokter, dan pembuatan Artikel | **PASS** |
| 6 | Logout & Session | `/api/auth/logout` menghapus cookie sesi dan akses ulang `/api/auth/me` menjadi `401` | **PASS** |
| 7 | Profile & Address CRUD | Update tinggi/berat/alergi pasien + Tambah & Hapus `alamat_pengiriman` tersimpan permanen di DB | **PASS** |
| 8 | NFR-30 Emergency | Asisten HILDA mendeteksi kata kunci gawat darurat (`nyeri dada`) dan menampilkan peringatan UGD 119 | **PASS** |
| 9 | Consultation & RME Flow | Booking slot atomik + pembayaran → Kirim pesan chat → Unggah foto JPEG (hash SHA-256) → Log sesi video WebRTC → Tutup konsultasi dengan RME + Resep Elektronik → Ulasan bintang 5 → Ekspor ringkasan RME | **PASS** |
| 10 | Pharmacy & Physical Rx | Checkout keranjang mengurangi stok `produk_farmasi` secara atomik, membuat `pesanan_obat` + `pembayaran`, serta unggah foto resep fisik berhasil | **PASS** |
| 11 | Homecare & Lab Booking | Pemesanan paket lab membuat `pesanan_lab` dan `pembayaran` berhasil | **PASS** |
| 12 | Mitra Apotek & Privacy | Mitra Apotek dapat verifikasi resep & memajukan status pesanan (`disiapkan` → `dikirim`), dan **diblokir `403`** saat mencoba membuka `/api/rme` | **PASS** |
| 13 | Mitra Lab & PDF BLOB | Mitra Lab memperbarui status ke `sampel_diambil`, mengunggah hasil PDF (`hasil_lab` BLOB + SHA-256), dan PDF dapat diunduh (`application/pdf`) | **PASS** |
| 14 | Doctor Slot & Addendum | Validasi slot menolak durasi bukan kelipatan 15 menit (`400`), membuat slot 30 menit, toggle status, serta menambahkan Addendum immutable pada RME (versi naik v1 → v2) | **PASS** |
| 15 | Admin Ops & Live BI | Admin Operasional menyetujui STR/SIP dokter, menjalankan CRUD Artikel lengkap (Create/Update/Delete), mengakses Live SQL BI Report (`>= 65` transaksi), mengekspor CSV, melihat Audit Log, dan diblokir (`403`) saat mencoba menyetujui `akses_darurat` | **PASS** |
| 16 | Admin Keamanan & Activation | Admin Keamanan menyetujui `akses_darurat` (`200`), dan dokter yang baru diverifikasi (`arif.pending@example.com`) kini berhasil login (`200`) | **PASS** |
| 17 | AI Health Predictions (ML) | Prediksi gejala ICD-10 (`J06.9`) + cross-check alergi profil + deteksi `darurat` NFR-30 + prediksi risiko kardiometabolik & kurva BMI 6 bulan + estimasi biaya/refill/jam tercepat + CRUD `riwayat_prediksi` | **PASS** |
| 18 | Personalized Visualizations | `/api/analytics/me` mengembalikan metrik, grafik, & insight unik sesuai peran dan isolasi per akun untuk Pasien (`rai.fathan` vs `andi.demo`), Dokter, Mitra Apotek, Mitra Lab, dan Admin | **PASS** |

---

## 2. Verifikasi Teknis Tambahan

- **Live HTTP Server Probe**: `python run.py` berhasil startup tanpa error pada `http://127.0.0.1:8000`, `GET /api/health` → `200 OK`, `GET /` → `200 OK`.
- **Frontend Module Integrity**: Seluruh 22 berkas ES Module pada `frontend/src/` diperiksa dengan validator import — **0 missing/broken imports**.
- **Defect Ditemukan & Diperbaiki Selama Testing**:
  1. Urutan flush pada `seed.py` saat `PRAGMA foreign_keys=ON` aktif (`entri_rme` ter-flush sebelum `konsultasi`) — diperbaiki dengan explicit `db.flush()` per level relasi FK.
  2. Urutan flush pada `auth.py` saat registrasi pasien (`profil_kesehatan` dan `alamat_pengiriman` membutuhkan `pasien` ter-flush terlebih dahulu) — diperbaiki dengan `db.flush()` setelah `Pasien`.
