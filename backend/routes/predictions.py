"""AI Health Prediction Endpoints (Symptom Triage, Cardiometabolic & BMI, Personal Cost/Wait-Time Forecast)."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import desc, select
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.database import get_db
from backend.ml_predictor import prediction_engine
from backend.models import (
    Akun,
    Dokter,
    EntriRME,
    ItemResep,
    Konsultasi,
    LayananHomecare,
    Pasien,
    Pembayaran,
    PesananObat,
    ProdukFarmasi,
    Resep,
    RiwayatPrediksi,
)
from backend.schemas import CardiometabolicPredictionRequest, SymptomPredictionRequest
from backend.security import get_client_ip, require_auth, write_audit_log


def _find_matching_doctors(db, specialty_hint: str) -> list[dict]:
    rows = db.execute(
        select(Dokter, Akun)
        .join(Akun, Akun.id_akun == Dokter.id_akun)
        .where(Dokter.status_verifikasi == "disetujui", Akun.status_akun == "aktif")
        .order_by(Dokter.tarif.asc())
    ).all()
    hint = (specialty_hint or "").lower()
    matched = [
        {
            "id_dokter": d.id_akun,
            "nama": a.nama,
            "spesialisasi": d.spesialisasi,
            "tarif": float(d.tarif),
            "nomor_str": d.nomor_str,
        }
        for d, a in rows
        if hint in d.spesialisasi.lower() or d.spesialisasi.lower() in hint
    ]
    if not matched:
        matched = [
            {
                "id_dokter": d.id_akun,
                "nama": a.nama,
                "spesialisasi": d.spesialisasi,
                "tarif": float(d.tarif),
                "nomor_str": d.nomor_str,
            }
            for d, a in rows[:2]
        ]
    return matched[:3]


def _find_matching_products(db, keywords: list[str]) -> list[dict]:
    rows = db.execute(select(ProdukFarmasi).where(ProdukFarmasi.stok > 0)).scalars().all()
    out = []
    for p in rows:
        low_name = p.nama_produk.lower()
        if any(kw.lower() in low_name for kw in keywords):
            out.append(
                {
                    "id": p.id_produk,
                    "name": p.nama_produk,
                    "price": float(p.harga),
                    "unit": p.satuan,
                    "stock": p.stok,
                    "requiresPrescription": p.wajib_resep,
                }
            )
    return out[:3]


def _find_matching_homecare(db, keyword: str) -> list[dict]:
    rows = db.execute(select(LayananHomecare)).scalars().all()
    kw = (keyword or "").lower()
    out = [
        {
            "id": s.id_layanan,
            "name": s.nama_layanan,
            "type": s.tipe,
            "price": float(s.harga),
            "provider": s.penyedia,
        }
        for s in rows
        if kw in s.nama_layanan.lower() or kw in s.tipe.lower() or kw in s.grup.lower()
    ]
    return out[:3]


async def predict_symptoms(request: Request) -> JSONResponse:
    try:
        data = SymptomPredictionRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Input gejala tidak valid.", "details": str(exc)}, status_code=400)

    if not data.symptoms and not (data.keluhan_teks or "").strip():
        return JSONResponse(
            {"error": "Pilih minimal satu gejala atau tuliskan keluhan Anda terlebih dahulu."},
            status_code=400,
        )

    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        pas = db.execute(select(Pasien).where(Pasien.id_akun == akun.id_akun)).scalar_one_or_none()
        alergi_str = pas.alergi if pas and pas.alergi else ""

        result = prediction_engine.predict_symptoms(
            symptoms=data.symptoms,
            keluhan_teks=data.keluhan_teks or "",
            durasi_hari=data.durasi_hari,
            suhu_tubuh=data.suhu_tubuh or 37.0,
            tingkat_keparahan=data.tingkat_keparahan,
            patient_allergies=alergi_str,
        )

        top = result["top_conditions"][0]
        result["recommended_doctors"] = _find_matching_doctors(db, result["primary_specialty"])
        result["recommended_products"] = _find_matching_products(db, top.get("product_keywords", []))
        result["recommended_lab"] = _find_matching_homecare(db, top.get("lab_keyword", "Medical Check Up"))

        rec = RiwayatPrediksi(
            id_akun=akun.id_akun,
            jenis_prediksi="gejala_triage",
            ringkasan=f"{top['icd10']} {top['name']} ({top['probability_pct']}%) • Urgensi: {result['urgency'].upper()}",
            tingkat_risiko=result["urgency"],
            skor_utama=Decimal(str(result["risk_score"])),
            input_json=json.dumps(data.model_dump()),
            hasil_json=json.dumps(result),
            waktu_dibuat=datetime.utcnow(),
        )
        db.add(rec)
        db.flush()

        write_audit_log(
            db,
            akun.id_akun,
            "akses",
            f"prediksi_gejala:{rec.id_prediksi}",
            get_client_ip(request),
            None,
            f"top={top['icd10']},urgensi={result['urgency']}",
        )
        db.commit()

        return JSONResponse(
            {
                "id_prediksi": rec.id_prediksi,
                "prediction": result,
            },
            status_code=201,
        )


async def predict_cardiometabolic(request: Request) -> JSONResponse:
    try:
        data = CardiometabolicPredictionRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Parameter kesehatan tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        result = prediction_engine.predict_cardiometabolic(
            usia=data.usia,
            jenis_kelamin=data.jenis_kelamin,
            tinggi_cm=data.tinggi_cm,
            berat_kg=data.berat_kg,
            tekanan_sistolik=data.tekanan_sistolik,
            gula_darah_puasa=data.gula_darah_puasa,
            olahraga_per_minggu=data.olahraga_per_minggu,
            jam_tidur=data.jam_tidur,
            merokok=data.merokok,
            riwayat_keluarga=data.riwayat_keluarga,
            target_defisit_kkal_harian=data.target_defisit_kkal_harian,
        )

        result["recommended_doctors"] = _find_matching_doctors(db, result["recommended_specialty"])
        result["recommended_services"] = _find_matching_homecare(
            db, "Halofit" if result["current_bmi"] >= 25 else "Medical Check Up"
        )

        rec = RiwayatPrediksi(
            id_akun=akun.id_akun,
            jenis_prediksi="risiko_kardiometabolik",
            ringkasan=f"Risiko Kardiometabolik {result['risk_score_pct']}% ({result['risk_tier'].upper()}) • BMI {result['current_bmi']}",
            tingkat_risiko=result["risk_tier"],
            skor_utama=Decimal(str(result["risk_score_pct"])),
            input_json=json.dumps(data.model_dump()),
            hasil_json=json.dumps(result),
            waktu_dibuat=datetime.utcnow(),
        )
        db.add(rec)
        db.flush()

        write_audit_log(
            db,
            akun.id_akun,
            "akses",
            f"prediksi_kardiometabolik:{rec.id_prediksi}",
            get_client_ip(request),
            None,
            f"skor={result['risk_score_pct']}%,tier={result['risk_tier']}",
        )
        db.commit()

        return JSONResponse(
            {
                "id_prediksi": rec.id_prediksi,
                "prediction": result,
            },
            status_code=201,
        )


async def get_personal_forecast(request: Request) -> JSONResponse:
    """Data-driven personal prediction from live DB:
    1. Next-month estimated healthcare budget (from pembayaran)
    2. Medication refill & follow-up checkup dates (from konsultasi, resep, item_resep)
    3. Optimal consultation hours / lowest wait time (from platform-wide konsultasi hourly density)
    """
    save_snapshot = request.query_params.get("save", "false").lower() == "true"

    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        # 1. Personal payment history & monthly spending forecast
        my_pays = db.execute(
            select(Pembayaran)
            .where(Pembayaran.id_pasien == akun.id_akun, Pembayaran.status == "berhasil")
            .order_by(Pembayaran.waktu_bayar.asc())
        ).scalars().all()

        monthly_spend = defaultdict(float)
        by_category = defaultdict(float)
        for p in my_pays:
            dt = p.waktu_bayar or p.batas_waktu
            mk = dt.strftime("%Y-%m")
            amt = float(p.jumlah)
            monthly_spend[mk] += amt
            by_category[p.jenis_referensi] += amt

        months_sorted = sorted(monthly_spend.keys())
        spend_series = [{"label": m, "amount": round(monthly_spend[m])} for m in months_sorted]

        if len(spend_series) >= 2:
            # Linear trend blended with moving average for stability
            avg_spend = sum(x["amount"] for x in spend_series) / len(spend_series)
            trend = (spend_series[-1]["amount"] - spend_series[0]["amount"]) / max(len(spend_series) - 1, 1)
            est_next_month = max(50000, round(avg_spend * 0.65 + (spend_series[-1]["amount"] + trend * 0.5) * 0.35))
            basis_note = f"Dihitung dari {len(my_pays)} transaksi sukses Anda selama {len(spend_series)} bulan."
        elif len(spend_series) == 1:
            est_next_month = round(spend_series[0]["amount"])
            basis_note = f"Dihitung dari {len(my_pays)} transaksi pada bulan terakhir Anda."
        else:
            # Cold-start fallback from platform average consultation + OTC benchmark
            est_next_month = 125000
            basis_note = "Estimasi awal (1x konsultasi dokter umum + 1x obat rutin) karena belum ada riwayat pembayaran."

        # 2. Follow-up & Prescription Refill Predictions
        last_kons = db.execute(
            select(Konsultasi, Akun.nama, Dokter.spesialisasi, EntriRME)
            .join(Dokter, Dokter.id_akun == Konsultasi.id_dokter)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
            .outerjoin(EntriRME, EntriRME.id_konsultasi == Konsultasi.id_konsultasi)
            .where(Konsultasi.id_pasien == akun.id_akun, Konsultasi.status == "selesai")
            .order_by(desc(Konsultasi.waktu_mulai))
        ).first()

        followup_prediction = None
        if last_kons:
            k, doc_nama, doc_spec, rme = last_kons
            followup_date = (k.waktu_selesai or k.waktu_mulai) + timedelta(days=k.batas_tindak_lanjut)
            followup_prediction = {
                "last_consultation_date": k.waktu_mulai.strftime("%Y-%m-%d"),
                "doctor_name": doc_nama,
                "specialty": doc_spec,
                "diagnosis_icd10": rme.diagnosis_icd10 if rme else "-",
                "recommended_followup_date": followup_date.strftime("%Y-%m-%d"),
                "days_window": k.batas_tindak_lanjut,
                "advice": f"Manfaatkan jendela tindak lanjut {k.batas_tindak_lanjut} hari dengan {doc_nama} bila gejala belum pulih total.",
            }

        # Active prescriptions refill forecast
        rx_rows = db.execute(
            select(Resep, ItemResep)
            .join(ItemResep, ItemResep.id_resep == Resep.id_resep)
            .outerjoin(Konsultasi, Konsultasi.id_konsultasi == Resep.id_konsultasi)
            .where(Konsultasi.id_pasien == akun.id_akun)
            .order_by(desc(Resep.tanggal_terbit))
            .limit(6)
        ).all()

        refill_predictions = []
        seen_meds = set()
        for rx, item in rx_rows:
            if item.nama_obat in seen_meds:
                continue
            seen_meds.add(item.nama_obat)
            est_deplete = rx.tanggal_terbit + timedelta(days=item.durasi)
            refill_predictions.append(
                {
                    "nama_obat": item.nama_obat,
                    "kode_resep": rx.kode_verifikasi,
                    "tanggal_terbit": rx.tanggal_terbit.isoformat(),
                    "durasi_hari": item.durasi,
                    "estimasi_habis": est_deplete.isoformat(),
                    "aturan_pakai": item.aturan_pakai,
                }
            )

        # 3. Best Consultation Hours (Lowest Wait-Time Prediction from platform konsultasi history)
        all_kons_times = db.execute(select(Konsultasi.waktu_mulai)).scalars().all()
        hour_slots = [
            ("07:00 - 09:59", range(7, 10)),
            ("10:00 - 12:59", range(10, 13)),
            ("13:00 - 15:59", range(13, 16)),
            ("16:00 - 18:59", range(16, 19)),
            ("19:00 - 21:59", range(19, 22)),
        ]
        slot_counts = []
        for label, hrs in hour_slots:
            cnt = sum(1 for dt in all_kons_times if dt.hour in hrs)
            # Estimated wait minutes scales with demand density (base 2 min + traffic load)
            est_wait_min = max(2, round(2 + cnt * 0.45))
            load_level = "Sepi (Cepat)" if est_wait_min <= 4 else ("Normal" if est_wait_min <= 8 else "Jam Sibuk")
            slot_counts.append(
                {
                    "window": label,
                    "historical_sessions": cnt,
                    "predicted_wait_minutes": est_wait_min,
                    "load_level": load_level,
                }
            )

        best_window = min(slot_counts, key=lambda x: x["predicted_wait_minutes"])

        forecast = {
            "estimated_next_month_spend": est_next_month,
            "spend_basis_note": basis_note,
            "monthly_spend_history": spend_series,
            "spend_by_category": [
                {"category": k.capitalize(), "amount": round(v)} for k, v in by_category.items()
            ],
            "followup_prediction": followup_prediction,
            "refill_predictions": refill_predictions,
            "wait_time_windows": slot_counts,
            "best_consultation_window": best_window,
        }

        if save_snapshot:
            rec = RiwayatPrediksi(
                id_akun=akun.id_akun,
                jenis_prediksi="biaya_kontrol",
                ringkasan=f"Estimasi Biaya Bulan Depan Rp{est_next_month:,.0f} • Jam Tercepat: {best_window['window']}",
                tingkat_risiko="rendah",
                skor_utama=Decimal(str(best_window["predicted_wait_minutes"])),
                input_json=json.dumps({"transactions_analyzed": len(my_pays)}),
                hasil_json=json.dumps(forecast),
                waktu_dibuat=datetime.utcnow(),
            )
            db.add(rec)
            db.commit()

        return JSONResponse({"forecast": forecast})


async def list_prediction_history(request: Request) -> JSONResponse:
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        rows = db.execute(
            select(RiwayatPrediksi)
            .where(RiwayatPrediksi.id_akun == akun.id_akun)
            .order_by(desc(RiwayatPrediksi.waktu_dibuat))
            .limit(20)
        ).scalars().all()

        return JSONResponse(
            {
                "history": [
                    {
                        "id_prediksi": r.id_prediksi,
                        "jenis_prediksi": r.jenis_prediksi,
                        "ringkasan": r.ringkasan,
                        "tingkat_risiko": r.tingkat_risiko,
                        "skor_utama": float(r.skor_utama),
                        "waktu_dibuat": r.waktu_dibuat.strftime("%Y-%m-%d %H:%M"),
                        "hasil": json.loads(r.hasil_json),
                    }
                    for r in rows
                ]
            }
        )


async def delete_prediction_history(request: Request) -> JSONResponse:
    pred_id = request.path_params["id_prediksi"]
    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        rec = db.execute(
            select(RiwayatPrediksi).where(
                RiwayatPrediksi.id_prediksi == pred_id,
                RiwayatPrediksi.id_akun == akun.id_akun,
            )
        ).scalar_one_or_none()
        if not rec:
            return JSONResponse({"error": "Riwayat prediksi tidak ditemukan."}, status_code=404)

        db.delete(rec)
        db.commit()
        return JSONResponse({"message": "Riwayat prediksi dihapus."})


routes = [
    Route("/api/predictions/symptoms", predict_symptoms, methods=["POST"]),
    Route("/api/predictions/cardiometabolic", predict_cardiometabolic, methods=["POST"]),
    Route("/api/predictions/personal-forecast", get_personal_forecast, methods=["GET"]),
    Route("/api/predictions/history", list_prediction_history, methods=["GET"]),
    Route("/api/predictions/history/{id_prediksi}", delete_prediction_history, methods=["DELETE"]),
]
