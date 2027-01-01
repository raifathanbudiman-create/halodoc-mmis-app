# Halodoc MMIS — Full-Stack Web Application

Aplikasi Full-Stack **Halodoc MMIS (Multimedia Information System)** yang dibangun secara production-ready berdasarkan desain antarmuka Halodoc (`ui halodoc hp/` & `Halodoc_MMIS_UI_Analytics_Prototype.html`) serta struktur database relasional 27 tabel (`halodoc_mmis_database.sql` / `halodoc_mmis_pgadmin.sql`).

---

## 1. Teknologi yang Digunakan

| Layer | Teknologi |
| --- | --- |
| **Backend Framework** | Python 3.10+, Starlette (ASGI), Uvicorn |
| **ORM & Database** | SQLAlchemy 2.0 (kompatibel **PostgreSQL 15+** & **SQLite** zero-config lokal) |
| **Validasi & Keamanan** | Pydantic v2, Werkzeug (`pbkdf2:sha256` salted password hashing), ItsDangerous (signed HTTP-only session cookies), RBAC middleware, immutable `jejak_audit` |
| **Frontend** | React 18 (ES Modules + `htm`), Tailwind CSS, Plus Jakarta Sans, custom interactive SVG BI charts |
| **Testing** | Starlette `TestClient` + `httpx` End-to-End Automated Test Suite (`tests/test_e2e.py`) |

---

## 2. Fitur Utama & Cakupan Use Case

1. **Autentikasi & Otorisasi (RBAC)**
   - Sign In (Email / Nomor Ponsel + Kata Sandi), Sign Up (Pasien, Dokter dengan verifikasi STR/SIP, Mitra Apotek/Lab), dan Logout.
   - Persetujuan UU PDP No. 27/2022 wajib tercatat pada tabel `persetujuan`.
   - Kata sandi di-hash dengan `pbkdf2:sha256` + salt acak (tidak pernah plaintext).
   - Cookie sesi `HttpOnly`, `SameSite=Lax`, signed via `SESSION_SECRET_KEY`.
   - Protected routes: pengguna belum login dikunci pada halaman Sign In; redirect otomatis sesuai peran (`pasien` → Beranda; `dokter`/`mitra`/`admin` → Portal MMIS).
2. **Layanan Pasien**
   - **Beranda**: Halocoins, pencarian layanan + deteksi gawat darurat NFR-30, grid 8 layanan, rekomendasi dokter siaga, katalog produk & homecare live dari database.
   - **Chat dengan Dokter (UC02, UC03, UC04)**: Filter spesialisasi & ketersediaan slot, booking slot + pembayaran atomik (`jadwal_dokter`, `konsultasi`, `pembayaran`), ruang chat real-time DB (`pesan`), unggah media foto/dokumen terverifikasi SHA-256 (`media`), log panggilan WebRTC (`sesi_panggilan`), penutupan konsultasi menjadi RME (`entri_rme`) & Resep Elektronik (`resep`, `item_resep`).
   - **Toko Kesehatan (UC06, UC07)**: Katalog stok real-time (`produk_farmasi`), unggah foto resep fisik, keranjang belanja + potongan Halocoins, checkout atomik (`pesanan_obat`, `detail_pesanan_obat`, `pembayaran`), pelacakan status & penilaian pesanan.
   - **Homecare, Lab & Janji Offline (UC08)**: Booking vaksin di rumah, tes lab, Halofit GLP-1, dan janji RS (`pesanan_lab`), unduh hasil lab PDF terverifikasi SHA-256 (`hasil_lab`).
   - **Profil, RME & Pengaturan (UC05, UC12)**: Editor tinggi/berat/BMI/alergi, pengingat obat harian, linimasa RME + ekspor ringkasan + kontrol izin akses dokter (`akses_rme`), CRUD alamat pengiriman (`alamat_pengiriman`), preferensi notifikasi (`preferensi_notifikasi`).
   - **Artikel Kesehatan (UC10)** & **Asisten HILDA**.
   - **Prediksi Kesehatan AI (Scikit-Learn ML + Data Profil DB)**:
     - *Prediksi Gejala & Triase (ICD-10)*: TF-IDF + Logistic Regression memprediksi Top-3 kemungkinan kondisi, tingkat urgensi (`rendah`/`sedang`/`tinggi`/`darurat` NFR-30), cross-check alergi otomatis dari `pasien.alergi`, serta rekomendasi dokter & obat live dari database.
     - *Prediksi Risiko Kardiometabolik & Kurva BMI 6 Bulan*: StandardScaler + Logistic Regression menghasilkan skor risiko 0–100%, faktor penentu (Explainable AI), target kalori harian (TDEE), dan grafik proyeksi berat badan 6 bulan.
     - *Estimasi Biaya Kesehatan, Refill Obat & Jam Konsultasi Tercepat*: dihitung langsung dari riwayat `pembayaran`, `konsultasi`, `resep`, dan `item_resep` pengguna.
     - *Riwayat Prediksi*: tersimpan permanen pada tabel `riwayat_prediksi` (`migrations/002_prediction_history.sql`).
   - **Visualisasi Data Terpersonalisasi (eksklusif pada Halaman Profil — `/api/analytics/me`)**:
     - **Pasien**: Skor Kesehatan & Kepatuhan (Gauge), Zona BMI WHO, Kepatuhan Pengingat Obat, Tren Pengeluaran Bulanan (Bar Chart), Komposisi Biaya Layanan (Donut), Frekuensi Pemakaian Layanan, Top Obat & ICD-10 RME, Tren Skor Prediksi AI, dan Heatmap Jam Aktivitas Personal.
     - **Dokter**: Skor Performa Klinis, Utilisasi Slot Jadwal Praktik, Distribusi Mode Konsultasi (Chat/Video/Audio), Tren Pendapatan & Sesi Bulanan, Top Diagnosis ICD-10, Distribusi Rating Pasien (1★–5★), dan Heatmap Jam Tersibuk Praktik.
     - **Mitra Apotek & Laboratorium**: Skor SLA Mitra, Fulfillment/Publish Rate, Omzet Bulanan (GTV), Komposisi Status Pesanan, Top Obat / Jenis Tes Lab, dan Heatmap Jam Masuk Pesanan.
     - **Admin**: Distribusi Aksi Audit pribadi, Tren GTV Platform, dan Heatmap Aktivitas Administrasi.
3. **Portal Multi-Aktor (RBAC Terproteksi)**
   - **Admin Operasional & Keamanan (UC13, UC14)**: Business Intelligence Dashboard (Live SQL: Revenue vs GTV, RFM Segmentation, Doctor Ranking, Activity Heatmap, Cohort Retention, Demand Forecasting, Drill-down Modal & Export CSV), Verifikasi STR/SIP Dokter, Persetujuan Akses Darurat (`akses_darurat` khusus Admin Keamanan), Jejak Audit Immutable (`jejak_audit`), dan CRUD Artikel Kesehatan.
   - **Mitra Apotek**: Verifikasi resep (`resep`) & pemrosesan status pesanan obat (`diterima` → `disiapkan` → `dikirim` → `selesai`), **diblokir dari akses RME**.
   - **Mitra Laboratorium**: Pembaruan status tes lab & unggah berkas PDF hasil lab (`hasil_lab`) dengan hash SHA-256.
   - **Dokter**: Kelola slot praktik kelipatan 15 menit (`jadwal_dokter`), ruang konsultasi pasien, pembuatan RME/Resep, dan pencatatan **Addendum RME** immutable (`addendum`).

---

## 3. Struktur Database & Migrasi

Seluruh 27 tabel inti dari `halodoc_mmis_database.sql` dipertahankan utuh beserta Primary Key, Foreign Key, CHECK constraint, dan indeks. Penyesuaian dokumentasi untuk kebutuhan full-stack (nullable `resep.id_konsultasi` untuk resep fisik luar, nullable `pesanan_obat.id_resep` untuk pembelian OTC, serta 4 tabel katalog/metrik tambahan `profil_kesehatan`, `produk_farmasi`, `layanan_homecare`, `detail_pesanan_obat`) terdokumentasi rapi pada:

- `migrations/001_halodoc_mmis_extensions.sql`

---

## 4. Instalasi & Konfigurasi

### 4.1 Instalasi Dependencies
```powershell
cd halodoc-mmis-app
pip install -r requirements.txt
```
*(Jika ingin terhubung langsung ke PostgreSQL 15+, install driver tambahan: `pip install psycopg2-binary`)*

### 4.2 Konfigurasi Environment Variables
Salin `.env.example` menjadi `.env` dan sesuaikan nilai rahasia:
```powershell
Copy-Item .env.example .env
```
Variabel penting pada `.env`:
- `SESSION_SECRET_KEY`: kunci acak minimal 32 karakter untuk menandatangani cookie sesi.
- `DATABASE_URL`:
  - Default lokal (SQLite): `sqlite:///./data/halodoc_mmis.db`
  - PostgreSQL 15+: `postgresql+psycopg2://postgres:PASSWORD@localhost:5432/halodoc_mmis`
- `AUTO_SEED_DEMO_DATA=true`: mengisi otomatis seluruh data master & 30+ transaksi demo saat database kosong.

### 4.3 Menjalankan Database PostgreSQL (Opsional)
1. Buat database `halodoc_mmis` dan jalankan `../halodoc_mmis_database.sql` (atau `../halodoc_mmis_pgadmin.sql`).
2. Jalankan migrasi ekstensi:
   ```powershell
   psql -U postgres -d halodoc_mmis -f migrations/001_halodoc_mmis_extensions.sql
   ```
3. Set `DATABASE_URL` di `.env` ke PostgreSQL tersebut.

### 4.4 Menjalankan Aplikasi
```powershell
python run.py
```
Buka browser pada: **http://127.0.0.1:8000**

### 4.5 Menjalankan Pengujian Otomatis (E2E)
```powershell
python tests/test_e2e.py
```

---

## 5. Akun Pengujian (Seeded Demo Accounts)

Seluruh kata sandi disimpan dalam bentuk hash PBKDF2-SHA256 pada tabel `akun`:

| Peran | Email | Kata Sandi | Akses Utama |
| --- | --- | --- | --- |
| **Pasien Utama** | `rai.fathan@example.com` | `Pasien123!` | Beranda, Chat Dokter, Toko Kesehatan, Homecare, RME, Profil |
| **Pasien Demo #1** | `andi.demo@example.com` | `Pasien123!` | Riwayat 30 transaksi seed dari `halodoc_mmis_database.sql` |
| **Dokter Umum** | `nadia.demo@example.com` | `Dokter123!` | Dasbor Dokter, Jadwal 15 mnt, Konsultasi, RME & Addendum |
| **Dokter Menunggu Verifikasi** | `arif.pending@example.com` | `Dokter123!` | Diblokir login (403) sampai disetujui Admin (UC13) |
| **Mitra Apotek** | `sehatfarma.demo@example.com` | `Mitra123!` | Verifikasi Resep & Proses Pesanan Obat (diblokir dari RME) |
| **Mitra Laboratorium** | `diagnos.demo@example.com` | `Mitra123!` | Proses Tes Lab & Unggah PDF Hasil Lab (SHA-256) |
| **Admin Operasional** | `admin.ops@example.com` | `Admin123!` | BI Analytics Dashboard, Verifikasi Dokter, Artikel, Jejak Audit |
| **Admin Keamanan** | `admin.sec@example.com` | `Admin123!` | Seluruh akses Admin + Persetujuan Akses Darurat (`akses_darurat`) |


---

## 9. Deployment ke GitHub & Vercel

Aplikasi ini sudah dikonfigurasi siap-deploy ke **Vercel Python Serverless (ASGI)** melalui [vercel.json](vercel.json) dan [api/index.py](api/index.py).

### Langkah Push ke GitHub
1. Buat repository baru (kosong) di GitHub (mis. `halodoc-mmis-app`).
2. Jalankan perintah berikut di dalam folder `halodoc-mmis-app`:
   ```powershell
   git remote add origin https://github.com/raifathanbudiman-create/halodoc-mmis-app.git
   git push -u origin main
   ```

### Langkah Deploy di Vercel
1. Buka [vercel.com/new](https://vercel.com/new) → **Import Git Repository** → pilih repository `halodoc-mmis-app`.
2. **Framework Preset**: pilih **Other** (root directory `./`).
3. Tambahkan **Environment Variables** di Vercel Project Settings:
   - `SESSION_SECRET_KEY` = string acak minimal 32 karakter
   - `AUTO_SEED_DEMO_DATA` = `true`
   - `DATABASE_URL` = *(sangat disarankan)* PostgreSQL URL dari **Neon / Supabase / Vercel Postgres**, contoh:
     `postgresql://user:pass@ep-xxxx.neon.tech/neondb?sslmode=require`
     *(Jika `DATABASE_URL` belum diisi, aplikasi tetap bisa langsung berjalan menggunakan SQLite sementara di `/tmp/halodoc_mmis.db` untuk uji coba instan, namun data akan reset tiap cold start).*
4. Klik **Deploy**. Setelah selesai, buka URL `https://<nama-proyek>.vercel.app`.
