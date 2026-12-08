"""Logika penyimpanan Materi Dosen / Asdos per akun SSO."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.catatan import CatatanMatkul
from backend.models.materi import MateriItem
from backend.models.source import SourceItem
from backend.schemas.materi import MateriImportFailure, MateriOut
from backend.schemas.source import MAX_CONTENT, SourceCreate
from backend.services import source as source_svc
from backend.services.catatan import CatatanError, create_matkul, ensure_defaults
from backend.services.extract import type_from_filename
from backend.services.scele_materi import Download, DownloadRequest, SceleMateriResult


def list_materi(
    session: Session,
    username: str,
    *,
    matkul: str | None = None,
) -> list[MateriOut]:
    query = select(MateriItem).where(MateriItem.username == username)
    if matkul:
        query = query.where(MateriItem.matkul == matkul)
    query = query.order_by(
        MateriItem.matkul,
        MateriItem.section_order,
        MateriItem.position,
        MateriItem.id,
    )
    items = list(session.execute(query).scalars())
    _drop_missing_sources(session, username, items)
    return [MateriOut.from_item(item) for item in items]


def _drop_missing_sources(
    session: Session, username: str, items: list[MateriItem]
) -> None:
    """Lepas tautan ke source yang sudah dihapus pengguna dari Source."""

    linked = {item.source_id for item in items if item.source_id is not None}
    if not linked:
        return
    alive = set(
        session.scalars(
            select(SourceItem.id).where(
                SourceItem.username == username, SourceItem.id.in_(linked)
            )
        ).all()
    )
    stale = [item for item in items if item.source_id is not None and item.source_id not in alive]
    if stale:
        for item in stale:
            item.source_id = None
        session.commit()


def last_synced(items: list[MateriOut]) -> datetime | None:
    return max((item.last_synced_at for item in items), default=None)


def set_done(
    session: Session,
    username: str,
    item_id: int,
    done: bool,
) -> MateriOut | None:
    item = session.get(MateriItem, item_id)
    if item is None or item.username != username:
        return None
    item.done = done
    session.commit()
    session.refresh(item)
    return MateriOut.from_item(item)


@dataclass(frozen=True)
class MateriSyncOutcome:
    items: list[MateriOut]
    created: int
    updated: int
    removed: int


def sync_materi(
    session: Session,
    username: str,
    result: SceleMateriResult,
    *,
    now: datetime | None = None,
) -> MateriSyncOutcome:
    """Cerminkan materi SCELE ke tabel milik user.

    Materi baru ditambah, yang sudah ada diperbarui (penanda ``done`` tetap),
    dan materi yang hilang dari course yang berhasil dibaca ikut dihapus.
    Course yang gagal dibaca atau sudah tidak berjalan dibiarkan apa adanya.
    """

    synced_at = now or datetime.now(timezone.utc)
    existing = session.execute(
        select(MateriItem).where(MateriItem.username == username)
    ).scalars().all()
    index = {item.external_id: item for item in existing}

    created = 0
    updated = 0
    seen: set[str] = set()
    for materi in result.items:
        if materi.external_id in seen:
            continue
        seen.add(materi.external_id)
        fields = dict(
            course_id=materi.course_id,
            matkul=materi.matkul,
            section=materi.section[:160],
            section_order=materi.section_order,
            position=materi.position,
            title=materi.title[:200],
            kind=materi.kind,
            role=materi.role,
            module=materi.module[:32],
            file_type=materi.file_type,
            folder=materi.folder,
            url=materi.url[:1000],
            last_synced_at=synced_at,
        )
        item = index.get(materi.external_id)
        if item is None:
            session.add(
                MateriItem(
                    username=username,
                    external_id=materi.external_id,
                    done=False,
                    created_at=synced_at,
                    **fields,
                )
            )
            created += 1
        else:
            for key, value in fields.items():
                setattr(item, key, value)
            updated += 1

    removed = 0
    for item in existing:
        if item.course_id in result.synced_course_ids and item.external_id not in seen:
            session.delete(item)
            removed += 1

    session.commit()
    return MateriSyncOutcome(
        items=list_materi(session, username),
        created=created,
        updated=updated,
        removed=removed,
    )


# ---------------------------------------------------------------------------
# Simpan materi ke Source (sub SCELE)
# ---------------------------------------------------------------------------

IMPORTABLE_FILE_TYPES = {"PDF", "DOCX", "PPT", "ZIP", "TEKS"}

# Nama matkul SCELE → kode matkul bawaan Catatan/Source.
_MATKUL_ALIASES: dict[str, tuple[str, ...]] = {
    "kalkulus1": ("KALKULUS 1", "KALKULUS I"),
    "psd": ("PSD", "PENGANTAR SISTEM DIGITAL"),
    "ddp1": ("DDP 1", "DASAR DASAR PEMROGRAMAN 1", "DASAR DASAR PEMROGRAMAN I"),
    "matdis1": ("MATDIS 1", "MATEMATIKA DISKRIT 1", "MATEMATIKA DISKRIT I"),
    "aljabar": ("ALJABAR LINEAR", "ALJABAR LINIER"),
    "fisika": ("FISIKA DASAR", "FISIKA DASAR 1", "FISIKA DASAR I"),
}


def _norm(name: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9 ]+", " ", name.upper()).split())


def get_owned_materi(
    session: Session, username: str, ids: list[int]
) -> list[MateriItem]:
    wanted = list(dict.fromkeys(ids))
    rows = session.scalars(
        select(MateriItem).where(
            MateriItem.username == username, MateriItem.id.in_(wanted)
        )
    ).all()
    by_id = {row.id: row for row in rows}
    return [by_id[i] for i in wanted if i in by_id]


def importable(item: MateriItem) -> bool:
    if item.module == "page":
        return True
    if item.module not in {"resource", "folder"}:
        return False
    return item.file_type is None or item.file_type in IMPORTABLE_FILE_TYPES


def download_requests(items: list[MateriItem]) -> list[DownloadRequest]:
    return [
        DownloadRequest(key=item.id, module=item.module, url=item.url, title=item.title)
        for item in items
    ]


def _matkul_for(session: Session, username: str, scele_name: str) -> CatatanMatkul:
    ensure_defaults(session, username)
    owned = list(
        session.scalars(
            select(CatatanMatkul).where(CatatanMatkul.username == username)
        ).all()
    )
    target = _norm(scele_name)
    for matkul in owned:
        if _norm(matkul.name) == target:
            return matkul
    for code, aliases in _MATKUL_ALIASES.items():
        if target in {_norm(alias) for alias in aliases}:
            for matkul in owned:
                if matkul.code == code:
                    return matkul
    return create_matkul(session, username, scele_name[:60])


def import_downloads(
    session: Session,
    username: str,
    items: list[MateriItem],
    downloads: list[Download],
) -> tuple[list[MateriOut], list[MateriImportFailure]]:
    """Buat source (origin ``scele``) dari hasil unduhan SCELE."""

    by_key = {download.key: download for download in downloads}
    imported: list[MateriOut] = []
    failed: list[MateriImportFailure] = []

    for item in items:
        download = by_key.get(item.id)
        created_id: int | None = None
        try:
            if download is None or download.error:
                raise CatatanError(
                    502,
                    "download_failed",
                    download.error if download else "Berkas tidak diunduh.",
                )
            matkul = _matkul_for(session, username, item.matkul)
            title = " ".join(item.title.split())[:120] or "Materi SCELE"
            if download.text is not None:
                created = source_svc.create_source(
                    session,
                    username,
                    SourceCreate(
                        title=title,
                        matkul_id=matkul.id,
                        type="TEKS",
                        content=download.text[:MAX_CONTENT],
                    ),
                )
            else:
                filename = download.filename or item.title
                file_type = type_from_filename(filename)
                if file_type not in IMPORTABLE_FILE_TYPES:
                    raise CatatanError(
                        422,
                        "unsupported",
                        "Tipe berkas belum didukung Source (hanya PDF, DOCX, PPT, ZIP, TEKS).",
                    )
                created = source_svc.create_source(
                    session,
                    username,
                    SourceCreate(title=title, matkul_id=matkul.id, type=file_type),
                )
                created_id = created.id
                source_svc.attach_file(
                    session,
                    username,
                    created.id,
                    filename=filename,
                    mime=download.mime or "application/octet-stream",
                    data=download.data or b"",
                )
            source = session.get(SourceItem, created.id)
            if source is not None:
                source.origin = "scele"
            item.source_id = created.id
            session.commit()
            imported.append(MateriOut.from_item(item))
        except CatatanError as exc:
            session.rollback()
            if created_id is not None:
                # Jangan tinggalkan source kosong bila berkasnya gagal disimpan.
                leftover = session.get(SourceItem, created_id)
                if leftover is not None:
                    session.delete(leftover)
                    session.commit()
            failed.append(
                MateriImportFailure(id=item.id, title=item.title, message=exc.message)
            )

    return imported, failed


def mock_downloads(items: list[MateriItem]) -> list[Download]:
    """Unduhan contoh (mode mock): isi teks singkat, tanpa menghubungi SCELE."""

    return [
        Download(
            key=item.id,
            text=f"{item.title}\n\nMateri contoh dari {item.matkul} ({item.section}).",
        )
        for item in items
    ]
