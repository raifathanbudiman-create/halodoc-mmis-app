"""Health Articles CRUD, Cover Image Upload <= 2 MB (FR-10.1/IO-09), & Editorial Review Workflow (UC10/UC11)."""
from __future__ import annotations

import mimetypes
import uuid
from datetime import date
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import desc, select
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from backend.config import UPLOAD_DIR
from backend.database import get_db
from backend.models import Akun, Artikel
from backend.pdf_utils import scan_malware_bytes
from backend.schemas import ArticleCreateRequest, ArticleReviewRequest
from backend.security import get_client_ip, require_auth, write_audit_log, write_notification

ALLOWED_COVER_MIME = {"image/jpeg": ".jpg", "image/png": ".png"}
MAX_COVER_BYTES = 2 * 1024 * 1024  # 2 MB per FR-10.1 / IO-09


async def list_articles(request: Request) -> JSONResponse:
    q = (request.query_params.get("q") or "").strip().lower()
    cat = (request.query_params.get("category") or "Semua").strip()
    include_drafts = request.query_params.get("all", "false").lower() == "true"

    with get_db() as db:
        akun, err = require_auth(request, db)
        if err:
            return err

        stmt = (
            select(Artikel, Akun.nama)
            .join(Akun, Akun.id_akun == Artikel.id_penulis)
            .order_by(desc(Artikel.tanggal_terbit), desc(Artikel.versi))
        )
        if not (include_drafts and akun.peran in ("admin", "dokter")):
            stmt = stmt.where(Artikel.status == "terbit")

        rows = db.execute(stmt).all()
        out = []
        for art, author_name in rows:
            if cat != "Semua" and art.kategori != cat:
                continue
            if q and q not in art.judul.lower() and q not in art.isi.lower():
                continue
            paragraphs = [p.strip() for p in art.isi.split("\n\n") if p.strip()]
            summary = paragraphs[0][:160] + ("..." if len(paragraphs[0]) > 160 else "") if paragraphs else ""
            has_cover = bool(art.gambar_utama and Path(art.gambar_utama).exists())
            out.append(
                {
                    "id": art.id_artikel,
                    "title": art.judul,
                    "category": art.kategori,
                    "author": author_name,
                    "reviewer": "Tim Medis & Admin Klinis Halodoc",
                    "publishedAt": art.tanggal_terbit.isoformat() if art.tanggal_terbit else None,
                    "readMinutes": max(2, len(art.isi.split()) // 40),
                    "altText": art.teks_alternatif,
                    "imageUrl": f"/api/articles/{art.id_artikel}/cover" if has_cover else None,
                    "status": art.status,
                    "versi": art.versi,
                    "summary": summary,
                    "content": paragraphs,
                }
            )
        return JSONResponse({"articles": out})


async def create_article(request: Request) -> JSONResponse:
    try:
        data = ArticleCreateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data artikel tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin", "dokter"])
        if err:
            return err

        # UC11: Doctors start at draf/ditinjau; Admin may publish directly or save draf/ditinjau
        status = data.status
        if akun.peran == "dokter" and status == "terbit":
            status = "ditinjau"

        art = Artikel(
            id_penulis=akun.id_akun,
            judul=data.judul.strip(),
            kategori=data.kategori.strip(),
            isi=data.isi.strip(),
            teks_alternatif=data.teks_alternatif.strip(),
            status=status,
            versi=1,
            tanggal_terbit=date.today() if status == "terbit" else None,
        )
        db.add(art)
        db.flush()
        write_audit_log(
            db, akun.id_akun, "ubah", f"artikel:{art.id_artikel}", get_client_ip(request), None, f"{art.judul} (status={status})"
        )
        db.commit()
        return JSONResponse(
            {
                "message": (
                    "Artikel dikirim ke antrean peninjauan Admin Klinis (UC11)."
                    if status == "ditinjau"
                    else f"Artikel kesehatan disimpan dengan status '{status}'."
                ),
                "id_artikel": art.id_artikel,
                "status": status,
            },
            status_code=201,
        )


async def upload_article_cover(request: Request) -> JSONResponse:
    """FR-10.1 / IO-09: Upload article cover image (JPEG or PNG, max 2 MB)."""
    art_id = request.path_params["id_artikel"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin", "dokter"])
        if err:
            return err
        art = db.execute(select(Artikel).where(Artikel.id_artikel == art_id)).scalar_one_or_none()
        if not art:
            return JSONResponse({"error": "Artikel tidak ditemukan."}, status_code=404)

        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            return JSONResponse({"error": "File gambar utama wajib dipilih."}, status_code=400)

        content = await upload.read()
        if len(content) > MAX_COVER_BYTES:
            return JSONResponse({"error": "Ukuran gambar artikel maksimal 2 MB (FR-10.1)."}, status_code=400)

        clean, mal_msg = scan_malware_bytes(content)
        if not clean:
            return JSONResponse({"error": mal_msg}, status_code=400)

        mime = (upload.content_type or "image/jpeg").lower()
        if mime not in ALLOWED_COVER_MIME:
            return JSONResponse({"error": "Gambar utama artikel harus berformat JPEG atau PNG (FR-10.1)."}, status_code=400)

        ext = ALLOWED_COVER_MIME[mime]
        cover_dir = UPLOAD_DIR / "articles"
        cover_dir.mkdir(parents=True, exist_ok=True)
        dest = cover_dir / f"{art.id_artikel}_{uuid.uuid4().hex[:6]}{ext}"
        dest.write_bytes(content)
        art.gambar_utama = str(dest)
        art.versi += 1
        write_audit_log(db, akun.id_akun, "ubah", f"artikel_cover:{art.id_artikel}", get_client_ip(request), None, dest.name)
        db.commit()
        return JSONResponse(
            {"message": "Gambar utama artikel berhasil diunggah.", "imageUrl": f"/api/articles/{art.id_artikel}/cover"},
            status_code=201,
        )


async def get_article_cover(request: Request):
    art_id = request.path_params["id_artikel"]
    with get_db() as db:
        art = db.execute(select(Artikel).where(Artikel.id_artikel == art_id)).scalar_one_or_none()
        if not art or not art.gambar_utama:
            return JSONResponse({"error": "Gambar artikel tidak ditemukan."}, status_code=404)
        p = Path(art.gambar_utama)
        if not p.exists():
            return JSONResponse({"error": "File gambar tidak tersedia."}, status_code=404)
        mime, _ = mimetypes.guess_type(str(p))
        return FileResponse(p, media_type=mime or "image/jpeg")


async def review_article_workflow(request: Request) -> JSONResponse:
    """UC11 / Statechart Artikel: draf -> ditinjau -> terbit -> ditarik (or ditinjau -> draf on reject)."""
    art_id = request.path_params["id_artikel"]
    try:
        data = ArticleReviewRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Aksi alur editorial tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin", "dokter"])
        if err:
            return err

        art = db.execute(select(Artikel).where(Artikel.id_artikel == art_id)).scalar_one_or_none()
        if not art:
            return JSONResponse({"error": "Artikel tidak ditemukan."}, status_code=404)

        old_status = art.status
        if data.action == "submit":
            if old_status != "draf":
                return JSONResponse({"error": "Hanya artikel berstatus 'draf' yang dapat diajukan untuk ditinjau."}, status_code=409)
            art.status = "ditinjau"
            msg = "Artikel diajukan untuk peninjauan medis oleh Admin Klinis."
        elif data.action in ("approve", "reject", "withdraw"):
            if akun.peran != "admin":
                return JSONResponse({"error": "Hanya Admin / Admin Klinis yang dapat menyetujui, menolak, atau menarik artikel."}, status_code=403)
            if data.action == "approve":
                art.status = "terbit"
                art.tanggal_terbit = date.today()
                art.versi += 1
                msg = "Artikel disetujui secara medis dan resmi diterbitkan."
                write_notification(db, art.id_penulis, "artikel", f"Artikel '{art.judul[:70]}' telah disetujui dan diterbitkan.")
            elif data.action == "reject":
                art.status = "draf"
                art.versi += 1
                note = (data.catatan_revisi or "Perlu revisi medis sebelum diterbitkan.").strip()
                msg = f"Artikel dikembalikan ke draf dengan catatan revisi: {note}"
                write_notification(db, art.id_penulis, "artikel", f"Revisi artikel '{art.judul[:60]}': {note[:70]}")
            else:
                art.status = "ditarik"
                art.versi += 1
                msg = "Artikel berhasil ditarik dari publikasi pasien."
        else:
            return JSONResponse({"error": "Aksi tidak dikenali."}, status_code=400)

        write_audit_log(
            db,
            akun.id_akun,
            "ubah",
            f"artikel_workflow:{art.id_artikel}",
            get_client_ip(request),
            f"status={old_status}",
            f"status={art.status} action={data.action}",
        )
        db.commit()
        return JSONResponse({"message": msg, "status": art.status, "versi": art.versi})


async def update_article(request: Request) -> JSONResponse:
    art_id = request.path_params["id_artikel"]
    try:
        data = ArticleCreateRequest(**(await request.json()))
    except (ValueError, ValidationError) as exc:
        return JSONResponse({"error": "Data artikel tidak valid.", "details": str(exc)}, status_code=400)

    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin", "dokter"])
        if err:
            return err

        art = db.execute(select(Artikel).where(Artikel.id_artikel == art_id)).scalar_one_or_none()
        if not art:
            return JSONResponse({"error": "Artikel tidak ditemukan."}, status_code=404)

        art.judul = data.judul.strip()
        art.kategori = data.kategori.strip()
        art.isi = data.isi.strip()
        art.teks_alternatif = data.teks_alternatif.strip()
        if akun.peran == "admin" or data.status in ("draf", "ditinjau"):
            art.status = data.status
        art.versi += 1
        if art.status == "terbit" and not art.tanggal_terbit:
            art.tanggal_terbit = date.today()
        write_audit_log(
            db, akun.id_akun, "ubah", f"artikel:{art.id_artikel}", get_client_ip(request), None, f"versi={art.versi}"
        )
        db.commit()
        return JSONResponse({"message": "Artikel diperbarui.", "versi": art.versi, "status": art.status})


async def delete_article(request: Request) -> JSONResponse:
    art_id = request.path_params["id_artikel"]
    with get_db() as db:
        akun, err = require_auth(request, db, allowed_roles=["admin"])
        if err:
            return err

        art = db.execute(select(Artikel).where(Artikel.id_artikel == art_id)).scalar_one_or_none()
        if not art:
            return JSONResponse({"error": "Artikel tidak ditemukan."}, status_code=404)
        db.delete(art)
        write_audit_log(db, akun.id_akun, "hapus", f"artikel:{art_id}", get_client_ip(request), art.judul, None)
        db.commit()
        return JSONResponse({"message": "Artikel dihapus."})


routes = [
    Route("/api/articles", list_articles, methods=["GET"]),
    Route("/api/articles", create_article, methods=["POST"]),
    Route("/api/articles/{id_artikel}", update_article, methods=["PUT"]),
    Route("/api/articles/{id_artikel}", delete_article, methods=["DELETE"]),
    Route("/api/articles/{id_artikel}/cover", upload_article_cover, methods=["POST"]),
    Route("/api/articles/{id_artikel}/cover", get_article_cover, methods=["GET"]),
    Route("/api/articles/{id_artikel}/workflow", review_article_workflow, methods=["POST"]),
]
