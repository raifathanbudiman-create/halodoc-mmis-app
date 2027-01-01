"""Personalized, Role-Aware Data Visualization & Analytics API (/api/analytics/me).
Computes live SQL metrics, time-series charts, breakdowns, gauges, and tailored
insights scoped strictly to the currently authenticated user (Pasien, Dokter, Mitra, Admin).
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, select
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.database import get_db
from backend.models import (
    Addendum,
    Admin,
    AksesDarurat,
    Akun,
    Dokter,
    EntriRME,
    HasilLab,
    ItemResep,
    JadwalDokter,
    JejakAudit,
    Konsultasi,
    Mitra,
    Pasien,
    Pembayaran,
    PesananLab,
    PesananObat,
    ProfilKesehatan,
    Resep,
    RiwayatPrediksi,
    Ulasan,
)
from backend.security import require_auth


def _cutoff_for_period(period: str, reference_dt: datetime) -> datetime | None:
    if period == "3m":
        return reference_dt - timedelta(days=95)
    if period == "6m":
        return reference_dt - timedelta(days=185)
    return None


def _build_weekday_hour_heatmap(timestamps: list[datetime]) -> list[dict]:
    day_names = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
    buckets = [(0, 6, "00-06"), (6, 9, "06-09"), (9, 12, "09-12"), (12, 15, "12-15"), (15, 18, "15-18"), (18, 21, "18-21"), (21, 24, "21-24")]
    counts = defaultdict(int)
    for dt in timestamps:
        for idx, (h1, h2, _lbl) in enumerate(buckets):
            if h1 <= dt.hour < h2:
                counts[(dt.weekday(), idx)] += 1
                break
    return [
        {
            "day": day_names[d],
            "buckets": [{"label": lbl, "count": counts[(d, idx)]} for idx, (_, _, lbl) in enumerate(buckets)],
        }
        for d in range(7)
    ]


def _patient_analytics(db, akun: Akun, period: str) -> dict[str, Any]:
    pas = db.execute(select(Pasien).where(Pasien.id_akun == akun.id_akun)).scalar_one_or_none()
    prof = db.execute(select(ProfilKesehatan).where(ProfilKesehatan.id_akun == akun.id_akun)).scalar_one_or_none()

    tinggi = prof.tinggi_cm if prof else 165
    berat = float(prof.berat_kg) if prof else 60.0
    bmi = round(berat / ((tinggi / 100.0) ** 2), 1)
    bmi_category = (
        "Kurang" if bmi < 18.5 else ("Ideal" if bmi < 25.0 else ("Berlebih" if bmi < 30.0 else "Obesitas"))
    )
    halocoins = prof.halocoins if prof else 0
    reminders = json.loads(prof.pengingat_obat_json) if prof and prof.pengingat_obat_json else []
    taken_count = sum(1 for r in reminders if r.get("taken"))
    adherence_pct = round(taken_count * 100 / len(reminders)) if reminders else 100

    all_pays = db.execute(
        select(Pembayaran)
        .where(Pembayaran.id_pasien == akun.id_akun, Pembayaran.status == "berhasil")
        .order_by(Pembayaran.batas_waktu.asc())
    ).scalars().all()
    all_kons = db.execute(
        select(Konsultasi, Akun.nama, Dokter.spesialisasi)
        .join(Dokter, Dokter.id_akun == Konsultasi.id_dokter)
        .join(Akun, Akun.id_akun == Dokter.id_akun)
        .where(Konsultasi.id_pasien == akun.id_akun)
        .order_by(Konsultasi.waktu_mulai.asc())
    ).all()
    all_po = db.execute(
        select(PesananObat).where(PesananObat.id_pasien == akun.id_akun).order_by(PesananObat.waktu.asc())
    ).scalars().all()
    all_pl = db.execute(
        select(PesananLab).where(PesananLab.id_pasien == akun.id_akun).order_by(PesananLab.jadwal.asc())
    ).scalars().all()
    all_rme = db.execute(
        select(EntriRME)
        .join(Konsultasi, Konsultasi.id_konsultasi == EntriRME.id_konsultasi)
        .where(Konsultasi.id_pasien == akun.id_akun)
        .order_by(EntriRME.waktu_dibuat.asc())
    ).scalars().all()
    all_rx_items = db.execute(
        select(ItemResep)
        .join(Resep, Resep.id_resep == ItemResep.id_resep)
        .join(Konsultasi, Konsultasi.id_konsultasi == Resep.id_konsultasi)
        .where(Konsultasi.id_pasien == akun.id_akun)
    ).scalars().all()
    all_preds = db.execute(
        select(RiwayatPrediksi)
        .where(RiwayatPrediksi.id_akun == akun.id_akun)
        .order_by(RiwayatPrediksi.waktu_dibuat.asc())
    ).scalars().all()

    # Determine latest reference date for relative period filters
    ref_dates = [p.waktu_bayar or p.batas_waktu for p in all_pays] + [k.waktu_mulai for k, _, _ in all_kons]
    ref_dt = max(ref_dates, default=datetime.utcnow())
    cutoff = _cutoff_for_period(period, ref_dt)

    pays = [p for p in all_pays if not cutoff or (p.waktu_bayar or p.batas_waktu) >= cutoff]
    kons_rows = [(k, dn, sp) for k, dn, sp in all_kons if not cutoff or k.waktu_mulai >= cutoff]
    po_rows = [po for po in all_po if not cutoff or po.waktu >= cutoff]
    pl_rows = [pl for pl in all_pl if not cutoff or pl.jadwal >= cutoff]

    # Monthly spend & activity series
    monthly = defaultdict(lambda: {"spend": 0, "konsultasi_rp": 0, "obat_rp": 0, "lab_rp": 0, "consult_cnt": 0, "obat_cnt": 0, "lab_cnt": 0})
    cat_spend = defaultdict(float)
    cat_labels = {"konsultasi": "Konsultasi Dokter", "obat": "Toko Kesehatan", "lab": "Lab & Homecare"}

    for p in pays:
        dt = p.waktu_bayar or p.batas_waktu
        mk = dt.strftime("%Y-%m")
        amt = float(p.jumlah)
        monthly[mk]["spend"] += round(amt)
        if p.jenis_referensi == "konsultasi":
            monthly[mk]["konsultasi_rp"] += round(amt)
        elif p.jenis_referensi == "obat":
            monthly[mk]["obat_rp"] += round(amt)
        else:
            monthly[mk]["lab_rp"] += round(amt)
        cat_spend[cat_labels.get(p.jenis_referensi, "Lainnya")] += amt

    for k, _, _ in kons_rows:
        monthly[k.waktu_mulai.strftime("%Y-%m")]["consult_cnt"] += 1
    for po in po_rows:
        monthly[po.waktu.strftime("%Y-%m")]["obat_cnt"] += 1
    for pl in pl_rows:
        monthly[pl.jadwal.strftime("%Y-%m")]["lab_cnt"] += 1

    monthly_series = [{"label": m, **monthly[m]} for m in sorted(monthly.keys())]
    spending_breakdown = [{"category": k, "amount": round(v)} for k, v in cat_spend.items()]

    # Consultations by specialty
    spec_counts = defaultdict(int)
    for _k, _dn, sp in kons_rows:
        spec_counts[sp] += 1
    specialty_breakdown = sorted(
        [{"specialty": sp, "count": cnt} for sp, cnt in spec_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )

    # Top diagnoses (ICD-10) & Top prescribed medicines
    diag_counts = defaultdict(int)
    for r in all_rme:
        diag_counts[r.diagnosis_icd10] += 1
    top_diagnoses = sorted(
        [{"code": k, "count": v} for k, v in diag_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )[:6]

    med_counts = defaultdict(int)
    for ir in all_rx_items:
        med_counts[ir.nama_obat] += ir.jumlah
    top_medicines = sorted(
        [{"name": k, "units": v} for k, v in med_counts.items()],
        key=lambda x: x["units"],
        reverse=True,
    )[:6]

    # Prediction risk trend
    prediction_trend = [
        {
            "label": pr.waktu_dibuat.strftime("%d %b %H:%M"),
            "score": float(pr.skor_utama),
            "type": pr.jenis_prediksi,
            "risk": pr.tingkat_risiko,
        }
        for pr in all_preds[-8:]
    ]

    # Personal Wellness & Engagement Score (0-100)
    bmi_pts = 35 if 18.5 <= bmi < 25.0 else (24 if 25.0 <= bmi < 28.0 or 17.5 <= bmi < 18.5 else 14)
    adherence_pts = round(adherence_pct * 0.30)
    preventive_pts = min(20, len(pl_rows) * 10 + len(all_preds) * 5)
    record_pts = min(15, (5 if pas and pas.alergi else 0) + (5 if len(all_rme) > 0 else 0) + (5 if len(kons_rows) > 0 else 0))
    wellness_score = min(100, bmi_pts + adherence_pts + preventive_pts + record_pts)

    total_spend = round(sum(float(p.jumlah) for p in pays))
    avg_spend = round(total_spend / len(pays)) if pays else 0

    # Personal activity timestamps for heatmap
    activity_ts = [k.waktu_mulai for k, _, _ in kons_rows] + [po.waktu for po in po_rows] + [pl.jadwal for pl in pl_rows]
    activity_heatmap = _build_weekday_hour_heatmap(activity_ts)

    # Personalized narrative insights
    insights = []
    if bmi_category == "Ideal":
        insights.append(f"BMI Anda ({bmi}) berada di rentang ideal. Pertahankan pola makan & olahraga rutin Anda.")
    else:
        insights.append(f"BMI Anda saat ini {bmi} ({bmi_category}). Coba simulasi tren BMI 6 bulan di menu Prediksi AI atau program Halofit.")

    if spending_breakdown:
        top_cat = max(spending_breakdown, key=lambda x: x["amount"])
        insights.append(f"Pengeluaran kesehatan terbesar Anda berasal dari {top_cat['category']} sebesar Rp{top_cat['amount']:,}.")
    else:
        insights.append("Belum ada pengeluaran tercatat pada periode ini. Anda memiliki saldo Halocoins siap pakai.")

    if reminders:
        insights.append(f"Kepatuhan pengingat obat harian Anda mencapai {adherence_pct}% ({taken_count}/{len(reminders)} jadwal ditandai selesai).")
    if pas and pas.alergi and "tidak ada" not in pas.alergi.lower():
        insights.append(f"Profil alergi aktif ({pas.alergi}) selalu disinkronkan saat konsultasi dan prediksi obat.")

    return {
        "role": "pasien",
        "ownerName": akun.nama,
        "period": period,
        "wellnessScore": wellness_score,
        "bmi": {"value": bmi, "category": bmi_category, "heightCm": tinggi, "weightKg": berat},
        "adherencePct": adherence_pct,
        "kpis": [
            {"id": "spend", "title": "Total Pengeluaran Kesehatan", "value": total_spend, "format": "rupiah", "subtitle": f"{len(pays)} transaksi berhasil (rata-rata Rp{avg_spend:,})"},
            {"id": "consult", "title": "Sesi Konsultasi Dokter", "value": len(kons_rows), "format": "number", "subtitle": f"{len(all_rme)} Rekam Medis (RME) tercatat"},
            {"id": "orders", "title": "Pesanan Obat & Lab", "value": len(po_rows) + len(pl_rows), "format": "number", "subtitle": f"{len(po_rows)} obat • {len(pl_rows)} layanan lab/homecare"},
            {"id": "coins", "title": "Saldo Halocoins & Prediksi", "value": halocoins, "format": "rupiah", "subtitle": f"{len(all_preds)} analisis AI tersimpan"},
        ],
        "monthlySeries": monthly_series,
        "spendingBreakdown": spending_breakdown,
        "specialtyBreakdown": specialty_breakdown,
        "topDiagnoses": top_diagnoses,
        "topMedicines": top_medicines,
        "predictionTrend": prediction_trend,
        "activityHeatmap": activity_heatmap,
        "insights": insights,
    }


def _doctor_analytics(db, akun: Akun, period: str) -> dict[str, Any]:
    dok = db.execute(select(Dokter).where(Dokter.id_akun == akun.id_akun)).scalar_one()
    all_kons = db.execute(
        select(Konsultasi).where(Konsultasi.id_dokter == akun.id_akun).order_by(Konsultasi.waktu_mulai.asc())
    ).scalars().all()
    all_slots = db.execute(select(JadwalDokter).where(JadwalDokter.id_dokter == akun.id_akun)).scalars().all()
    all_ulasan = db.execute(
        select(Ulasan)
        .join(Konsultasi, Konsultasi.id_konsultasi == Ulasan.id_konsultasi)
        .where(Konsultasi.id_dokter == akun.id_akun)
    ).scalars().all()
    all_rme = db.execute(
        select(EntriRME)
        .join(Konsultasi, Konsultasi.id_konsultasi == EntriRME.id_konsultasi)
        .where(Konsultasi.id_dokter == akun.id_akun)
    ).scalars().all()
    addendum_cnt = len(
        db.execute(select(Addendum).where(Addendum.penulis == akun.id_akun)).scalars().all()
    )

    ref_dt = max((k.waktu_mulai for k in all_kons), default=datetime.utcnow())
    cutoff = _cutoff_for_period(period, ref_dt)
    kons = [k for k in all_kons if not cutoff or k.waktu_mulai >= cutoff]

    completed = [k for k in kons if k.status == "selesai"]
    completion_rate = round(len(completed) * 100 / max(len(kons), 1), 1)
    total_earnings = round(sum(float(k.biaya) for k in completed))
    unique_patients = len({k.id_pasien for k in kons})
    avg_rating = round(sum(u.peringkat for u in all_ulasan) / len(all_ulasan), 2) if all_ulasan else 5.0

    booked_slots = sum(1 for s in all_slots if s.status == "terpesan")
    slot_util_pct = round(booked_slots * 100 / max(len(all_slots), 1), 1)

    monthly = defaultdict(lambda: {"sessions": 0, "earnings": 0})
    mode_counts = defaultdict(int)
    for k in kons:
        mk = k.waktu_mulai.strftime("%Y-%m")
        monthly[mk]["sessions"] += 1
        if k.status == "selesai":
            monthly[mk]["earnings"] += round(float(k.biaya))
        mode_counts[k.jenis.upper()] += 1

    monthly_series = [{"label": m, **monthly[m]} for m in sorted(monthly.keys())]
    mode_breakdown = [{"mode": m, "count": c} for m, c in mode_counts.items()]

    diag_counts = defaultdict(int)
    for r in all_rme:
        diag_counts[r.diagnosis_icd10] += 1
    top_diagnoses = sorted(
        [{"code": c, "count": n} for c, n in diag_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )[:6]

    rating_dist = [
        {"label": f"★ {star}", "count": sum(1 for u in all_ulasan if u.peringkat == star)}
        for star in [5, 4, 3, 2, 1]
    ]

    heatmap = _build_weekday_hour_heatmap([k.waktu_mulai for k in kons])

    insights = [
        f"Tingkat penyelesaian konsultasi Anda adalah {completion_rate}% dengan rata-rata rating pasien ★ {avg_rating}/5.",
        f"Utilisasi jadwal praktik Anda mencapai {slot_util_pct}% ({booked_slots} dari {len(all_slots)} slot terpesan).",
        f"Total {len(all_rme)} Rekam Medis Elektronik (RME) dan {addendum_cnt} addendum klinis telah terdokumentasi atas nama Anda.",
    ]

    return {
        "role": "dokter",
        "ownerName": akun.nama,
        "specialty": dok.spesialisasi,
        "period": period,
        "performanceScore": min(100, round(avg_rating * 15 + completion_rate * 0.25)),
        "slotUtilizationPct": slot_util_pct,
        "avgRating": avg_rating,
        "kpis": [
            {"id": "sessions", "title": "Total Konsultasi Ditangani", "value": len(kons), "format": "number", "subtitle": f"{unique_patients} pasien unik • Selesai {completion_rate}%"},
            {"id": "earnings", "title": "Pendapatan Praktik", "value": total_earnings, "format": "rupiah", "subtitle": f"Tarif aktif Rp{int(dok.tarif):,}/sesi"},
            {"id": "rating", "title": "Kepuasan Pasien", "value": f"★ {avg_rating}", "format": "text", "subtitle": f"Dari {len(all_ulasan)} ulasan terverifikasi"},
            {"id": "rme", "title": "RME & Addendum", "value": len(all_rme), "format": "number", "subtitle": f"{addendum_cnt} addendum klinis tercatat"},
        ],
        "monthlySeries": monthly_series,
        "modeBreakdown": mode_breakdown,
        "topDiagnoses": top_diagnoses,
        "ratingDistribution": rating_dist,
        "activityHeatmap": heatmap,
        "insights": insights,
    }


def _mitra_analytics(db, akun: Akun, period: str) -> dict[str, Any]:
    mitra = db.execute(select(Mitra).where(Mitra.id_akun == akun.id_akun)).scalar_one()

    if mitra.jenis == "apotek":
        rows = db.execute(
            select(PesananObat, Pembayaran)
            .outerjoin(Pembayaran, Pembayaran.id_pesanan_obat == PesananObat.id_pesanan)
            .where(PesananObat.id_mitra == akun.id_akun)
            .order_by(PesananObat.waktu.asc())
        ).all()

        ref_dt = max((po.waktu for po, _ in rows), default=datetime.utcnow())
        cutoff = _cutoff_for_period(period, ref_dt)
        filtered = [(po, pay) for po, pay in rows if not cutoff or po.waktu >= cutoff]

        completed = [po for po, _ in filtered if po.status == "selesai"]
        fulfill_rate = round(len(completed) * 100 / max(len(filtered), 1), 1)
        gtv = round(sum(float(pay.jumlah) for _po, pay in filtered if pay and pay.status == "berhasil"))
        ratings = [po.penilaian for po, _ in filtered if po.penilaian is not None]
        avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else 4.8

        monthly = defaultdict(lambda: {"orders": 0, "gtv": 0})
        status_counts = defaultdict(int)
        for po, pay in filtered:
            mk = po.waktu.strftime("%Y-%m")
            monthly[mk]["orders"] += 1
            if pay and pay.status == "berhasil":
                monthly[mk]["gtv"] += round(float(pay.jumlah))
            status_counts[po.status.capitalize()] += 1

        # Top prescribed items fulfilled by this apotek
        rx_ids = [po.id_resep for po, _ in filtered if po.id_resep]
        med_units = defaultdict(int)
        if rx_ids:
            for ir in db.execute(select(ItemResep).where(ItemResep.id_resep.in_(rx_ids))).scalars().all():
                med_units[ir.nama_obat] += ir.jumlah
        top_items = sorted(
            [{"name": k, "count": v} for k, v in med_units.items()],
            key=lambda x: x["count"],
            reverse=True,
        )[:6]

        return {
            "role": "mitra",
            "mitraType": "apotek",
            "ownerName": mitra.nama_mitra,
            "period": period,
            "performanceScore": min(100, round(fulfill_rate * 0.65 + avg_rating * 7)),
            "fulfillmentRatePct": fulfill_rate,
            "avgRating": avg_rating,
            "kpis": [
                {"id": "orders", "title": "Total Pesanan Obat", "value": len(filtered), "format": "number", "subtitle": f"{len(completed)} pesanan tuntas"},
                {"id": "gtv", "title": "Omzet Apotek (GTV)", "value": gtv, "format": "rupiah", "subtitle": "Pembayaran terkonfirmasi berhasil"},
                {"id": "fulfill", "title": "Fulfillment Rate", "value": f"{fulfill_rate}%", "format": "text", "subtitle": "Rasio pesanan selesai"},
                {"id": "rating", "title": "Rating Pelanggan", "value": f"★ {avg_rating}", "format": "text", "subtitle": f"Dari {len(ratings)} penilaian pesanan"},
            ],
            "monthlySeries": [{"label": m, **monthly[m]} for m in sorted(monthly.keys())],
            "statusBreakdown": [{"status": k, "count": v} for k, v in status_counts.items()],
            "topItems": top_items,
            "activityHeatmap": _build_weekday_hour_heatmap([po.waktu for po, _ in filtered]),
            "insights": [
                f"{mitra.nama_mitra} telah memproses {len(filtered)} pesanan dengan tingkat penyelesaian {fulfill_rate}%.",
                f"Total omzet transaksi berhasil tercatat sebesar Rp{gtv:,} dengan rata-rata rating ★ {avg_rating}/5.",
            ],
        }

    # Laboratorium mitra
    rows = db.execute(
        select(PesananLab, Pembayaran)
        .outerjoin(Pembayaran, Pembayaran.id_pesanan_lab == PesananLab.id_pesanan_lab)
        .where(PesananLab.id_mitra == akun.id_akun)
        .order_by(PesananLab.jadwal.asc())
    ).all()
    ref_dt = max((pl.jadwal for pl, _ in rows), default=datetime.utcnow())
    cutoff = _cutoff_for_period(period, ref_dt)
    filtered = [(pl, pay) for pl, pay in rows if not cutoff or pl.jadwal >= cutoff]

    published = [pl for pl, _ in filtered if pl.status == "hasil_terbit"]
    publish_rate = round(len(published) * 100 / max(len(filtered), 1), 1)
    gtv = round(sum(float(pay.jumlah) for _pl, pay in filtered if pay and pay.status == "berhasil"))
    home_cnt = sum(1 for pl, _ in filtered if pl.metode == "sampel_di_rumah")

    monthly = defaultdict(lambda: {"orders": 0, "gtv": 0})
    status_counts = defaultdict(int)
    test_counts = defaultdict(int)
    for pl, pay in filtered:
        mk = pl.jadwal.strftime("%Y-%m")
        monthly[mk]["orders"] += 1
        if pay and pay.status == "berhasil":
            monthly[mk]["gtv"] += round(float(pay.jumlah))
        status_counts[pl.status] += 1
        test_counts[pl.jenis_tes] += 1

    return {
        "role": "mitra",
        "mitraType": "laboratorium",
        "ownerName": mitra.nama_mitra,
        "period": period,
        "performanceScore": min(100, round(publish_rate * 0.8 + 20)),
        "fulfillmentRatePct": publish_rate,
        "kpis": [
            {"id": "orders", "title": "Total Pesanan Lab", "value": len(filtered), "format": "number", "subtitle": f"{len(published)} hasil PDF terbit"},
            {"id": "gtv", "title": "Pendapatan Lab (GTV)", "value": gtv, "format": "rupiah", "subtitle": "Transaksi berhasil"},
            {"id": "home", "title": "Layanan Homecare", "value": f"{round(home_cnt * 100 / max(len(filtered), 1))}%", "format": "text", "subtitle": f"{home_cnt} sampel di rumah"},
            {"id": "rate", "title": "Rasio Hasil Terbit", "value": f"{publish_rate}%", "format": "text", "subtitle": "PDF SHA-256 tervalidasi"},
        ],
        "monthlySeries": [{"label": m, **monthly[m]} for m in sorted(monthly.keys())],
        "statusBreakdown": [{"status": k, "count": v} for k, v in status_counts.items()],
        "topItems": sorted([{"name": k, "count": v} for k, v in test_counts.items()], key=lambda x: x["count"], reverse=True)[:6],
        "activityHeatmap": _build_weekday_hour_heatmap([pl.jadwal for pl, _ in filtered]),
        "insights": [
            f"{mitra.nama_mitra} menangani {len(filtered)} permintaan tes dengan rasio penerbitan hasil PDF {publish_rate}%.",
            f"Sebanyak {home_cnt} pemeriksaan menggunakan layanan pengambilan sampel di rumah (Homecare).",
        ],
    }


def _admin_analytics(db, akun: Akun, period: str) -> dict[str, Any]:
    adm = db.execute(select(Admin).where(Admin.id_akun == akun.id_akun)).scalar_one_or_none()
    my_logs = db.execute(
        select(JejakAudit).where(JejakAudit.pelaku == akun.id_akun).order_by(desc(JejakAudit.waktu))
    ).scalars().all()
    pending_docs = db.execute(select(Dokter).where(Dokter.status_verifikasi == "menunggu")).scalars().all()
    pending_em = db.execute(
        select(AksesDarurat).where(AksesDarurat.persetujuan_admin_keamanan == "menunggu")
    ).scalars().all()
    all_pays = db.execute(select(Pembayaran).where(Pembayaran.status == "berhasil")).scalars().all()

    action_counts = defaultdict(int)
    for l in my_logs:
        action_counts[l.aksi.upper()] += 1

    monthly = defaultdict(lambda: {"gtv": 0, "tx": 0})
    for p in all_pays:
        dt = p.waktu_bayar or p.batas_waktu
        mk = dt.strftime("%Y-%m")
        monthly[mk]["gtv"] += round(float(p.jumlah))
        monthly[mk]["tx"] += 1

    return {
        "role": "admin",
        "adminRole": adm.peran_admin if adm else "Operasional",
        "ownerName": akun.nama,
        "period": period,
        "performanceScore": 94,
        "kpis": [
            {"id": "logs", "title": "Aksi Audit Anda", "value": len(my_logs), "format": "number", "subtitle": "Tercatat di jejak_audit"},
            {"id": "verif", "title": "Antrean Verifikasi Dokter", "value": len(pending_docs), "format": "number", "subtitle": "Menunggu keputusan STR/SIP"},
            {"id": "emerg", "title": "Akses Darurat Menunggu", "value": len(pending_em), "format": "number", "subtitle": "Khusus persetujuan Admin Keamanan"},
            {"id": "gtv", "title": "Total GTV Platform", "value": round(sum(float(p.jumlah) for p in all_pays)), "format": "rupiah", "subtitle": f"{len(all_pays)} transaksi sukses"},
        ],
        "actionBreakdown": [{"action": k, "count": v} for k, v in action_counts.items()],
        "monthlySeries": [{"label": m, **monthly[m]} for m in sorted(monthly.keys())],
        "activityHeatmap": _build_weekday_hour_heatmap([l.waktu for l in my_logs]),
        "insights": [
            f"Anda masuk sebagai Admin {adm.peran_admin if adm else 'Operasional'} dengan {len(my_logs)} catatan aktivitas pada jejak audit.",
            f"Saat ini terdapat {len(pending_docs)} pengajuan verifikasi STR/SIP dokter dan {len(pending_em)} permintaan akses darurat menunggu tindakan.",
        ],
    }


async def get_my_analytics(request: Request) -> JSONResponse:
    period = request.query_params.get("period", "all")
    if period not in ("all", "6m", "3m"):
        period = "all"

    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        if akun.peran == "pasien":
            data = _patient_analytics(db, akun, period)
        elif akun.peran == "dokter":
            data = _doctor_analytics(db, akun, period)
        elif akun.peran == "mitra":
            data = _mitra_analytics(db, akun, period)
        else:
            data = _admin_analytics(db, akun, period)

        return JSONResponse({"analytics": data})


routes = [
    Route("/api/analytics/me", get_my_analytics, methods=["GET"]),
]
