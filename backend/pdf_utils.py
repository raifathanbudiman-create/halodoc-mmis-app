"""Zero-dependency valid PDF generator & media/malware validator (NFR-21, FR-03.9, SEC-07, Algo-001)."""
from __future__ import annotations

import textwrap
from datetime import datetime

# Standard EICAR antivirus test signature (used in SEC-07 malware scanner verification)
EICAR_SIGNATURE = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"


def scan_malware_bytes(content: bytes) -> tuple[bool, str]:
    """Scan uploaded file bytes for standard malware test signatures & empty payload."""
    if not content:
        return False, "Berkas kosong tidak dapat diunggah."
    if EICAR_SIGNATURE in content:
        return False, "Berkas terdeteksi mengandung tanda tangan malware (EICAR) dan ditolak demi keamanan."
    # Check executable / script payload disguised as clinical media
    if content.startswith(b"MZ\x90\x00") or content.startswith(b"\x7fELF"):
        return False, "Berkas biner executable dilarang diunggah ke layanan medis."
    return True, "clean"


def validate_pdf_bytes(content: bytes) -> tuple[bool, str]:
    ok, msg = scan_malware_bytes(content)
    if not ok:
        return False, msg
    if not content.lstrip().startswith(b"%PDF-"):
        return False, "Berkas bukan dokumen PDF yang valid (header %PDF- tidak ditemukan)."
    return True, "valid"


def _pdf_escape(text: str) -> str:
    clean = (
        str(text or "")
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )
    # Strip non-latin-1 characters safely
    return clean.encode("latin-1", errors="replace").decode("latin-1")


def build_pdf_bytes(
    title: str,
    subtitle: str,
    lines: list[str],
    doc_number: str = "",
) -> bytes:
    """Build a valid multi-line single/multi-page PDF (PDF 1.4) with publisher identity & timestamp (NFR-21)."""
    wrapped: list[tuple[str, int, bool]] = []
    wrapped.append(("HALODOC MMIS — MULTIMEDIA INFORMATION SYSTEM", 9, True))
    wrapped.append((title, 15, True))
    if subtitle:
        wrapped.append((subtitle, 10, False))
    meta_line = f"No. Dokumen: {doc_number or '-'}   |   Diterbitkan: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}"
    wrapped.append((meta_line, 9, False))
    wrapped.append(("-" * 88, 9, False))

    for raw in lines:
        if not raw:
            wrapped.append(("", 9, False))
            continue
        is_hdr = raw.startswith("## ")
        txt = raw[3:] if is_hdr else raw
        width = 76 if is_hdr else 86
        parts = textwrap.wrap(txt, width=width) or [""]
        for p in parts:
            wrapped.append((p, 11 if is_hdr else 10, is_hdr))

    wrapped.append(("-" * 88, 9, False))
    wrapped.append(("Dokumen sah dihasilkan otomatis oleh Halodoc MMIS (UU PDP No. 27/2022 & Permenkes 24/2022).", 8, False))

    # Paginate (~42 lines per page)
    pages: list[list[tuple[str, int, bool]]] = []
    chunk: list[tuple[str, int, bool]] = []
    y_cursor = 760
    for item in wrapped:
        step = 18 if item[1] >= 14 else (16 if item[2] else 14)
        if y_cursor - step < 50:
            pages.append(chunk)
            chunk = []
            y_cursor = 760
        chunk.append(item)
        y_cursor -= step
    if chunk:
        pages.append(chunk)

    # Assemble PDF objects:
    # 1: Catalog, 2: Pages, 3: Font Regular, 4: Font Bold, then per page: Page obj & Content obj
    objs: list[bytes] = []
    page_obj_ids = []
    next_id = 5
    page_objs_data: list[tuple[int, int, bytes]] = []

    for page_lines in pages:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        ops = []
        y = 755
        for text, size, bold in page_lines:
            font = "/F2" if bold else "/F1"
            step = 19 if size >= 14 else (16 if bold else 14)
            if text:
                ops.append(f"BT {font} {size} Tf 45 {y} Td ({_pdf_escape(text)}) Tj ET")
            y -= step
        stream = "\n".join(ops).encode("latin-1", errors="replace")
        page_objs_data.append((page_id, content_id, stream))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objs.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n")
    objs.append(f"2 0 obj << /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >> endobj\n".encode())
    objs.append(b"3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n")
    objs.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n")

    for pid, cid, stream in page_objs_data:
        objs.append(
            f"{pid} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {cid} 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >> endobj\n".encode()
        )
        objs.append(
            f"{cid} 0 obj << /Length {len(stream)} >> stream\n".encode()
            + stream
            + b"\nendstream endobj\n"
        )

    body = b"%PDF-1.4\n"
    offsets = []
    for obj in objs:
        offsets.append(len(body))
        body += obj

    xref_pos = len(body)
    body += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        body += f"{off:010d} 00000 n \n".encode()
    body += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    return body
