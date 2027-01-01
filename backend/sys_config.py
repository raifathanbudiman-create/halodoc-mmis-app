"""Admin-configurable operational parameters (FR-12.4, NFR-61)."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import KonfigurasiSistem

DEFAULT_SYSTEM_CONFIG: list[tuple[str, str, str]] = [
    ("durasi_konsultasi_menit", "30", "Durasi standar paket konsultasi (menit)"),
    ("batas_tindak_lanjut_hari", "7", "Masa pertanyaan lanjutan setelah konsultasi ditutup (hari)"),
    ("maks_upload_mb", "20", "Batas maksimum unggahan dokumen PDF/media (MB)"),
    ("retensi_rme_tahun", "25", "Periode retensi minimum Rekam Medis Elektronik (tahun, Permenkes 24/2022)"),
    ("masa_berlaku_resep_hari", "30", "Masa berlaku standar resep elektronik (hari)"),
    (
        "obat_terlarang_telemedisin",
        json.dumps(
            [
                "Alprazolam",
                "Diazepam",
                "Morfin",
                "Kodein",
                "Fentanil",
                "Lorazepam",
                "Tramadol",
                "Metadon",
                "Klonazepam",
            ]
        ),
        "Daftar zat/golongan narkotika & psikotropika yang dilarang pada resep telemedisin (FR-06.4)",
    ),
]


def ensure_default_config(db: Session) -> None:
    """Ensure all default operational parameters exist in `konfigurasi_sistem`."""
    changed = False
    for key, val, desc in DEFAULT_SYSTEM_CONFIG:
        existing = db.execute(
            select(KonfigurasiSistem).where(KonfigurasiSistem.kunci == key)
        ).scalar_one_or_none()
        if not existing:
            db.add(
                KonfigurasiSistem(
                    kunci=key,
                    nilai=val,
                    deskripsi=desc,
                    waktu_diperbarui=datetime.utcnow(),
                )
            )
            changed = True
    if changed:
        db.commit()


def get_config_map(db: Session) -> dict[str, Any]:
    rows = db.execute(select(KonfigurasiSistem)).scalars().all()
    if not rows:
        ensure_default_config(db)
        rows = db.execute(select(KonfigurasiSistem)).scalars().all()
    out: dict[str, Any] = {}
    for r in rows:
        if r.kunci == "obat_terlarang_telemedisin":
            try:
                out[r.kunci] = json.loads(r.nilai)
            except Exception:
                out[r.kunci] = []
        elif r.nilai.isdigit():
            out[r.kunci] = int(r.nilai)
        else:
            out[r.kunci] = r.nilai
    return out


def get_prohibited_drugs(db: Session) -> list[str]:
    cfg = get_config_map(db)
    drugs = cfg.get("obat_terlarang_telemedisin")
    if isinstance(drugs, list):
        return [str(d).strip() for d in drugs if str(d).strip()]
    return ["Alprazolam", "Diazepam", "Morfin", "Kodein", "Fentanil", "Lorazepam", "Tramadol"]
