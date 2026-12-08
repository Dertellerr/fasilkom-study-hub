"""Ambil teks dari berkas source (PDF, DOCX, PPTX, teks biasa).

Teks dipakai halaman baca, Tanya AI, dan pembuat soal. Ekstraksi bersifat
"sebisanya": berkas yang tidak terbaca (mis. PDF hasil scan) menghasilkan
teks kosong, dan pengguna bisa menempel isinya sendiri.
"""

from __future__ import annotations

import io
import logging
import re
import zipfile

from defusedxml import ElementTree

logger = logging.getLogger(__name__)

MAX_TEXT = 200_000
MAX_PDF_PAGES = 400
# Batas isi XML di dalam DOCX/PPTX supaya berkas zip-bomb tidak memakan memori.
MAX_XML_BYTES = 30 * 1024 * 1024

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _tidy(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:MAX_TEXT]


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    total = 0
    for page in reader.pages[:MAX_PDF_PAGES]:
        text = page.extract_text() or ""
        pages.append(text)
        total += len(text)
        if total > MAX_TEXT:
            break
    # Baris kosong di antara halaman = batas paragraf di halaman baca.
    return "\n\n".join(p.strip() for p in pages if p.strip())


def _zip_xml(data: bytes, names: list[str]) -> list[ElementTree.Element]:
    roots = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        budget = MAX_XML_BYTES
        for name in names:
            try:
                info = archive.getinfo(name)
            except KeyError:
                continue
            budget -= info.file_size
            if budget < 0:
                break
            roots.append(ElementTree.fromstring(archive.read(name)))
    return roots


def _docx(data: bytes) -> str:
    paragraphs: list[str] = []
    for root in _zip_xml(data, ["word/document.xml"]):
        for para in root.iter(f"{_W}p"):
            text = "".join(t.text or "" for t in para.iter(f"{_W}t")).strip()
            if text:
                paragraphs.append(text)
    return "\n\n".join(paragraphs)


def _pptx(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        slides = sorted(
            (n for n in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.findall(r"\d+", n)[-1]),
        )
    blocks: list[str] = []
    for root in _zip_xml(data, slides):
        lines = []
        for para in root.iter(f"{_A}p"):
            text = "".join(t.text or "" for t in para.iter(f"{_A}t")).strip()
            if text:
                lines.append(text)
        if lines:
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def extract_text(filename: str, data: bytes) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    try:
        if ext == "pdf" or data[:5] == b"%PDF-":
            return _tidy(_pdf(data))
        if ext == "docx":
            return _tidy(_docx(data))
        if ext == "pptx":
            return _tidy(_pptx(data))
        if ext in {"txt", "md", "csv"}:
            return _tidy(data.decode("utf-8", errors="replace"))
    except Exception:  # noqa: BLE001 - berkas rusak tidak boleh menggagalkan unggahan
        logger.warning("Teks dari %s gagal diekstrak.", ext or "berkas", exc_info=True)
    return ""


def type_from_filename(filename: str) -> str | None:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return {
        "pdf": "PDF",
        "doc": "DOCX",
        "docx": "DOCX",
        "ppt": "PPT",
        "pptx": "PPT",
        "zip": "ZIP",
        "rar": "ZIP",
        "txt": "TEKS",
        "md": "TEKS",
    }.get(ext)
