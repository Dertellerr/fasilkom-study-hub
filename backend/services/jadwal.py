"""Logika bisnis fitur Jadwal Kuliah.

Semua query disaring dengan ``username`` dari sesi SSO sehingga satu akun
tidak bisa membaca atau mengubah jadwal akun lain. Baris hasil sinkronisasi
SLCM memakai ``external_id`` yang stabil agar sync ulang memperbarui baris
yang sama, bukan menggandakannya.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.jadwal import ScheduleItem, ScheduleSyncState
from backend.schemas.jadwal import ScheduleCreate, ScheduleOut, ScheduleUpdate
from backend.services.slcm import SlcmScheduleItem


def _utc(value: datetime | None = None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def list_schedules(session: Session, username: str) -> list[ScheduleOut]:
    statement = (
        select(ScheduleItem)
        .where(ScheduleItem.username == username)
        .order_by(
            ScheduleItem.day_of_week.asc(),
            ScheduleItem.start_time.asc(),
            ScheduleItem.id.asc(),
        )
    )
    items = session.execute(statement).scalars().all()
    return [ScheduleOut.from_model(item) for item in items]


def get_sync_state(
    session: Session,
    username: str,
) -> ScheduleSyncState | None:
    return session.execute(
        select(ScheduleSyncState).where(
            ScheduleSyncState.username == username
        )
    ).scalar_one_or_none()


def last_synced_at(session: Session, username: str) -> datetime | None:
    state = get_sync_state(session, username)
    if state is None:
        return None
    return _utc(state.last_synced_at)


def current_term(session: Session, username: str) -> str | None:
    state = get_sync_state(session, username)
    if state is not None and state.term:
        return state.term

    schedule = session.execute(
        select(ScheduleItem)
        .where(
            ScheduleItem.username == username,
            ScheduleItem.term.is_not(None),
        )
        .order_by(ScheduleItem.updated_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return schedule.term if schedule is not None else None


def create_schedule(
    session: Session,
    username: str,
    payload: ScheduleCreate,
    *,
    today: date | None = None,
) -> ScheduleOut:
    scheduled_date = payload.scheduled_date
    if scheduled_date is None:
        # Klien lama tidak mengirim tanggal kejadian; pakai minggu berjalan
        # (sesuai gym_timezone dari router) alih-alih menolak request.
        reference = today or date.today()
        monday = reference - timedelta(days=reference.isoweekday() - 1)
        scheduled_date = monday + timedelta(days=payload.day_of_week - 1)

    item = ScheduleItem(
        username=username,
        course_code=payload.course_code,
        course_name=payload.course_name,
        class_name=payload.class_name,
        day_of_week=payload.day_of_week,
        scheduled_date=scheduled_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        room=payload.room,
        lecturer=payload.lecturer,
        term=payload.term,
        source="manual",
        external_id=None,
        last_synced_at=None,
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return ScheduleOut.from_model(item)


def update_schedule(
    session: Session,
    username: str,
    schedule_id: int,
    payload: ScheduleUpdate,
) -> ScheduleOut | None:
    item = session.execute(
        select(ScheduleItem).where(
            ScheduleItem.id == schedule_id,
            ScheduleItem.username == username,
        )
    ).scalar_one_or_none()
    if item is None:
        return None

    changes = payload.model_dump(exclude_unset=True)
    new_start = changes.get("start_time", item.start_time)
    new_end = changes.get("end_time", item.end_time)
    if new_end <= new_start:
        raise ValueError("Jam selesai harus setelah jam mulai.")

    for field, value in changes.items():
        setattr(item, field, value)

    # Jadwal manual spesifik tetap berada pada minggu yang sama bila
    # harinya diubah: geser tanggalnya di dalam minggu tersebut.
    # Baris berulang (scheduled_date NULL) tidak berubah.
    if item.scheduled_date is not None and "day_of_week" in changes:
        monday = item.scheduled_date - timedelta(
            days=item.scheduled_date.isoweekday() - 1
        )
        item.scheduled_date = monday + timedelta(days=int(item.day_of_week) - 1)

    session.commit()
    session.refresh(item)
    return ScheduleOut.from_model(item)


def delete_schedule(session: Session, username: str, schedule_id: int) -> bool:
    item = session.execute(
        select(ScheduleItem).where(
            ScheduleItem.id == schedule_id,
            ScheduleItem.username == username,
        )
    ).scalar_one_or_none()
    if item is None:
        return False

    session.delete(item)
    session.commit()
    return True


@dataclass(frozen=True)
class ScheduleSyncOutcome:
    schedules: list[ScheduleOut]
    created: int
    updated: int
    deleted: int
    last_synced_at: datetime
    term: str | None = None


def sync_slcm_schedules(
    session: Session,
    username: str,
    items: Iterable[SlcmScheduleItem],
    *,
    term: str | None = None,
    now: datetime | None = None,
) -> ScheduleSyncOutcome:
    """Upsert jadwal SLCM dan buang baris SLCM yang sudah tidak ada.

    Baris ``manual`` tidak pernah disentuh. Baris SLCM yang hilang dari
    balasan terbaru dihapus agar jadwal benar-benar mencerminkan SLCM (mis.
    kelas yang sudah di-drop). Bila sync gagal, router tidak memanggil fungsi
    ini sehingga data lama tetap utuh.
    """

    synced_at = _utc(now)

    existing = session.execute(
        select(ScheduleItem).where(
            ScheduleItem.username == username,
            ScheduleItem.source == "slcm",
        )
    ).scalars().all()
    index = {
        item.external_id: item
        for item in existing
        if item.external_id is not None
    }

    created = 0
    updated = 0
    seen: set[str] = set()

    for source in items:
        if source.external_id in seen:
            continue
        seen.add(source.external_id)

        item = index.get(source.external_id)
        if item is None:
            item = ScheduleItem(
                username=username,
                course_code=source.course_code,
                course_name=source.course_name,
                class_name=source.class_name,
                day_of_week=source.day_of_week,
                scheduled_date=None,
                start_time=source.start_time,
                end_time=source.end_time,
                room=source.room,
                lecturer=source.lecturer,
                term=source.term or term,
                source="slcm",
                external_id=source.external_id,
                last_synced_at=synced_at,
            )
            session.add(item)
            index[source.external_id] = item
            created += 1
            continue

        item.course_code = source.course_code
        item.course_name = source.course_name
        item.class_name = source.class_name
        item.day_of_week = source.day_of_week
        item.scheduled_date = None
        item.start_time = source.start_time
        item.end_time = source.end_time
        item.room = source.room
        item.lecturer = source.lecturer
        item.term = source.term or term
        item.last_synced_at = synced_at
        updated += 1

    deleted = 0
    for external_id, item in index.items():
        if external_id in seen:
            continue
        session.delete(item)
        deleted += 1

    state = session.execute(
        select(ScheduleSyncState).where(
            ScheduleSyncState.username == username
        )
    ).scalar_one_or_none()
    if state is None:
        state = ScheduleSyncState(
            username=username,
            term=term,
            last_synced_at=synced_at,
        )
        session.add(state)
    else:
        if term:
            state.term = term
        state.last_synced_at = synced_at

    session.commit()

    return ScheduleSyncOutcome(
        schedules=list_schedules(session, username),
        created=created,
        updated=updated,
        deleted=deleted,
        last_synced_at=synced_at,
        term=term or state.term,
    )
