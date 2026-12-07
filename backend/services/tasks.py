"""Logika bisnis fitur Tugas.

Semua query disaring dengan ``user_id`` dari sesi sehingga satu akun SSO tidak
bisa membaca atau mengubah tugas akun lain. Hitung mundur deadline dihitung
dari tanggal lokal zona waktu aplikasi, bukan dari jam browser.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Iterable
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.task import Task
from backend.schemas.tasks import TaskCreate, TaskOut, TaskUpdate
from backend.services.scele import SceleAssignment


def _utc(value: datetime | None = None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def local_today(timezone_name: str, *, now: datetime | None = None) -> date:
    return _utc(now).astimezone(ZoneInfo(timezone_name)).date()


def days_left_for(deadline: date, today: date) -> int:
    """Selisih hari; negatif berarti deadline sudah lewat."""

    return (deadline - today).days


def _to_out(task: Task, today: date) -> TaskOut:
    return TaskOut.from_task(
        task,
        days_left=days_left_for(task.deadline, today),
    )


def list_tasks(
    session: Session,
    user_id: str,
    *,
    matkul: str | None = None,
    timezone_name: str,
    now: datetime | None = None,
) -> list[TaskOut]:
    statement = select(Task).where(Task.user_id == user_id)
    if matkul and matkul.strip():
        statement = statement.where(
            func.lower(Task.matkul) == matkul.strip().lower()
        )

    statement = statement.order_by(
        Task.deadline.asc(),
        Task.created_at.asc(),
        Task.id.asc(),
    )

    today = local_today(timezone_name, now=now)
    tasks = session.execute(statement).scalars().all()
    return [_to_out(task, today) for task in tasks]


def create_task(
    session: Session,
    user_id: str,
    payload: TaskCreate,
    *,
    timezone_name: str,
    now: datetime | None = None,
) -> TaskOut:
    task = Task(
        user_id=user_id,
        matkul=payload.matkul,
        title=payload.title,
        subtitle=payload.subtitle,
        deadline=payload.deadline,
        status="BELUM",
        source="manual",
    )

    session.add(task)
    session.commit()
    session.refresh(task)
    return _to_out(task, local_today(timezone_name, now=now))


def update_task(
    session: Session,
    user_id: str,
    task_id: int,
    payload: TaskUpdate,
    *,
    timezone_name: str,
    now: datetime | None = None,
) -> TaskOut | None:
    task = session.execute(
        select(Task).where(Task.id == task_id, Task.user_id == user_id)
    ).scalar_one_or_none()
    if task is None:
        return None

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(task, field, value)

    session.commit()
    session.refresh(task)
    return _to_out(task, local_today(timezone_name, now=now))


def delete_task(session: Session, user_id: str, task_id: int) -> bool:
    task = session.execute(
        select(Task).where(Task.id == task_id, Task.user_id == user_id)
    ).scalar_one_or_none()
    if task is None:
        return False

    session.delete(task)
    session.commit()
    return True


@dataclass(frozen=True)
class SceleSyncOutcome:
    tasks: list[TaskOut]
    created: int
    updated: int


def sync_scele_tasks(
    session: Session,
    user_id: str,
    assignments: Iterable[SceleAssignment],
    *,
    timezone_name: str,
    now: datetime | None = None,
) -> SceleSyncOutcome:
    """Upsert assignment SCELE tanpa menghapus tugas atau mengubah status.

    Identitas baris adalah ``(user_id, source="scele", external_id)``. Tugas
    yang sudah ada hanya diperbarui detail dan deadline-nya; status pilihan
    pengguna (PROSES/SELESAI) dipertahankan. Assignment yang hilang dari SCELE
    tidak dihapus agar riwayat pengumpulan tetap terlihat.
    """

    existing = session.execute(
        select(Task).where(
            Task.user_id == user_id,
            Task.source == "scele",
            Task.external_id.is_not(None),
        )
    ).scalars().all()
    index = {task.external_id: task for task in existing}

    created = 0
    updated = 0
    seen: set[str] = set()

    for assignment in assignments:
        if assignment.external_id in seen:
            continue
        seen.add(assignment.external_id)

        task = index.get(assignment.external_id)
        if task is None:
            task = Task(
                user_id=user_id,
                matkul=assignment.matkul,
                title=assignment.title,
                subtitle=assignment.subtitle,
                deadline=assignment.deadline,
                status="BELUM",
                source="scele",
                external_id=assignment.external_id,
                submission_status=assignment.submission_status,
            )
            session.add(task)
            index[assignment.external_id] = task
            created += 1
            continue

        task.matkul = assignment.matkul
        task.title = assignment.title
        task.subtitle = assignment.subtitle
        task.deadline = assignment.deadline
        task.submission_status = assignment.submission_status
        updated += 1

    session.commit()

    return SceleSyncOutcome(
        tasks=list_tasks(
            session,
            user_id,
            timezone_name=timezone_name,
            now=now,
        ),
        created=created,
        updated=updated,
    )
