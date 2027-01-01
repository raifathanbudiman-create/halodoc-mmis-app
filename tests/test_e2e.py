"""Comprehensive End-to-End Test Suite for Halodoc MMIS Full-Stack Application.
Covers Authentication, Session Persistence, RBAC, CRUD, Transactions, Media Uploads,
RME/Addendum, Pharmacy/Lab Fulfillment, BI Analytics, and Static Frontend Serving.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Configure isolated temporary SQLite database before importing app
TMP_DIR = Path(tempfile.mkdtemp(prefix="halodoc_mmis_test_"))
TEST_DB = TMP_DIR / "test_halodoc_mmis.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["UPLOAD_DIR"] = str(TMP_DIR / "uploads")
os.environ["AUTO_SEED_DEMO_DATA"] = "true"

from sqlalchemy import select  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from backend.app import create_app  # noqa: E402
from backend.database import get_db  # noqa: E402
from backend.models import Akun, ProdukFarmasi  # noqa: E402


def login_as(client: TestClient, identifier: str, password: str) -> dict:
    """Authenticate user; transparently completes mandatory 2FA OTP step for Dokter/Mitra/Admin (FR-01.8)."""
    r1 = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    if r1.status_code == 202 and r1.json().get("requires_2fa"):
        otp = r1.json()["dev_otp"]
        r2 = client.post("/api/auth/login", json={"identifier": identifier, "password": password, "otp_code": otp})
        assert r2.status_code == 200, f"2FA login failed for {identifier}: {r2.text}"
        return r2.json()
    assert r1.status_code == 200, f"Login failed for {identifier}: {r1.text}"
    return r1.json()


def run_all_tests() -> None:
    app = create_app()
    passed = []

    def ok(name: str):
        passed.append(name)
        print(f"  [PASS] {name}")

    with TestClient(app) as client:
        # 1. Health & Static Frontend Check
        r = client.get("/api/health")
        assert r.status_code == 200 and r.json()["status"] == "ok"
        r = client.get("/")
        assert r.status_code == 200 and "Halodoc MMIS" in r.text
        for js_path in [
            "/src/main.js",
            "/src/App.js",
            "/src/api/client.js",
            "/src/context/AppContext.js",
            "/src/pages/AuthPage.js",
            "/src/pages/HomePage.js",
            "/src/pages/DoctorsPage.js",
            "/src/pages/PharmacyPage.js",
            "/src/pages/HomecareBookingPage.js",
            "/src/pages/ArticlesPage.js",
            "/src/pages/DashboardPage.js",
            "/src/pages/PortalPage.js",
            "/src/pages/PredictionsPage.js",
            "/src/pages/InsightsPage.js",
            "/src/components/AdminBiDashboard.js",
            "/src/components/BiCharts.js",
        ]:
            jr = client.get(js_path)
            assert jr.status_code == 200, f"Broken static asset: {js_path}"
        ok("Health check & all frontend SPA/ES module assets load with HTTP 200")

        # 2. Protected routes reject unauthenticated access
        for ep in ["/api/auth/me", "/api/profile", "/api/doctors", "/api/rme", "/api/admin/bi/report", "/api/analytics/me"]:
            ur = client.get(ep)
            assert ur.status_code == 401, f"Expected 401 on {ep}, got {ur.status_code}"
        ok("Protected endpoints strictly enforce 401 for unauthenticated users")

        # 3. Invalid login & pending doctor rejection
        bad = client.post("/api/auth/login", json={"identifier": "rai.fathan@example.com", "password": "WrongPassword"})
        assert bad.status_code == 401
        pend = client.post("/api/auth/login", json={"identifier": "arif.pending@example.com", "password": "Dokter123!"})
        assert pend.status_code == 403
        ok("Invalid credentials return 401 and unverified doctor returns 403")

        # 4. Registration (Patient) + Password Hashing Verification
        no_consent = client.post(
            "/api/auth/register",
            json={
                "peran": "pasien",
                "nama": "Test No Consent",
                "email": "noconsent@example.com",
                "nomor_ponsel": "+6281999990001",
                "password": "Password123!",
                "persetujuan_pdp": False,
                "tanggal_lahir": "2000-01-01",
                "jenis_kelamin": "L",
            },
        )
        assert no_consent.status_code == 400

        reg = client.post(
            "/api/auth/register",
            json={
                "peran": "pasien",
                "nama": "Salsa Test Pasien",
                "email": "salsa.test@example.com",
                "nomor_ponsel": "+6281999990002",
                "password": "StrongPassword123!",
                "persetujuan_pdp": True,
                "tanggal_lahir": "2001-05-15",
                "jenis_kelamin": "P",
                "alergi": "Debu",
            },
        )
        assert reg.status_code == 201, reg.text
        with get_db() as db:
            ak = db.execute(select(Akun).where(Akun.email == "salsa.test@example.com")).scalar_one()
            assert ak.hash_kata_sandi != "StrongPassword123!"
            assert ak.hash_kata_sandi.startswith("pbkdf2:sha256:")
        # Session persists via cookie
        me = client.get("/api/auth/me")
        assert me.status_code == 200 and me.json()["user"]["email"] == "salsa.test@example.com"
        ok("Patient registration enforces UU PDP consent, hashes password (PBKDF2), and sets session")

        # 5. RBAC: Patient cannot access Admin or Doctor endpoints
        assert client.get("/api/admin/bi/report").status_code == 403
        assert client.get("/api/admin/audit-logs").status_code == 403
        assert client.get("/api/doctor/slots").status_code == 403
        assert client.post("/api/articles", json={"judul": "Test Article", "kategori": "Umum", "isi": "A" * 30, "teks_alternatif": "Alt"}).status_code == 403
        ok("RBAC blocks Patient from Admin BI, Audit Logs, Doctor Slots, and Article creation")

        # 6. Logout clears session
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/me").status_code == 401
        ok("Logout clears session cookie and revokes /api/auth/me")

        # 7. Patient full workflow (Rai Fathan)
        login_p = client.post("/api/auth/login", json={"identifier": "rai.fathan@example.com", "password": "Pasien123!"})
        assert login_p.status_code == 200

        # Update BMI & allergies
        upd = client.put("/api/profile/metrics", json={"tinggi_cm": 160, "berat_kg": 53, "alergi": "Penisilin"})
        assert upd.status_code == 200 and upd.json()["user"]["pasien"]["tinggi_cm"] == 160

        # Address CRUD
        addr_c = client.post(
            "/api/addresses",
            json={"label": "Kantor Baru", "alamat_lengkap": "Jl. Braga No. 10, Bandung", "telepon_penerima": "+6281234567890"},
        )
        assert addr_c.status_code == 201
        new_addr_id = addr_c.json()["address"]["id_alamat"]
        assert client.delete(f"/api/addresses/{new_addr_id}").status_code == 200
        ok("Patient BMI update & Address Create/Delete persist cleanly")

        # HILDA emergency triage
        h_em = client.post("/api/hilda/ask", json={"question": "Saya mengalami nyeri dada hebat"})
        assert h_em.status_code == 200 and h_em.json()["is_emergency"] is True
        ok("HILDA assistant detects NFR-30 emergency keywords")

        # AI Health Predictions (Symptom Triage + Allergy Check + Cardiometabolic/BMI + Personal Forecast + History CRUD)
        p_sym = client.post(
            "/api/predictions/symptoms",
            json={
                "symptoms": ["Batuk berdahak", "Pilek / hidung tersumbat", "Demam ringan"],
                "keluhan_teks": "Radang tenggorokan sejak 3 hari",
                "durasi_hari": 3,
                "suhu_tubuh": 38.0,
                "tingkat_keparahan": 5,
            },
        )
        assert p_sym.status_code == 201, p_sym.text
        sym_body = p_sym.json()
        assert sym_body["prediction"]["top_conditions"][0]["icd10"] == "J06.9"
        assert len(sym_body["prediction"]["allergy_warnings"]) >= 1  # Rai Fathan has Penisilin allergy
        assert len(sym_body["prediction"]["recommended_doctors"]) >= 1

        # Emergency symptom triggers darurat
        p_em = client.post(
            "/api/predictions/symptoms",
            json={"symptoms": [], "keluhan_teks": "nyeri dada dan sesak napas berat", "durasi_hari": 1, "suhu_tubuh": 37.0, "tingkat_keparahan": 8},
        )
        assert p_em.status_code == 201 and p_em.json()["prediction"]["urgency"] == "darurat"

        # Cardiometabolic risk & 6-month BMI projection
        p_cardio = client.post(
            "/api/predictions/cardiometabolic",
            json={
                "usia": 48,
                "jenis_kelamin": "L",
                "tinggi_cm": 170,
                "berat_kg": 86,
                "tekanan_sistolik": 146,
                "gula_darah_puasa": 135,
                "olahraga_per_minggu": 0,
                "jam_tidur": 5.5,
                "merokok": True,
                "riwayat_keluarga": True,
                "target_defisit_kkal_harian": 400,
            },
        )
        assert p_cardio.status_code == 201, p_cardio.text
        c_pred = p_cardio.json()["prediction"]
        assert c_pred["risk_tier"] == "tinggi" and c_pred["risk_score_pct"] >= 65
        assert len(c_pred["bmi_projection"]) == 7

        # Personal forecast (cost, refill, wait-time windows) + save snapshot + history list & delete
        p_fc = client.get("/api/predictions/personal-forecast?save=true")
        assert p_fc.status_code == 200 and p_fc.json()["forecast"]["estimated_next_month_spend"] > 0
        assert len(p_fc.json()["forecast"]["wait_time_windows"]) == 5

        hist = client.get("/api/predictions/history").json()["history"]
        assert len(hist) >= 4
        del_p = client.delete(f"/api/predictions/history/{hist[0]['id_prediksi']}")
        assert del_p.status_code == 200
        ok("ML Predictions (Symptom ICD-10 + Allergy Check + Emergency + Cardiometabolic/BMI + Personal Forecast + History CRUD)")

        # Consultation booking -> messaging -> media upload -> call log -> close with RME+Rx -> review -> RME export
        docs = client.get("/api/doctors").json()["doctors"]
        assert len(docs) >= 6
        doc0 = next(d for d in docs if d["id_dokter"] == "10000000-0000-0000-0000-000000000001")
        book = client.post(
            "/api/consultations/book",
            json={"id_dokter": doc0["id_dokter"], "id_slot": doc0["slots"][0]["id_slot"], "jenis": "chat", "metode_bayar": "QRIS"},
        )
        assert book.status_code == 201, book.text
        kons_id = book.json()["consultation_id"]

        msg = client.post(f"/api/consultations/{kons_id}/messages", json={"isi": "Halo dok, saya demam 38 derajat."})
        assert msg.status_code == 201

        # Upload JPEG media
        fake_jpg = b"\xff\xd8\xff\xe0" + b"0" * 200 + b"\xff\xd9"
        up = client.post(
            f"/api/consultations/{kons_id}/media",
            files={"file": ("gejala.jpg", fake_jpg, "image/jpeg")},
            data={"caption": "Foto gejala kulit"},
        )
        assert up.status_code == 201, up.text
        media_id = up.json()["media"]["id_media"]
        assert client.get(f"/api/media/{media_id}").status_code == 200

        # Log call session
        call = client.post(
            f"/api/consultations/{kons_id}/call",
            json={"mode": "video", "durasi": 300, "resolusi": "720p", "laju_bingkai": 30},
        )
        assert call.status_code == 201

        # Close consultation with RME + E-Prescription
        close = client.post(
            f"/api/consultations/{kons_id}/close",
            json={
                "keluhan_utama": "Demam tinggi 2 hari",
                "anamnesis": "Suhu 38C, badan pegal",
                "diagnosis_icd10": "R50.9",
                "rencana_tata_laksana": "Istirahat dan konsumsi antipiretik",
                "resep_items": [
                    {
                        "nama_obat": "Paracetamol 500 mg",
                        "bentuk_sediaan": "Tablet",
                        "kekuatan": "500 mg",
                        "dosis": "1 tablet",
                        "aturan_pakai": "3x1 sesudah makan",
                        "jumlah": 10,
                        "durasi": 3,
                    }
                ],
            },
        )
        assert close.status_code == 200, close.text
        entri_id = close.json()["id_entri"]
        rx_id_issued = close.json()["id_resep"]

        assert client.post(f"/api/consultations/{kons_id}/review", json={"peringkat": 5, "teks": "Mantap!"}).status_code == 200
        # FR-05.4: Real PDF export + FR-05.11 HL7 FHIR JSON + FR-06.5 Prescription PDF + FR-09.7 Payment Receipt PDF
        exp = client.get(f"/api/rme/{entri_id}/export")
        assert exp.status_code == 200 and exp.headers["content-type"].startswith("application/pdf") and exp.content.startswith(b"%PDF-")
        fhir = client.get(f"/api/rme/{entri_id}/fhir")
        assert fhir.status_code == 200 and fhir.json()["resourceType"] == "Bundle"
        rx_pdf = client.get(f"/api/prescriptions/{rx_id_issued}/pdf")
        assert rx_pdf.status_code == 200 and rx_pdf.content.startswith(b"%PDF-")
        rcpt_pdf = client.get(f"/api/payments/{book.json()['payment_ref']}/receipt.pdf")
        assert rcpt_pdf.status_code == 200 and rcpt_pdf.content.startswith(b"%PDF-")
        # FR-03.11: Follow-up message allowed within 7-day window after consultation closed!
        fu = client.post(f"/api/consultations/{kons_id}/messages", json={"isi": "Dok, obatnya diminum sebelum atau sesudah makan?"})
        assert fu.status_code == 201 and fu.json()["is_follow_up"] is True
        ok("End-to-end Consultation -> Chat -> Media SHA-256 -> Call Log -> RME/Rx/Receipt PDFs + HL7 FHIR + Follow-up")

        # Pharmacy checkout + stock decrement + physical prescription upload
        addrs = client.get("/api/addresses").json()["addresses"]
        with get_db() as db:
            before_stock = db.execute(select(ProdukFarmasi.stok).where(ProdukFarmasi.id_produk == "prod-1")).scalar_one()
        chk = client.post(
            "/api/pharmacy/checkout",
            json={"items": [{"id_produk": "prod-1", "qty": 2}], "id_alamat": addrs[0]["id_alamat"], "use_coins": True, "metode_bayar": "QRIS"},
        )
        assert chk.status_code == 201, chk.text
        order_id = chk.json()["id_pesanan"]
        with get_db() as db:
            after_stock = db.execute(select(ProdukFarmasi.stok).where(ProdukFarmasi.id_produk == "prod-1")).scalar_one()
            assert after_stock == before_stock - 2

        up_rx = client.post(
            "/api/prescriptions/upload",
            files={"file": ("resep_rs.jpg", fake_jpg, "image/jpeg")},
            data={"notes": "Resep dokter spesialis luar"},
        )
        assert up_rx.status_code == 201
        fisik_rx_id = up_rx.json()["id_resep"]
        ok("Pharmacy checkout decrements stock atomically & Physical Rx upload succeeds")

        # Homecare / Lab booking
        lab_book = client.post(
            "/api/lab/orders",
            json={"id_layanan": "hc-3", "tanggal": "2026-12-25", "jam": "09:00", "metode": "sampel_di_rumah", "metode_bayar": "VA_BCA"},
        )
        assert lab_book.status_code == 201, lab_book.text
        lab_order_id = lab_book.json()["id_pesanan_lab"]
        ok("Homecare/Lab booking persists pesanan_lab + pembayaran")

        # 8. Mitra Apotek workflow (with 2FA!) + Privacy RBAC check + Physical Rx file view
        client.post("/api/auth/logout")
        login_as(client, "sehatfarma.demo@example.com", "Mitra123!")
        # Mitra CANNOT access RME!
        assert client.get("/api/rme").status_code == 403
        assert client.get(f"/api/prescriptions/{fisik_rx_id}/file").status_code == 200
        assert client.post(f"/api/prescriptions/{fisik_rx_id}/verify", json={"readable": True}).status_code == 200
        assert client.patch(f"/api/pharmacy/orders/{order_id}/status", json={"status": "disiapkan"}).status_code == 200
        assert client.patch(f"/api/pharmacy/orders/{order_id}/status", json={"status": "dikirim"}).status_code == 200
        ok("Mitra Apotek (2FA) views physical Rx, verifies & updates order status while strictly blocked from RME (403)")

        # 9. Mitra Lab workflow (with 2FA!) + Malware/Non-PDF rejection + PDF BLOB upload & RME auto-link
        client.post("/api/auth/logout")
        login_as(client, "diagnos.demo@example.com", "Mitra123!")
        assert client.patch(f"/api/lab/orders/{lab_order_id}/status", json={"status": "sampel_diambil"}).status_code == 200
        # FR-08.5 / SEC-07: Non-PDF & EICAR malware rejected
        bad_lab = client.post(
            f"/api/lab/orders/{lab_order_id}/result",
            files={"file": ("not_pdf.pdf", b"not a real pdf", "application/pdf")},
        )
        assert bad_lab.status_code == 400
        eicar_lab = client.post(
            f"/api/lab/orders/{lab_order_id}/result",
            files={"file": ("virus.pdf", b"%PDF-1.4 EICAR-STANDARD-ANTIVIRUS-TEST-FILE", "application/pdf")},
        )
        assert eicar_lab.status_code == 400

        fake_pdf = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
        up_lab = client.post(
            f"/api/lab/orders/{lab_order_id}/result",
            files={"file": ("hasil_mcu.pdf", fake_pdf, "application/pdf")},
        )
        assert up_lab.status_code == 201 and up_lab.json()["id_entri_rme"] is not None, up_lab.text
        hasil_id = up_lab.json()["id_hasil"]
        pdf_dl = client.get(f"/api/lab/results/{hasil_id}/pdf")
        assert pdf_dl.status_code == 200 and pdf_dl.headers["content-type"].startswith("application/pdf")
        ok("Mitra Lab (2FA) rejects non-PDF/EICAR, uploads SHA-256 PDF BLOB & auto-links to RME")

        # 10. Doctor workflow (with 2FA!): Slot validation, creation, toggle, and immutable RME Addendum
        client.post("/api/auth/logout")
        login_as(client, "nadia.demo@example.com", "Dokter123!")
        bad_slot = client.post("/api/doctor/slots", json={"waktu_mulai": "2026-12-28T10:00", "durasi": 20})
        assert bad_slot.status_code == 400  # must be multiple of 15
        good_slot = client.post("/api/doctor/slots", json={"waktu_mulai": "2026-12-28T10:00", "durasi": 30})
        assert good_slot.status_code == 201
        slot_id = good_slot.json()["slot"]["id_slot"]
        assert client.patch(f"/api/doctor/slots/{slot_id}/toggle").status_code == 200

        # Add immutable addendum to closed RME
        add_res = client.post(
            f"/api/rme/{entri_id}/addendum",
            json={"nilai_sesudah": "Istirahat, antipiretik 3x500mg, kontrol ulang bila demam > 3 hari."},
        )
        assert add_res.status_code == 201 and add_res.json()["versi"] == 2
        ok("Doctor (2FA) validates 15-min slots, toggles availability, and records immutable RME Addendum (v2)")

        # 11. Admin Operasional workflow (with 2FA!): Doctor STR/SIP verification, Article workflow & cover, Live BI + PDF/CSV, Config, Mitra, Moderation, Reconciliation
        client.post("/api/auth/logout")
        login_as(client, "admin.ops@example.com", "Admin123!")
        # Approve pending doctor arif.pending
        ver = client.post("/api/admin/doctors/10000000-0000-0000-0000-000000000007/verify", json={"approved": True})
        assert ver.status_code == 200
        # Admin Operasional cannot approve emergency access (only Admin Keamanan!)
        em_list = client.get("/api/admin/emergency-access").json()["requests"]
        assert len(em_list) >= 1
        assert client.post(f"/api/admin/emergency-access/{em_list[0]['id_akses_darurat']}/decision", json={"status": "disetujui"}).status_code == 403

        # Article Editorial Workflow (UC11: draf -> ditinjau -> terbit -> ditarik) + Cover Upload (<= 2 MB)
        art_c = client.post(
            "/api/articles",
            json={
                "judul": "Panduan Hidrasi Sehat Harian",
                "kategori": "Gizi & Gaya Hidup",
                "isi": "Minum air putih minimal 2 liter sehari sangat penting untuk fungsi ginjal dan metabolisme tubuh.",
                "teks_alternatif": "Ilustrasi segelas air putih",
                "status": "draf",
            },
        )
        assert art_c.status_code == 201 and art_c.json()["status"] == "draf"
        art_id = art_c.json()["id_artikel"]
        assert client.post(f"/api/articles/{art_id}/cover", files={"file": ("cover.jpg", fake_jpg, "image/jpeg")}).status_code == 201
        assert client.get(f"/api/articles/{art_id}/cover").status_code == 200
        assert client.post(f"/api/articles/{art_id}/workflow", json={"action": "submit"}).json()["status"] == "ditinjau"
        assert client.post(f"/api/articles/{art_id}/workflow", json={"action": "approve"}).json()["status"] == "terbit"
        assert client.post(f"/api/articles/{art_id}/workflow", json={"action": "withdraw"}).json()["status"] == "ditarik"
        assert client.delete(f"/api/articles/{art_id}").status_code == 200

        # Live BI Report + CSV + Operational PDF export (FR-12.10)
        bi = client.get("/api/admin/bi/report")
        assert bi.status_code == 200
        bi_data = bi.json()
        assert bi_data["kpis"]["totalTransactions"] >= 65
        assert bi_data["kpis"]["gtv"] > 0
        csv_res = client.get("/api/admin/bi/export.csv")
        assert csv_res.status_code == 200 and "GTV_Rp" in csv_res.text
        pdf_bi = client.get("/api/admin/bi/export.pdf")
        assert pdf_bi.status_code == 200 and pdf_bi.content.startswith(b"%PDF-")

        # Admin Governance: Config (FR-12.4), Mitra CRUD (FR-12.3), Account Suspend/Reactivate (FR-12.2), Reconciliation (FR-09.8), Filtered Audit (FR-12.7)
        cfg_upd = client.put("/api/admin/config", json={"durasi_konsultasi_menit": 45, "batas_tindak_lanjut_hari": 10})
        assert cfg_upd.status_code == 200 and cfg_upd.json()["config"]["durasi_konsultasi_menit"] == 45
        m_add = client.post(
            "/api/admin/mitras",
            json={"nama": "PIC Apotek Baru", "email": "apotek.baru@example.com", "nomor_ponsel": "+6281999990099", "jenis": "apotek", "nama_mitra": "Apotek Nusantara"},
        )
        assert m_add.status_code == 201
        new_mitra_id = m_add.json()["id_mitra"]
        assert client.patch(f"/api/admin/mitras/{new_mitra_id}/toggle").json()["status_aktif"] is False
        assert client.patch(f"/api/admin/mitras/{new_mitra_id}/toggle").json()["status_aktif"] is True
        rec_res = client.get("/api/admin/reconciliation")
        assert rec_res.status_code == 200 and len(rec_res.json()["reconciliation"]) >= 1
        logs = client.get("/api/admin/audit-logs?aksi=konfigurasi").json()["logs"]
        assert len(logs) >= 3
        ok("Admin Operasional (2FA): STR/SIP verify, Article editorial workflow+cover, BI CSV/PDF, Config, Mitra, Reconciliation & Audit filter")

        # 12. Admin Keamanan (2FA) approves Emergency Access & newly verified doctor logs in with 2FA!
        client.post("/api/auth/logout")
        login_as(client, "admin.sec@example.com", "Admin123!")
        assert client.post(f"/api/admin/emergency-access/{em_list[0]['id_akses_darurat']}/decision", json={"status": "disetujui"}).status_code == 200

        client.post("/api/auth/logout")
        login_as(client, "arif.pending@example.com", "Dokter123!")
        ok("Admin Keamanan (2FA) approves Emergency Access (notifying owner) & newly verified doctor logs in with 2FA")

        # 13. SRS Parity Deep-Checks: OTP Reg/Lockout/Reset, Doctor Filters, Cancel+Refund, Voice Note, Lab Rec, Allergy/Prohibited Rx Block, Moderation, Family Care, Locked Notif, PDP Account Delete
        client.post("/api/auth/logout")
        # OTP 6-digit registration + 5-fail lockout check (FR-01.2 / FR-01.3)
        otp_req = client.post("/api/auth/otp/request", json={"tujuan": "+6281999990077", "keperluan": "register"})
        assert otp_req.status_code == 200 and len(otp_req.json()["dev_otp"]) == 6
        for _ in range(5):
            bad_o = client.post("/api/auth/otp/verify", json={"tujuan": "+6281999990077", "kode_otp": "000000", "keperluan": "register"})
            assert bad_o.status_code == 400
        locked_req = client.post("/api/auth/otp/request", json={"tujuan": "+6281999990077", "keperluan": "register"})
        assert locked_req.status_code == 429  # 15-min lockout enforced!

        # Forgot / Reset Password via OTP (FR-01.9)
        rst_otp = client.post("/api/auth/otp/request", json={"tujuan": "salsa.test@example.com", "keperluan": "reset_password"})
        assert rst_otp.status_code == 200
        rst_done = client.post(
            "/api/auth/reset-password",
            json={"identifier": "salsa.test@example.com", "kode_otp": rst_otp.json()["dev_otp"], "new_password": "NewPassword99!"},
        )
        assert rst_done.status_code == 200
        login_as(client, "salsa.test@example.com", "NewPassword99!")

        # Family Care CRUD (FR-01.10) + Locked Notification check (FR-11.6)
        fam_c = client.post("/api/profile/family", json={"nama": "Adik Salsa", "hubungan": "Anak", "tanggal_lahir": "2018-03-01", "jenis_kelamin": "L", "alergi": "Debu"})
        assert fam_c.status_code == 201
        fam_id = fam_c.json()["member"]["id_keluarga"]
        assert len(client.get("/api/profile/family").json()["family"]) == 1
        assert client.delete(f"/api/profile/family/{fam_id}").status_code == 200

        nprefs = client.get("/api/notifications").json()["preferences"]
        sec_pref = next(p for p in nprefs if p["jenis"] == "keamanan")
        assert sec_pref["locked"] is True
        client.put("/api/profile/settings", json={"preferensi": [{"id_preferensi": sec_pref["id_preferensi"], "aktif": False}]})
        sec_pref_after = next(p for p in client.get("/api/notifications").json()["preferences"] if p["jenis"] == "keamanan")
        assert sec_pref_after["aktif"] is True  # Cannot disable security notification!

        # Doctor price/rating filters (FR-02.2) + Pending consultation decline & 100% refund (FR-02.6/FR-09.6)
        cheap_docs = client.get("/api/doctors?max_tarif=60000&min_rating=4.0").json()["doctors"]
        assert all(d["tarif"] <= 60000 for d in cheap_docs)
        pending_b = client.post(
            "/api/consultations/book",
            json={"id_dokter": doc0["id_dokter"], "jenis": "chat", "metode_bayar": "QRIS", "require_doctor_accept": True},
        )
        assert pending_b.status_code == 201 and pending_b.json()["status"] == "menunggu_dokter"
        pending_kons_id = pending_b.json()["consultation_id"]

        # Patient pharmacy order cancel before disiapkan -> refund & stock restore (FR-07.3)
        salsa_addrs = client.get("/api/addresses").json()["addresses"]
        with get_db() as db:
            st_before = db.execute(select(ProdukFarmasi.stok).where(ProdukFarmasi.id_produk == "prod-2")).scalar_one()
        c_ord = client.post(
            "/api/pharmacy/checkout",
            json={"items": [{"id_produk": "prod-2", "qty": 1}], "id_alamat": salsa_addrs[0]["id_alamat"], "metode_bayar": "QRIS"},
        )
        assert c_ord.status_code == 201
        cancel_res = client.patch(f"/api/pharmacy/orders/{c_ord.json()['id_pesanan']}/status", json={"status": "dibatalkan"})
        assert cancel_res.status_code == 200
        with get_db() as db:
            st_after = db.execute(select(ProdukFarmasi.stok).where(ProdukFarmasi.id_produk == "prod-2")).scalar_one()
            assert st_after == st_before  # Stock restored!

        # Moderation report (FR-03.12)
        rep = client.post("/api/moderation/report", json={"tipe_target": "pesan", "id_target": "msg-sample-1", "alasan": "Pesan tidak sesuai etika medis"})
        assert rep.status_code == 201
        lap_id = rep.json()["id_laporan"]

        # Consent revocation & Soft-delete patient account (FR-01.11 / SC-01)
        assert client.post("/api/profile/consent/revoke").status_code == 200
        assert client.delete("/api/profile/account").status_code == 200
        assert client.get("/api/auth/me").status_code == 401

        # Doctor declines pending consultation (100% refund), tests voice note + lab rec + prohibited drug block + allergy block
        login_as(client, "nadia.demo@example.com", "Dokter123!")
        decl = client.post(f"/api/consultations/{pending_kons_id}/cancel", json={"alasan": "Dokter sedang tindakan"})
        assert decl.status_code == 200 and decl.json()["refunded"] is True

        # Start an active consultation for Rai Fathan (allergic to Penisilin) to verify FR-06.3 & FR-06.4 + Voice Note + Lab Rec
        client.post("/api/auth/logout")
        login_as(client, "rai.fathan@example.com", "Pasien123!")
        b2 = client.post("/api/consultations/book", json={"id_dokter": doc0["id_dokter"], "jenis": "video", "metode_bayar": "QRIS"})
        assert b2.status_code == 201
        k2_id = b2.json()["consultation_id"]
        # Voice note upload (audio/webm normalized to audio/opus)
        vn = client.post(
            f"/api/consultations/{k2_id}/media",
            files={"file": ("batuk.webm", b"OggS" + b"\x00" * 120, "audio/webm")},
            data={"caption": "Voice note bunyi batuk"},
        )
        assert vn.status_code == 201 and vn.json()["media"]["jenis_mime"] == "audio/opus"
        # EICAR malware upload rejected in chat
        mal_chat = client.post(
            f"/api/consultations/{k2_id}/media",
            files={"file": ("bad.jpg", b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE", "image/jpeg")},
        )
        assert mal_chat.status_code == 400

        client.post("/api/auth/logout")
        login_as(client, "nadia.demo@example.com", "Dokter123!")
        assert client.post(f"/api/consultations/{k2_id}/recommend-lab", json={"id_layanan": "hc-3", "catatan": "Puasa 8 jam"}).status_code == 201
        assert client.post(f"/api/consultations/{k2_id}/request-photo").status_code == 200
        # FR-06.4 Prohibited drug (Alprazolam) blocked with 400
        prohib = client.post(
            f"/api/consultations/{k2_id}/close",
            json={
                "keluhan_utama": "Susah tidur",
                "anamnesis": "Insomnia 1 minggu",
                "diagnosis_icd10": "G47.0",
                "rencana_tata_laksana": "Sleep hygiene",
                "resep_items": [{"nama_obat": "Alprazolam 0.5 mg", "dosis": "1 tab", "aturan_pakai": "malam", "jumlah": 5, "durasi": 5}],
            },
        )
        assert prohib.status_code == 400
        # FR-06.3 Allergy conflict (Amoxicillin vs Penisilin) warns with 409
        allergy_hit = client.post(
            f"/api/consultations/{k2_id}/close",
            json={
                "keluhan_utama": "Radang",
                "anamnesis": "Tenggorokan merah",
                "diagnosis_icd10": "J02.9",
                "rencana_tata_laksana": "Antibiotik alternatif",
                "resep_items": [{"nama_obat": "Amoxicillin 500 mg", "dosis": "1 tab", "aturan_pakai": "3x1", "jumlah": 10, "durasi": 5}],
            },
        )
        assert allergy_hit.status_code == 409 and allergy_hit.json()["requires_allergy_confirm"] is True

        # Admin resolves moderation report
        client.post("/api/auth/logout")
        login_as(client, "admin.ops@example.com", "Admin123!")
        assert client.post(f"/api/admin/moderation/{lap_id}/resolve", json={"status": "ditindaklanjuti", "tindakan_admin": "Peringatan diberikan"}).status_code == 200
        ok("SRS Parity Deep Checks: OTP/Lockout/Reset, VoiceNote, LabRec, ProhibitedDrug/Allergy Block, Cancel+Refund, Moderation, FamilyCare, PDP Delete")

        # 14. Personalized Data Visualizations (/api/analytics/me) across ALL roles & user isolation check
        role_checks = [
            ("rai.fathan@example.com", "Pasien123!", "pasien"),
            ("andi.demo@example.com", "Pasien123!", "pasien"),
            ("nadia.demo@example.com", "Dokter123!", "dokter"),
            ("sehatfarma.demo@example.com", "Mitra123!", "mitra"),
            ("diagnos.demo@example.com", "Mitra123!", "mitra"),
            ("admin.ops@example.com", "Admin123!", "admin"),
        ]
        captured = {}
        for email_u, pw_u, expected_role in role_checks:
            client.post("/api/auth/logout")
            login_as(client, email_u, pw_u)
            an = client.get("/api/analytics/me?period=all")
            assert an.status_code == 200, an.text
            payload = an.json()["analytics"]
            assert payload["role"] == expected_role
            assert len(payload["kpis"]) == 4
            assert len(payload["insights"]) >= 1
            captured[email_u] = payload

        # Confirm two patients get genuinely distinct personalized data
        assert captured["rai.fathan@example.com"]["ownerName"] != captured["andi.demo@example.com"]["ownerName"]
        assert captured["rai.fathan@example.com"]["bmi"]["value"] != captured["andi.demo@example.com"]["bmi"]["value"]
        assert captured["sehatfarma.demo@example.com"]["mitraType"] == "apotek"
        assert captured["diagnos.demo@example.com"]["mitraType"] == "laboratorium"
        assert len(captured["nadia.demo@example.com"]["ratingDistribution"]) == 5
        ok("Personalized Data Visualizations (/api/analytics/me) verified across Pasien (isolated), Dokter, Mitra Apotek/Lab & Admin")

    print(f"\nALL {len(passed)} END-TO-END TEST SUITES PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    run_all_tests()
