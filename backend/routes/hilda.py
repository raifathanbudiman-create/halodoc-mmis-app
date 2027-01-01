"""HILDA Navigation Assistant & NFR-30 Emergency Keyword Detection."""
from __future__ import annotations

import re

from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.database import get_db
from backend.schemas import HildaAskRequest
from backend.security import require_auth

EMERGENCY_KEYWORDS = [
    "nyeri dada",
    "sesak napas berat",
    "pingsan",
    "tidak sadar",
    "kejang",
    "pendarahan hebat",
    "bunuh diri",
]


async def ask_hilda(request: Request) -> JSONResponse:
    try:
        data = HildaAskRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Pertanyaan tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        _, err = require_auth(request, db)
        if err:
            return err

    q = data.question.strip()
    low = q.lower()
    if any(kw in low for kw in EMERGENCY_KEYWORDS):
        return JSONResponse(
            {
                "is_emergency": True,
                "reply": (
                    "⚠️ PERINGATAN DARURAT (NFR-30): Keluhan Anda mengandung indikasi kondisi gawat darurat. "
                    "Layanan telemedisin tidak menggantikan UGD. Segera hubungi 119 / ambulans atau kunjungi IGD terdekat!"
                ),
                "action": None,
            }
        )

    if re.search(r"analitik|grafik|statistik|visualisasi|laporan saya|pengeluaran saya|skor kesehatan", low):
        return JSONResponse(
            {
                "is_emergency": False,
                "reply": "Lihat grafik kesehatan, skor kepatuhan, zona BMI, dan tren transaksi yang dipersonalisasi khusus untuk akun Anda di halaman Profil.",
                "action": {"label": "Buka Halaman Profil", "page": "dashboard"},
            }
        )
    if re.search(r"prediksi|triase|cek gejala|risiko diabetes|risiko jantung|kardiometabolik|ramal|estimasi biaya", low):
        return JSONResponse(
            {
                "is_emergency": False,
                "reply": "Gunakan fitur Prediksi Kesehatan AI untuk menganalisis gejala (ICD-10), risiko kardiometabolik & kurva BMI 6 bulan, serta jam konsultasi tercepat.",
                "action": {"label": "Buka Prediksi AI", "page": "predictions"},
            }
        )
    if re.search(r"obat|vitamin|resep|paracetamol|beli|apotek|sangobion", low):
        return JSONResponse(
            {
                "is_emergency": False,
                "reply": "Anda dapat mencari obat, vitamin, atau mengunggah foto resep fisik di Toko Kesehatan.",
                "action": {"label": "Buka Toko Kesehatan", "page": "pharmacy"},
            }
        )
    if re.search(r"vaksin|homecare|lab|cek darah|halofit|glp|rumah sakit|janji", low):
        return JSONResponse(
            {
                "is_emergency": False,
                "reply": "Layanan vaksinasi, tes lab di rumah, Halofit, dan janji RS tersedia di menu Homecare & Janji.",
                "action": {"label": "Buka Homecare & Janji", "page": "homecare"},
            }
        )
    if re.search(r"artikel|baca|info|tips|edukasi", low):
        return JSONResponse(
            {
                "is_emergency": False,
                "reply": "Kami menyediakan artikel kesehatan yang telah ditinjau oleh dokter berlisensi.",
                "action": {"label": "Baca Artikel Kesehatan", "page": "articles"},
            }
        )
    if re.search(r"rme|rekam medis|riwayat|bmi|profil|transaksi", low):
        return JSONResponse(
            {
                "is_emergency": False,
                "reply": "Anda dapat melihat Rekam Medis Elektronik (RME), resep, kalkulator BMI, dan riwayat transaksi di menu Riwayat & Profil.",
                "action": {"label": "Buka Riwayat & Profil", "page": "dashboard"},
            }
        )

    return JSONResponse(
        {
            "is_emergency": False,
            "reply": "Untuk keluhan tersebut, Anda dapat berkonsultasi langsung melalui Chat atau Video Call bersama Dokter Umum dan Spesialis kami.",
            "action": {"label": "Cari Dokter Sekarang", "page": "doctors"},
        }
    )


routes = [
    Route("/api/hilda/ask", ask_hilda, methods=["POST"]),
]
