"""Link kursus SCELE per mata kuliah (disimpan per akun SSO).

Tidak ada berkas yang diunduh: halaman ini hanya mengarahkan pengguna ke
halaman kursus SCELE agar materi terbaru selalu dilihat langsung di sana.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.materi import MateriItem
from backend.models.scele_link import SceleLink
from backend.schemas.materi import (
    SceleLinkIn,
    SceleLinkList,
    SceleLinkOut,
    SceleLinkSuggestion,
)


class SceleLinkError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def course_url(base_url: str, course_id: int) -> str:
    return f"{base_url.rstrip('/')}/course/view.php?id={course_id}"


def _key(matkul: str) -> str:
    return " ".join(matkul.split()).casefold()


def list_links(session: Session, username: str, base_url: str) -> SceleLinkList:
    links = list(
        session.scalars(
            select(SceleLink)
            .where(SceleLink.username == username)
            .order_by(SceleLink.matkul, SceleLink.id)
        ).all()
    )
    saved = {_key(link.matkul) for link in links}

    # Course yang sudah pernah di-sync jadi saran link siap simpan.
    synced = session.execute(
        select(MateriItem.matkul, MateriItem.course_id)
        .where(MateriItem.username == username)
        .distinct()
        .order_by(MateriItem.matkul)
    ).all()
    suggestions: list[SceleLinkSuggestion] = []
    seen: set[str] = set()
    for matkul, course_id in synced:
        key = _key(matkul)
        if key in saved or key in seen:
            continue
        seen.add(key)
        suggestions.append(
            SceleLinkSuggestion(matkul=matkul, url=course_url(base_url, course_id))
        )

    return SceleLinkList(
        links=[SceleLinkOut.from_link(link) for link in links],
        suggestions=suggestions,
    )


def _owned(session: Session, username: str, link_id: int) -> SceleLink:
    link = session.get(SceleLink, link_id)
    if link is None or link.username != username:
        raise SceleLinkError(404, "link_not_found", "Link SCELE tidak ditemukan.")
    return link


def _ensure_unique(
    session: Session, username: str, matkul: str, *, exclude: int | None = None
) -> None:
    key = _key(matkul)
    for link in session.scalars(
        select(SceleLink).where(SceleLink.username == username)
    ).all():
        if link.id != exclude and _key(link.matkul) == key:
            raise SceleLinkError(
                409,
                "link_exists",
                f"Link untuk {link.matkul} sudah ada. Edit link yang ada.",
            )


def create_link(session: Session, username: str, payload: SceleLinkIn) -> SceleLinkOut:
    _ensure_unique(session, username, payload.matkul)
    now = datetime.now(timezone.utc)
    link = SceleLink(
        username=username,
        matkul=payload.matkul,
        url=payload.url,
        created_at=now,
        updated_at=now,
    )
    session.add(link)
    session.commit()
    session.refresh(link)
    return SceleLinkOut.from_link(link)


def update_link(
    session: Session, username: str, link_id: int, payload: SceleLinkIn
) -> SceleLinkOut:
    link = _owned(session, username, link_id)
    _ensure_unique(session, username, payload.matkul, exclude=link.id)
    link.matkul = payload.matkul
    link.url = payload.url
    link.updated_at = datetime.now(timezone.utc)
    session.commit()
    session.refresh(link)
    return SceleLinkOut.from_link(link)


def delete_link(session: Session, username: str, link_id: int) -> None:
    link = _owned(session, username, link_id)
    session.delete(link)
    session.commit()
