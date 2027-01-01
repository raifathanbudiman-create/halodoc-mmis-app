"""Electronic Medical Records (RME), Search/Filter (FR-05.8), Addendum, Access Request/Sharing (FR-05.10),
Real PDF Export (FR-05.4) & HL7 FHIR R4 JSON Export (FR-05.11)."""
from __future__ import annotations

from datetime import datetime

from pydantic import ValidationError
from sqlalchemy import desc, select
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from backend.database import get_db
from backend.models import (
    Addendum,
    AksesRME,
    Akun,
    Dokter,
    EntriRME,
    HasilLab,
    Konsultasi,
    Media,
    Pasien,
    Resep,
)
from backend.pdf_utils import build_pdf_bytes
from backend.schemas import AddendumCreateRequest, RmeAccessRequest
from backend.security import get_client_ip, require_auth, write_audit_log, write_notification


async def list_rme(request: Request) -> JSONResponse:
    """List RME entries respecting strict privacy RBAC (Mitra CANNOT access RME!) + FR-05.8 Search/Filter."""
    q_text = (request.query_params.get("q") or "").strip().lower()
    dok_filter = (request.query_params.get("dokter") or "").strip().lower()
    icd_filter = (request.query_params.get("icd10") or "").strip().lower()
    from_date = (request.query_params.get("from_date") or "").strip()
    to_date = (request.query_params.get("to_date") or "").strip()

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "dokter", "admin"])
        if err:
            return err

        q = (
            select(EntriRME, Konsultasi, Dokter, Akun)
            .join(Konsultasi, Konsultasi.id_konsultasi == EntriRME.id_konsultasi)
            .join(Dokter, Dokter.id_akun == Konsultasi.id_dokter)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
        )

        if akun.peran == "pasien":
            q = q.where(Konsultasi.id_pasien == akun.id_akun)
        elif akun.peran == "dokter":
            approved_patients = db.execute(
                select(AksesRME.id_pasien).where(
                    AksesRME.id_dokter == akun.id_akun, AksesRME.status == "disetujui"
                )
            ).scalars().all()
            if approved_patients:
                q = q.where(
                    (Konsultasi.id_dokter == akun.id_akun)
                    | (Konsultasi.id_pasien.in_(approved_patients))
                )
            else:
                q = q.where(Konsultasi.id_dokter == akun.id_akun)

        rows = db.execute(q.order_by(desc(EntriRME.waktu_dibuat)).limit(100)).all()
        patient_ids = {k.id_pasien for _, k, _, _ in rows}
        patient_names = {
            a.id_akun: a.nama
            for a in db.execute(select(Akun).where(Akun.id_akun.in_(patient_ids))).scalars().all()
        } if patient_ids else {}

        # Current patient's shared doctor grants & pending requests (FR-05.10)
        shared_grants = []
        if akun.peran == "pasien":
            grant_rows = db.execute(
                select(AksesRME, Akun.nama, Dokter.spesialisasi)
                .join(Dokter, Dokter.id_akun == AksesRME.id_dokter)
                .join(Akun, Akun.id_akun == Dokter.id_akun)
                .where(AksesRME.id_pasien == akun.id_akun)
                .order_by(desc(AksesRME.waktu))
            ).all()
            seen_docs = set()
            for g, d_nama, d_spec in grant_rows:
                if g.id_dokter in seen_docs:
                    continue
                seen_docs.add(g.id_dokter)
                shared_grants.append(
                    {
                        "id_akses": g.id_akses,
                        "id_dokter": g.id_dokter,
                        "nama_dokter": d_nama,
                        "spesialisasi": d_spec,
                        "status": g.status,
                        "waktu": g.waktu.strftime("%Y-%m-%d %H:%M"),
                    }
                )

        items = []
        for rme, kons, dok, dok_akun in rows:
            date_str = rme.waktu_dibuat.strftime("%Y-%m-%d")
            if from_date and date_str < from_date:
                continue
            if to_date and date_str > to_date:
                continue
            if dok_filter and dok_filter not in dok_akun.nama.lower():
                continue
            if icd_filter and icd_filter not in rme.diagnosis_icd10.lower():
                continue
            if q_text:
                hay = f"{rme.diagnosis_icd10} {rme.keluhan_utama} {rme.anamnesis} {rme.rencana_tata_laksana} {dok_akun.nama}".lower()
                if q_text not in hay:
                    continue

            addendums = db.execute(
                select(Addendum, Akun.nama)
                .join(Akun, Akun.id_akun == Addendum.penulis)
                .where(Addendum.id_entri == rme.id_entri)
                .order_by(Addendum.waktu.asc())
            ).all()
            rx = db.execute(
                select(Resep).where(Resep.id_konsultasi == kons.id_konsultasi)
            ).scalar_one_or_none()
            med = db.execute(
                select(Media).where(Media.id_konsultasi == kons.id_konsultasi)
            ).scalars().first()
            linked_labs = db.execute(
                select(HasilLab).where(HasilLab.id_entri_rme == rme.id_entri, HasilLab.status == "berlaku")
            ).scalars().all()
            items.append(
                {
                    "id_entri": rme.id_entri,
                    "id_konsultasi": rme.id_konsultasi,
                    "id_pasien": kons.id_pasien,
                    "nama_pasien": patient_names.get(kons.id_pasien, "Pasien"),
                    "nama_dokter": dok_akun.nama,
                    "spesialisasi": dok.spesialisasi,
                    "keluhan_utama": rme.keluhan_utama,
                    "anamnesis": rme.anamnesis,
                    "hasil_pengamatan": rme.hasil_pengamatan,
                    "diagnosis_icd10": rme.diagnosis_icd10,
                    "rencana_tata_laksana": rme.rencana_tata_laksana,
                    "versi": rme.versi,
                    "status_rme": rme.status_rme,
                    "waktu_dibuat": rme.waktu_dibuat.strftime("%Y-%m-%d %H:%M"),
                    "kode_resep": rx.kode_verifikasi if rx else None,
                    "id_resep": rx.id_resep if rx else None,
                    "media_hash": med.hash if med else None,
                    "linked_labs": [
                        {"id_hasil": hl.id_hasil, "versi": hl.versi, "download_url": f"/api/lab/results/{hl.id_hasil}/pdf"}
                        for hl in linked_labs
                    ],
                    "addendums": [
                        {
                            "id_addendum": ad.id_addendum,
                            "penulis": ad_nama,
                            "waktu": ad.waktu.strftime("%Y-%m-%d %H:%M"),
                            "nilai_sebelum": ad.nilai_sebelum,
                            "nilai_sesudah": ad.nilai_sesudah,
                        }
                        for ad, ad_nama in addendums
                    ],
                }
            )

        return JSONResponse({"rme": items, "shared_access": shared_grants})


async def add_addendum(request: Request) -> JSONResponse:
    """Doctor appends an immutable addendum to a closed RME entry (UC05)."""
    entri_id = request.path_params["id_entri"]
    try:
        data = AddendumCreateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Isi addendum tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err

        rme = db.execute(select(EntriRME).where(EntriRME.id_entri == entri_id)).scalar_one_or_none()
        if not rme:
            return JSONResponse({"error": "Entri RME tidak ditemukan."}, status_code=404)

        kons = db.execute(
            select(Konsultasi).where(Konsultasi.id_konsultasi == rme.id_konsultasi)
        ).scalar_one()
        if kons.id_dokter != akun.id_akun:
            return JSONResponse(
                {"error": "Hanya dokter pemeriksa yang dapat menambahkan addendum RME."},
                status_code=403,
            )

        old_plan = rme.rencana_tata_laksana
        ad = Addendum(
            id_entri=rme.id_entri,
            penulis=akun.id_akun,
            waktu=datetime.utcnow(),
            nilai_sebelum=old_plan,
            nilai_sesudah=data.nilai_sesudah.strip(),
        )
        rme.rencana_tata_laksana = data.nilai_sesudah.strip()
        rme.versi += 1
        db.add(ad)
        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"entri_rme:{rme.id_entri}",
            get_client_ip(request),
            old_plan,
            data.nilai_sesudah.strip(),
        )
        db.commit()
        return JSONResponse(
            {"message": "Addendum RME berhasil dicatat (versi diperbarui).", "versi": rme.versi},
            status_code=201,
        )


async def update_rme_access(request: Request) -> JSONResponse:
    """Patient grants, approves, rejects, or revokes another doctor's read access to their RME (UC05 / FR-05.10)."""
    try:
        data = RmeAccessRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Permintaan akses RME tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien"])
        if err:
            return err

        dok = db.execute(select(Dokter).where(Dokter.id_akun == data.id_dokter)).scalar_one_or_none()
        if not dok:
            return JSONResponse({"error": "Dokter tujuan tidak ditemukan."}, status_code=404)

        akses = AksesRME(
            id_pasien=akun.id_akun,
            id_dokter=data.id_dokter,
            status=data.status,
            waktu=datetime.utcnow(),
        )
        db.add(akses)
        write_notification(
            db,
            data.id_dokter,
            "konsultasi",
            f"Pasien memperbarui izin akses riwayat RME untuk Anda menjadi: {data.status.upper()}.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "konfigurasi",
            f"akses_rme:dokter:{data.id_dokter}",
            get_client_ip(request),
            None,
            f"status={data.status}",
        )
        db.commit()
        return JSONResponse({"message": f"Izin akses RME dokter diperbarui menjadi '{data.status}'."})


async def doctor_request_rme_access(request: Request) -> JSONResponse:
    """UC05 Alternative 8a: Doctor requests read access to a patient's full RME history."""
    body = await request.json()
    id_pasien = str(body.get("id_pasien") or "").strip()
    if not id_pasien:
        return JSONResponse({"error": "ID Pasien wajib diisi."}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["dokter"])
        if err:
            return err

        pas = db.execute(select(Pasien).where(Pasien.id_akun == id_pasien)).scalar_one_or_none()
        if not pas:
            return JSONResponse({"error": "Pasien tidak ditemukan."}, status_code=404)

        akses = AksesRME(
            id_pasien=id_pasien,
            id_dokter=akun.id_akun,
            status="diminta",
            waktu=datetime.utcnow(),
        )
        db.add(akses)
        write_notification(
            db,
            id_pasien,
            "keamanan",
            f"{akun.nama} meminta izin akses riwayat RME Anda. Buka menu Riwayat & RME untuk menyetujui/menolak.",
        )
        write_audit_log(
            db,
            akun.id_akun,
            "akses",
            f"akses_rme_request:pasien:{id_pasien}",
            get_client_ip(request),
            None,
            "status=diminta",
        )
        db.commit()
        return JSONResponse({"message": "Permintaan izin akses RME dikirim ke Pasien."}, status_code=201)


async def export_rme_summary(request: Request):
    """FR-05.4 / NFR-21: Export downloadable RME clinical summary as official PDF document."""
    entri_id = request.path_params["id_entri"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "dokter", "admin"])
        if err:
            return err

        row = db.execute(
            select(EntriRME, Konsultasi, Dokter, Akun)
            .join(Konsultasi, Konsultasi.id_konsultasi == EntriRME.id_konsultasi)
            .join(Dokter, Dokter.id_akun == Konsultasi.id_dokter)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
            .where(EntriRME.id_entri == entri_id)
        ).one_or_none()
        if not row:
            return JSONResponse({"error": "Entri RME tidak ditemukan."}, status_code=404)
        rme, kons, dok, dok_akun = row

        if akun.peran == "pasien" and kons.id_pasien != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        pas_akun = db.execute(select(Akun).where(Akun.id_akun == kons.id_pasien)).scalar_one()
        pas = db.execute(select(Pasien).where(Pasien.id_akun == kons.id_pasien)).scalar_one_or_none()
        med = db.execute(select(Media).where(Media.id_konsultasi == kons.id_konsultasi)).scalars().first()
        rx = db.execute(select(Resep).where(Resep.id_konsultasi == kons.id_konsultasi)).scalar_one_or_none()
        addendums = db.execute(
            select(Addendum, Akun.nama)
            .join(Akun, Akun.id_akun == Addendum.penulis)
            .where(Addendum.id_entri == rme.id_entri)
            .order_by(Addendum.waktu.asc())
        ).all()

        lines = [
            "## Identitas Pasien & Dokter",
            f"Nama Pasien       : {pas_akun.nama} ({pas.jenis_kelamin if pas else '-'})",
            f"Alergi Tercatat   : {pas.alergi if pas else '-'}",
            f"Dokter Pemeriksa  : {dok_akun.nama} ({dok.spesialisasi})",
            f"STR / SIP Dokter  : {dok.nomor_str} / {dok.nomor_sip}",
            f"Tanggal Konsul    : {rme.waktu_dibuat.strftime('%Y-%m-%d %H:%M UTC')}  |  Versi: v{rme.versi} ({rme.status_rme.upper()})",
            "",
            "## Ringkasan Klinis (ICD-10)",
            f"Keluhan Utama     : {rme.keluhan_utama}",
            f"Anamnesis         : {rme.anamnesis}",
            f"Hasil Pengamatan  : {rme.hasil_pengamatan or '-'}",
            f"Diagnosis ICD-10  : {rme.diagnosis_icd10}",
            f"Tata Laksana      : {rme.rencana_tata_laksana}",
            "",
            "## Integritas & Tautan Klinis",
            f"Kode Resep Terkait: {rx.kode_verifikasi if rx else '-'}",
            f"Hash Media SHA-256: {med.hash if med else 'Tidak ada lampiran media'}",
        ]
        if addendums:
            lines.append("")
            lines.append("## Riwayat Addendum (Koreksi Permanen)")
            for ad, ad_nama in addendums:
                lines.append(f"[{ad.waktu.strftime('%Y-%m-%d %H:%M')}] {ad_nama}: {ad.nilai_sesudah}")

        pdf_bytes = build_pdf_bytes(
            title="RINGKASAN REKAM MEDIS ELEKTRONIK (RME)",
            subtitle="Kepatuhan Permenkes No. 24 Tahun 2022 & UU PDP No. 27 Tahun 2022",
            doc_number=f"RME-{rme.id_entri[:8].upper()}",
            lines=lines,
        )
        write_audit_log(db, akun.id_akun, "akses", f"entri_rme_pdf_export:{rme.id_entri}", get_client_ip(request))
        db.commit()

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="RME_{rme.id_entri[:8]}.pdf"'},
        )


async def export_rme_fhir(request: Request) -> JSONResponse:
    """FR-05.11: Interoperable structured HL7 FHIR R4 Bundle JSON export."""
    entri_id = request.path_params["id_entri"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["pasien", "dokter", "admin"])
        if err:
            return err

        row = db.execute(
            select(EntriRME, Konsultasi, Dokter, Akun)
            .join(Konsultasi, Konsultasi.id_konsultasi == EntriRME.id_konsultasi)
            .join(Dokter, Dokter.id_akun == Konsultasi.id_dokter)
            .join(Akun, Akun.id_akun == Dokter.id_akun)
            .where(EntriRME.id_entri == entri_id)
        ).one_or_none()
        if not row:
            return JSONResponse({"error": "Entri RME tidak ditemukan."}, status_code=404)
        rme, kons, dok, dok_akun = row
        if akun.peran == "pasien" and kons.id_pasien != akun.id_akun:
            return JSONResponse({"error": "Akses ditolak."}, status_code=403)

        pas_akun = db.execute(select(Akun).where(Akun.id_akun == kons.id_pasien)).scalar_one()
        pas = db.execute(select(Pasien).where(Pasien.id_akun == kons.id_pasien)).scalar_one_or_none()

        fhir_bundle = {
            "resourceType": "Bundle",
            "id": f"halodoc-rme-{rme.id_entri}",
            "type": "document",
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "entry": [
                {
                    "resource": {
                        "resourceType": "Patient",
                        "id": pas_akun.id_akun,
                        "name": [{"text": pas_akun.nama}],
                        "gender": "male" if (pas and pas.jenis_kelamin == "L") else "female",
                        "birthDate": pas.tanggal_lahir.isoformat() if pas else None,
                    }
                },
                {
                    "resource": {
                        "resourceType": "Practitioner",
                        "id": dok_akun.id_akun,
                        "identifier": [
                            {"system": "https://kki.go.id/str", "value": dok.nomor_str},
                            {"system": "https://dinkes.go.id/sip", "value": dok.nomor_sip},
                        ],
                        "name": [{"text": dok_akun.nama}],
                    }
                },
                {
                    "resource": {
                        "resourceType": "Encounter",
                        "id": kons.id_konsultasi,
                        "status": "finished",
                        "class": {"code": "VR", "display": f"Telemedicine ({kons.jenis})"},
                        "period": {
                            "start": kons.waktu_mulai.isoformat(),
                            "end": kons.waktu_selesai.isoformat() if kons.waktu_selesai else None,
                        },
                    }
                },
                {
                    "resource": {
                        "resourceType": "Condition",
                        "id": f"cond-{rme.id_entri}",
                        "clinicalStatus": {"coding": [{"code": "active"}]},
                        "code": {
                            "coding": [
                                {
                                    "system": "http://hl7.org/fhir/sid/icd-10",
                                    "code": rme.diagnosis_icd10,
                                }
                            ],
                            "text": rme.keluhan_utama,
                        },
                        "note": [{"text": rme.anamnesis}],
                    }
                },
                {
                    "resource": {
                        "resourceType": "CarePlan",
                        "id": f"plan-{rme.id_entri}",
                        "status": "active",
                        "intent": "plan",
                        "description": rme.rencana_tata_laksana,
                    }
                },
            ],
        }
        write_audit_log(db, akun.id_akun, "akses", f"entri_rme_fhir:{rme.id_entri}", get_client_ip(request))
        db.commit()
        return JSONResponse(
            fhir_bundle,
            headers={"Content-Disposition": f'attachment; filename="RME_FHIR_{rme.id_entri[:8]}.json"'},
        )


routes = [
    Route("/api/rme", list_rme, methods=["GET"]),
    Route("/api/rme/{id_entri}/addendum", add_addendum, methods=["POST"]),
    Route("/api/rme/access", update_rme_access, methods=["POST"]),
    Route("/api/rme/request-access", doctor_request_rme_access, methods=["POST"]),
    Route("/api/rme/{id_entri}/export", export_rme_summary, methods=["GET"]),
    Route("/api/rme/{id_entri}/fhir", export_rme_fhir, methods=["GET"]),
]
