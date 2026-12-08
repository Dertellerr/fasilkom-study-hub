"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { loginHref } from "../auth";
import { useAuth } from "../components/AuthProvider";
import { ChipTabs } from "../components/Controls";
import { apiUrl } from "../lib/api";
import { COLOR } from "../data";
import JadwalSyncModal, { type SyncInfo } from "./JadwalSyncModal";
import ScheduleModal, {
  type ScheduleDraft,
  type ScheduleInitial,
} from "./ScheduleModal";

type ApiSchedule = {
  id: number;
  courseCode: string | null;
  courseName: string;
  className: string | null;
  dayOfWeek: number;
  // Tanggal kejadian jadwal manual baru ("YYYY-MM-DD"); null = berulang
  // setiap minggu (SLCM dan manual lama).
  scheduledDate: string | null;
  startTime: string;
  endTime: string;
  room: string | null;
  lecturer: string | null;
  term: string | null;
  source: "manual" | "slcm";
  externalId: string | null;
  lastSyncedAt: string | null;
  createdAt: string;
  updatedAt: string;
};

type ScheduleListResponse = {
  ok: boolean;
  schedules: ApiSchedule[];
  lastSyncedAt: string | null;
  term: string | null;
  mock: boolean;
};

type ScheduleResponse = { ok: boolean; schedule: ApiSchedule };

type SyncResponse = {
  ok: boolean;
  created: number;
  updated: number;
  deleted: number;
  mock: boolean;
  term: string | null;
  lastSyncedAt: string | null;
  schedules: ApiSchedule[];
};

type SyncNotice = { tone: "ok" | "mock" | "error"; text: string } | null;

type FetchState = {
  username: string;
  schedules: ApiSchedule[];
  lastSyncedAt: string | null;
  term: string | null;
  mock: boolean;
  error: boolean;
} | null;

const DAYS = [
  { day: 1, label: "SENIN", color: COLOR.peach },
  { day: 2, label: "SELASA", color: COLOR.apricot },
  { day: 3, label: "RABU", color: COLOR.tangerine },
  { day: 4, label: "KAMIS", color: COLOR.orange },
  { day: 5, label: "JUMAT", color: COLOR.peach },
  { day: 6, label: "SABTU", color: COLOR.apricot },
  { day: 7, label: "MINGGU", color: COLOR.tangerine },
];

const noop = () => () => {};

const fmtDate = new Intl.DateTimeFormat("id-ID", {
  day: "numeric",
  month: "short",
  year: "numeric",
});

const fmtSync = new Intl.DateTimeFormat("id-ID", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

function addDays(date: Date, days: number): Date {
  const result = new Date(date);
  result.setDate(result.getDate() + days);
  return result;
}

function mondayOfWeek(date: Date): Date {
  const monday = new Date(date);
  monday.setHours(0, 0, 0, 0);
  const day = (date.getDay() + 6) % 7; // Senin = 0
  monday.setDate(date.getDate() - day);
  return monday;
}

// Senin dari minggu ke-`offset` relatif terhadap hari ini.
function weekStart(today: Date, offset: number): Date {
  return addDays(mondayOfWeek(today), offset * 7);
}

// Senin sampai Minggu dari minggu ke-`offset` relatif terhadap hari ini.
function weekRange(today: Date, offset: number) {
  const monday = weekStart(today, offset);
  const sunday = addDays(monday, 6);
  return `${fmtDate.format(monday)} – ${fmtDate.format(sunday)}`;
}

function weekLabel(offset: number): string {
  if (offset === 0) return "MINGGU INI";
  if (offset === 1) return "MINGGU DEPAN";
  if (offset === -1) return "MINGGU LALU";
  return offset > 1 ? `${offset} MINGGU LAGI` : `${Math.abs(offset)} MINGGU LALU`;
}

// Format tanggal lokal "YYYY-MM-DD" (tanpa geser hari karena UTC).
function formatLocalDate(date: Date): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

// Tanggal kejadian jadwal manual pada minggu yang sedang dilihat.
function scheduledDateForWeek(dayOfWeek: number, today: Date, offset: number): string {
  return formatLocalDate(addDays(weekStart(today, offset), dayOfWeek - 1));
}

function displayTime(value: string): string {
  return value.replace(":", ".");
}

function formatSync(value: string | null): string {
  if (!value) return "BELUM PERNAH";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "BELUM PERNAH";
  return fmtSync.format(date).toUpperCase();
}

function sortSchedules(items: ApiSchedule[]): ApiSchedule[] {
  return [...items].sort(
    (a, b) =>
      a.dayOfWeek - b.dayOfWeek ||
      a.startTime.localeCompare(b.startTime) ||
      a.id - b.id,
  );
}

async function readError(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as {
      detail?: { message?: unknown } | unknown[];
    };
    const detail = data.detail;
    if (
      detail &&
      !Array.isArray(detail) &&
      typeof detail.message === "string"
    ) {
      return detail.message;
    }
  } catch {
    // Respons bukan JSON; pakai pesan umum di bawah.
  }

  if (response.status === 401) {
    return "Sesi kamu berakhir. Muat ulang halaman lalu masuk lagi.";
  }
  if (response.status === 422) {
    return "Periksa kembali isian jadwal.";
  }

  return `Permintaan belum bisa diproses (HTTP ${response.status}).`;
}

function buildSyncNotice(data: SyncResponse): SyncNotice {
  const parts: string[] = [];
  if (data.created > 0) parts.push(`${data.created} jadwal baru`);
  if (data.updated > 0) parts.push(`${data.updated} diperbarui`);
  if (data.deleted > 0) parts.push(`${data.deleted} dihapus`);

  return {
    tone: data.mock ? "mock" : "ok",
    text: `SLCM: ${parts.length ? parts.join(", ") : "jadwal tidak berubah"}.${
      data.mock ? " Data contoh (mode mock)." : ""
    }`,
  };
}

export default function KalenderWeek() {
  const { user, loading } = useAuth();
  const [weekOffset, setWeekOffset] = useState(0);
  const [state, setState] = useState<FetchState>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ScheduleInitial | null>(null);
  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  const [syncOpen, setSyncOpen] = useState(false);
  const [syncInfo, setSyncInfo] = useState<SyncInfo | null>(null);
  const [syncInfoLoading, setSyncInfoLoading] = useState(false);
  const [syncInfoError, setSyncInfoError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [syncNotice, setSyncNotice] = useState<SyncNotice>(null);

  // Tanggal hari ini baru dibaca di browser (di server bernilai null)
  // supaya tidak berbeda dengan hasil render di server.
  const todayKey = useSyncExternalStore(
    noop,
    () => new Date().toDateString(),
    () => null,
  );
  const today = todayKey ? new Date(todayKey) : null;

  useEffect(() => {
    if (loading || !user) return;

    const username = user.username;
    let cancelled = false;

    fetch(apiUrl("/jadwal"), {
      credentials: "include",
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return (await response.json()) as ScheduleListResponse;
      })
      .then((data) => {
        if (!cancelled) {
          setState({
            username,
            schedules: sortSchedules(data.schedules),
            lastSyncedAt: data.lastSyncedAt,
            term: data.term,
            mock: data.mock,
            error: false,
          });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setState({
            username,
            schedules: [],
            lastSyncedAt: null,
            term: null,
            mock: false,
            error: true,
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [user, loading, reloadKey]);

  // Abaikan data lama saat akun berganti atau pengguna logout.
  const current = user && state?.username === user.username ? state : null;
  const schedules = current?.schedules ?? [];
  const error = current?.error ?? false;
  const pending = loading || (user !== null && current === null);

  // Jadwal SLCM (dan manual lama) berulang di semua minggu; jadwal manual
  // baru hanya tampil pada minggu dari scheduledDate-nya.
  const viewedMonday = today ? weekStart(today, weekOffset) : null;
  const visibleSchedules = viewedMonday
    ? schedules.filter((item) => {
        if (!item.scheduledDate) return true;
        return (
          item.scheduledDate >= formatLocalDate(viewedMonday) &&
          item.scheduledDate <= formatLocalDate(addDays(viewedMonday, 6))
        );
      })
    : schedules;

  const visibleDays = DAYS.filter(
    (day) =>
      day.day <= 5 || visibleSchedules.some((item) => item.dayOfWeek === day.day),
  );

  function applySchedule(schedule: ApiSchedule) {
    setState((previous) => {
      if (!user) return previous;
      if (previous && previous.username !== user.username) return previous;

      const base = previous?.schedules ?? [];
      const exists = base.some((item) => item.id === schedule.id);
      const next = exists
        ? base.map((item) => (item.id === schedule.id ? schedule : item))
        : [...base, schedule];

      return {
        username: user.username,
        schedules: sortSchedules(next),
        lastSyncedAt: previous?.lastSyncedAt ?? null,
        term: previous?.term ?? schedule.term,
        mock: previous?.mock ?? false,
        error: false,
      };
    });
  }

  function openCreate() {
    setEditing(null);
    setModalError(null);
    setModalOpen(true);
  }

  function openEdit(schedule: ApiSchedule) {
    setEditing({
      id: schedule.id,
      courseName: schedule.courseName,
      courseCode: schedule.courseCode ?? "",
      className: schedule.className ?? "",
      dayOfWeek: schedule.dayOfWeek,
      scheduledDate: schedule.scheduledDate,
      startTime: schedule.startTime,
      endTime: schedule.endTime,
      room: schedule.room ?? "",
      lecturer: schedule.lecturer ?? "",
      term: schedule.term ?? "",
    });
    setModalError(null);
    setModalOpen(true);
  }

  async function handleSubmit(draft: ScheduleDraft) {
    if (!user) return;

    const id = editing?.id;
    setSaving(true);
    setModalError(null);

    try {
      // Jadwal manual baru terikat pada minggu yang sedang dibuka.
      const body = id
        ? draft
        : {
            ...draft,
            scheduledDate: scheduledDateForWeek(
              draft.dayOfWeek,
              today ?? new Date(),
              weekOffset,
            ),
          };
      const response = await fetch(
        id ? apiUrl(`/jadwal/${id}`) : apiUrl("/jadwal"),
        {
          method: id ? "PATCH" : "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      );

      if (!response.ok) throw new Error(await readError(response));

      const data = (await response.json()) as ScheduleResponse;
      applySchedule(data.schedule);
      setModalOpen(false);
      setEditing(null);
    } catch (caught) {
      setModalError(
        caught instanceof Error
          ? caught.message
          : "Jadwal belum bisa disimpan. Coba lagi.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(schedule: ApiSchedule) {
    if (busyId !== null) return;

    setBusyId(schedule.id);
    setActionError(null);

    try {
      const response = await fetch(apiUrl(`/jadwal/${schedule.id}`), {
        method: "DELETE",
        credentials: "include",
      });

      if (!response.ok) throw new Error(await readError(response));

      setState((previous) => {
        if (!user || previous?.username !== user.username) return previous;
        return {
          ...previous,
          schedules: previous.schedules.filter(
            (item) => item.id !== schedule.id,
          ),
        };
      });
      setConfirmDeleteId(null);
    } catch (caught) {
      setActionError(
        caught instanceof Error
          ? caught.message
          : "Jadwal belum bisa dihapus. Coba lagi.",
      );
    } finally {
      setBusyId(null);
    }
  }

  async function handleSync(username: string, password: string) {
    if (!user || !syncInfo) return;

    setSyncing(true);
    setSyncError(null);

    try {
      const response = await fetch(apiUrl("/jadwal/sync-slcm"), {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          syncInfo.requiresPassword ? { username, password } : {},
        ),
      });

      if (!response.ok) throw new Error(await readError(response));

      const data = (await response.json()) as SyncResponse;
      setState({
        username: user.username,
        schedules: sortSchedules(data.schedules),
        lastSyncedAt: data.lastSyncedAt,
        term: data.term,
        mock: data.mock,
        error: false,
      });

      setSyncOpen(false);
      setSyncNotice(buildSyncNotice(data));
    } catch (caught) {
      setSyncError(
        caught instanceof Error
          ? caught.message
          : "Sinkronisasi SLCM belum berhasil. Coba lagi.",
      );
    } finally {
      setSyncing(false);
    }
  }

  async function loadSyncInfo() {
    setSyncInfoLoading(true);
    setSyncInfoError(null);
    setSyncInfo(null);

    try {
      const response = await fetch(apiUrl("/jadwal/sync-slcm"), {
        credentials: "include",
        cache: "no-store",
      });

      if (!response.ok) throw new Error(await readError(response));

      setSyncInfo((await response.json()) as SyncInfo);
    } catch (caught) {
      setSyncInfoError(
        caught instanceof Error
          ? caught.message
          : "Mode sinkronisasi belum bisa dibaca.",
      );
    } finally {
      setSyncInfoLoading(false);
    }
  }

  function openSync() {
    if (!user) return;

    setSyncError(null);
    setSyncNotice(null);
    setSyncOpen(true);
    void loadSyncInfo();
  }

  return (
    <>
      {!user && !loading && (
        <section className="sp-card sp-card-paper sp-account-note">
          <div className="sp-account-note-copy">
            <p className="sp-account-note-title">SIMPAN JADWAL DI AKUNMU</p>
            <p className="sp-card-sub">
              Masuk dengan SSO UI supaya jadwal kuliah tersimpan per akun dan
              bisa disinkronkan dari SLCM.
            </p>
          </div>
          <Link href={loginHref("/kalender")} className="sp-btn sp-hot">
            MASUK
          </Link>
        </section>
      )}

      <div className="sp-row sp-row-tight">
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-white"
          onClick={() => setWeekOffset((offset) => offset - 1)}
          aria-label="Minggu sebelumnya"
        >
          {"<"}
        </button>
        <ChipTabs
          label="Pilih minggu"
          size={18}
          options={[
            { value: "-1", label: "< MINGGU LALU" },
            { value: "0", label: "MINGGU INI" },
            { value: "1", label: "MINGGU DEPAN >" },
          ]}
          value={String(weekOffset)}
          onChange={(value) => setWeekOffset(Number(value))}
          activeColor={COLOR.apricot}
        />
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-white"
          onClick={() => setWeekOffset((offset) => offset + 1)}
          aria-label="Minggu berikutnya"
        >
          {">"}
        </button>
        {today && (
          <span className="sp-week" aria-live="polite">
            {weekLabel(weekOffset)} · {weekRange(today, weekOffset)}
          </span>
        )}
      </div>

      <div className="sp-row">
        <div className="sp-chips">
          <span className="sp-chip sp-fs14">
            TERAKHIR SYNC: {formatSync(current?.lastSyncedAt ?? null)}
          </span>
          {current?.term && (
            <span className="sp-chip sp-fs14">{current.term}</span>
          )}
          {current?.mock && <span className="sp-chip sp-fs14">MODE MOCK</span>}
        </div>
        <div className="sp-spacer" />
        <div className="sp-row sp-row-tight">
          {loading ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-white"
              disabled
            >
              SINKRONKAN DARI SLCM
            </button>
          ) : user ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-white"
              onClick={openSync}
              disabled={syncing}
              title="Tarik jadwal dari SLCM UI"
            >
              SINKRONKAN DARI SLCM
            </button>
          ) : (
            <Link
              href={loginHref("/kalender")}
              className="sp-btn sp-btn-lg sp-white"
            >
              SINKRONKAN DARI SLCM
            </Link>
          )}

          {loading ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-tangerine"
              disabled
            >
              + TAMBAH JADWAL
            </button>
          ) : user ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-tangerine"
              onClick={openCreate}
            >
              + TAMBAH JADWAL
            </button>
          ) : (
            <Link
              href={loginHref("/kalender")}
              className="sp-btn sp-btn-lg sp-tangerine"
            >
              + TAMBAH JADWAL
            </Link>
          )}
        </div>
      </div>

      {syncNotice && (
        <div className="sp-sync-note" data-tone={syncNotice.tone} role="status">
          <span>{syncNotice.text}</span>
          <button
            type="button"
            className="sp-task-link"
            onClick={() => setSyncNotice(null)}
          >
            TUTUP
          </button>
        </div>
      )}

      {actionError && (
        <p className="sp-modal-error" role="alert">
          {actionError}
        </p>
      )}

      {error && (
        <p className="sp-empty" role="status">
          Jadwal belum bisa dimuat.{" "}
          <button
            type="button"
            className="sp-task-link"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            COBA LAGI
          </button>
        </p>
      )}

      {!error && current && schedules.length === 0 && (
        <p className="sp-empty">
          Belum ada jadwal. Tekan SINKRONKAN DARI SLCM atau tambahkan jadwal
          manual.
        </p>
      )}

      {!error && current && schedules.length > 0 && visibleSchedules.length === 0 && (
        <p className="sp-empty">
          Tidak ada jadwal pada minggu ini. Geser ke minggu lain atau tambahkan
          jadwal manual pada minggu ini.
        </p>
      )}

      <div className="sp-grid sp-cols5">
        {visibleDays.map((day) => {
          const list = visibleSchedules.filter(
            (item) => item.dayOfWeek === day.day,
          );

          return (
            <section key={day.day} className="sp-col">
              <h2
                className="sp-chip sp-fs22"
                style={{ background: day.color, margin: 0 }}
              >
                {day.label} ({list.length})
              </h2>

              {list.length === 0 && (
                <p className="sp-empty">
                  {pending ? "Memuat jadwal..." : "Tidak ada kelas."}
                </p>
              )}

              {list.map((item) => (
                <article key={item.id} className="sp-card">
                  <div className="sp-task-head">
                    <span
                      className="sp-chip sp-fs14"
                      style={{ background: day.color }}
                    >
                      {displayTime(item.startTime)}–{displayTime(item.endTime)}
                    </span>
                    <span className="sp-chip sp-fs13">
                      {item.source === "slcm" ? "SLCM" : "MANUAL"}
                    </span>
                  </div>

                  <h3 className="sp-card-title">{item.courseName}</h3>
                  <p className="sp-card-sub">
                    {[item.className, item.room].filter(Boolean).join(" · ") ||
                      "Kelas dan ruang belum diisi"}
                  </p>
                  {item.lecturer && (
                    <p className="sp-card-sub">{item.lecturer}</p>
                  )}

                  <div className="sp-task-actions">
                    <button
                      type="button"
                      className="sp-task-link"
                      onClick={() => openEdit(item)}
                      disabled={busyId === item.id}
                    >
                      UBAH
                    </button>

                    <div className="sp-spacer" />

                    {confirmDeleteId === item.id ? (
                      <>
                        <button
                          type="button"
                          className="sp-task-link sp-task-danger"
                          onClick={() => void handleDelete(item)}
                          disabled={busyId === item.id}
                        >
                          YAKIN?
                        </button>
                        <button
                          type="button"
                          className="sp-task-link"
                          onClick={() => setConfirmDeleteId(null)}
                        >
                          BATAL
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        className="sp-task-link"
                        onClick={() => setConfirmDeleteId(item.id)}
                        disabled={busyId === item.id}
                      >
                        HAPUS
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </section>
          );
        })}
      </div>

      {modalOpen && user && (
        <ScheduleModal
          initial={editing}
          saving={saving}
          error={modalError}
          weekNote={
            editing
              ? undefined
              : `Jadwal manual baru hanya tampil pada ${weekLabel(weekOffset).toLowerCase()}${today ? ` (${weekRange(today, weekOffset)})` : ""}. Jadwal SLCM dan manual lama tetap tampil di semua minggu.`
          }
          onClose={() => {
            if (!saving) {
              setModalOpen(false);
              setEditing(null);
            }
          }}
          onSubmit={(draft) => void handleSubmit(draft)}
        />
      )}

      {syncOpen && user && (
        <JadwalSyncModal
          info={syncInfo}
          infoLoading={syncInfoLoading}
          infoError={syncInfoError}
          syncing={syncing}
          error={syncError}
          defaultUsername={user.username}
          onRetryInfo={() => void loadSyncInfo()}
          onClose={() => {
            if (!syncing) setSyncOpen(false);
          }}
          onSubmit={(username, password) => void handleSync(username, password)}
        />
      )}
    </>
  );
}
