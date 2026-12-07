"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { loginHref } from "../auth";
import { useAuth } from "../components/AuthProvider";
import { ChipSelect } from "../components/Controls";
import { apiUrl } from "../lib/api";
import { COLOR, MATKUL, TASK_COLUMNS, type TaskStatus } from "../data";
import SyncModal, { type SyncInfo } from "./SyncModal";
import TaskModal, { type TaskDraft } from "./TaskModal";

type ApiTask = {
  id: number;
  matkul: string;
  title: string;
  subtitle: string | null;
  deadline: string;
  status: TaskStatus;
  source: "manual" | "scele";
  externalId: string | null;
  badgeInfo: string | null;
  submissionStatus: "on_time" | "late" | "unsubmitted" | null;
  daysLeft: number;
  createdAt: string;
};

type TaskListResponse = { ok: boolean; tasks: ApiTask[] };
type TaskResponse = { ok: boolean; task: ApiTask };
type SyncResponse = {
  ok: boolean;
  created: number;
  updated: number;
  mock: boolean;
  tasks: ApiTask[];
};
type SyncNotice = {
  tone: "ok" | "mock" | "error";
  text: string;
} | null;

type FetchState = {
  username: string;
  tasks: ApiTask[];
  error: boolean;
} | null;

function sortTasks(tasks: ApiTask[]): ApiTask[] {
  return [...tasks].sort(
    (a, b) =>
      a.deadline.localeCompare(b.deadline) ||
      a.createdAt.localeCompare(b.createdAt) ||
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
    return "Periksa kembali isian tugas.";
  }

  return `Permintaan belum bisa diproses (HTTP ${response.status}).`;
}

/**
 * Kolom ditentukan dari deadline: yang sudah lewat selalu masuk SELESAI,
 * begitu juga yang sudah ditandai selesai lebih awal. BELUM/PROSES hanya
 * untuk tugas yang deadline-nya belum lewat.
 */
function taskColumn(task: ApiTask): TaskStatus {
  if (task.daysLeft < 0 || task.status === "SELESAI") return "SELESAI";
  if (task.status === "PROSES") return "PROSES";
  return "BELUM";
}

function deadlineChip(task: ApiTask): { label: string; color: string } {
  if (task.daysLeft < 0) {
    return { label: "TERLAMBAT", color: COLOR.hot };
  }
  if (task.daysLeft === 0) {
    return { label: "HARI INI", color: COLOR.orange };
  }
  return {
    label: `H-${task.daysLeft}`,
    color: task.daysLeft <= 2 ? COLOR.apricot : COLOR.peach,
  };
}

const SUBMISSION_GROUPS: {
  id: NonNullable<ApiTask["submissionStatus"]>;
  label: string;
  color: string;
}[] = [
  { id: "on_time", label: "TEPAT WAKTU", color: COLOR.peach },
  { id: "late", label: "TERLAMBAT", color: COLOR.apricot },
  { id: "unsubmitted", label: "BELUM DIKUMPUL", color: COLOR.hot },
];

function submissionGroup(
  status: ApiTask["submissionStatus"],
): (typeof SUBMISSION_GROUPS)[number] | undefined {
  return SUBMISSION_GROUPS.find((group) => group.id === status);
}

function formatDeadline(value: string): string {
  const parts = value.split("-").map(Number);
  if (parts.length !== 3 || parts.some((part) => !Number.isFinite(part))) {
    return value;
  }

  const [year, month, day] = parts;
  return new Date(Date.UTC(year, month - 1, day))
    .toLocaleDateString("id-ID", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    })
    .toUpperCase();
}

function buildSyncNotice(data: SyncResponse): SyncNotice {
  const parts: string[] = [];
  if (data.created > 0) parts.push(`${data.created} tugas baru`);
  if (data.updated > 0) parts.push(`${data.updated} diperbarui`);

  return {
    tone: data.mock ? "mock" : "ok",
    text: `SCELE: ${parts.length ? parts.join(", ") : "tidak ada assignment baru"}.${
      data.mock ? " Data contoh (mode mock)." : ""
    }`,
  };
}

export default function TugasBoard() {
  const { user, loading } = useAuth();
  const [state, setState] = useState<FetchState>(null);
  const [matkul, setMatkul] = useState<string>("all");
  const [reloadKey, setReloadKey] = useState(0);

  const [modalOpen, setModalOpen] = useState(false);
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

  useEffect(() => {
    if (loading || !user) return;

    const username = user.username;
    let cancelled = false;

    fetch(apiUrl("/tasks"), {
      credentials: "include",
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return (await response.json()) as TaskListResponse;
      })
      .then((data) => {
        if (!cancelled) {
          setState({ username, tasks: data.tasks, error: false });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setState({ username, tasks: [], error: true });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [user, loading, reloadKey]);

  // Abaikan data lama saat akun berganti atau pengguna logout.
  const current = user && state?.username === user.username ? state : null;
  const tasks = current?.tasks ?? [];
  const error = current?.error ?? false;
  const pending = loading || (user !== null && current === null);

  const matkulLabels = MATKUL.map((item) => item.label);
  for (const task of tasks) {
    if (!matkulLabels.includes(task.matkul)) matkulLabels.push(task.matkul);
  }
  if (matkul !== "all" && !matkulLabels.includes(matkul)) {
    matkulLabels.push(matkul);
  }

  const matkulOptions = [
    { value: "all", label: "SEMUA MATKUL" },
    ...matkulLabels.map((label) => ({ value: label, label })),
  ];

  const visibleTasks =
    matkul === "all" ? tasks : tasks.filter((task) => task.matkul === matkul);

  function applyTask(task: ApiTask) {
    setState((previous) => {
      if (!user) return previous;
      if (previous && previous.username !== user.username) return previous;

      const base = previous?.tasks ?? [];
      const exists = base.some((item) => item.id === task.id);
      const next = exists
        ? base.map((item) => (item.id === task.id ? task : item))
        : [...base, task];

      return {
        username: user.username,
        error: false,
        tasks: sortTasks(next),
      };
    });
  }

  async function handleCreate(draft: TaskDraft) {
    if (!user) return;

    setSaving(true);
    setModalError(null);

    try {
      const response = await fetch(apiUrl("/tasks"), {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          matkul: draft.matkul,
          title: draft.title,
          subtitle: draft.subtitle || null,
          deadline: draft.deadline,
        }),
      });

      if (!response.ok) throw new Error(await readError(response));

      const data = (await response.json()) as TaskResponse;
      applyTask(data.task);
      // Bila sedang memfilter matkul lain, pindahkan filter ke matkul tugas
      // baru supaya hasil simpan langsung terlihat.
      if (matkul !== "all") setMatkul(data.task.matkul);
      setModalOpen(false);
    } catch (caught) {
      setModalError(
        caught instanceof Error
          ? caught.message
          : "Tugas belum bisa disimpan. Coba lagi.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function changeStatus(task: ApiTask, status: TaskStatus) {
    if (busyId !== null) return;

    setBusyId(task.id);
    setActionError(null);
    setConfirmDeleteId(null);

    try {
      const response = await fetch(apiUrl(`/tasks/${task.id}`), {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });

      if (!response.ok) throw new Error(await readError(response));

      const data = (await response.json()) as TaskResponse;
      applyTask(data.task);
    } catch (caught) {
      setActionError(
        caught instanceof Error
          ? caught.message
          : "Status tugas belum bisa diubah. Coba lagi.",
      );
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(task: ApiTask) {
    if (busyId !== null) return;

    setBusyId(task.id);
    setActionError(null);

    try {
      const response = await fetch(apiUrl(`/tasks/${task.id}`), {
        method: "DELETE",
        credentials: "include",
      });

      if (!response.ok) throw new Error(await readError(response));

      setState((previous) => {
        if (!user || previous?.username !== user.username) return previous;
        return {
          ...previous,
          tasks: previous.tasks.filter((item) => item.id !== task.id),
        };
      });
      setConfirmDeleteId(null);
    } catch (caught) {
      setActionError(
        caught instanceof Error
          ? caught.message
          : "Tugas belum bisa dihapus. Coba lagi.",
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
      const response = await fetch(apiUrl("/tasks/sync-scele"), {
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
        tasks: sortTasks(data.tasks),
        error: false,
      });

      // Jangan biarkan filter matkul lama menyembunyikan hasil sync.
      if (
        matkul !== "all" &&
        !data.tasks.some((task) => task.matkul === matkul)
      ) {
        setMatkul("all");
      }

      setSyncOpen(false);
      setSyncNotice(buildSyncNotice(data));
    } catch (caught) {
      setSyncError(
        caught instanceof Error
          ? caught.message
          : "Sinkronisasi SCELE belum berhasil. Coba lagi.",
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
      const response = await fetch(apiUrl("/tasks/sync-scele"), {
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
            <p className="sp-account-note-title">SIMPAN TUGAS DI AKUNMU</p>
            <p className="sp-card-sub">
              Masuk dengan SSO UI supaya papan tugas tersimpan per akun.
            </p>
          </div>
          <Link href={loginHref("/tugas")} className="sp-btn sp-hot">
            MASUK
          </Link>
        </section>
      )}

      <div className="sp-row">
        <ChipSelect
          label="Mata kuliah"
          size={20}
          options={matkulOptions}
          value={matkul}
          onChange={setMatkul}
        />
        <div className="sp-spacer" />
        <div className="sp-row sp-row-tight">
          {loading ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-white"
              disabled
            >
              SYNC SCELE
            </button>
          ) : user ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-white"
              onClick={openSync}
              disabled={syncing}
              title="Tarik tugas dari SCELE"
            >
              SYNC SCELE
            </button>
          ) : (
            <Link
              href={loginHref("/tugas")}
              className="sp-btn sp-btn-lg sp-white"
            >
              SYNC SCELE
            </Link>
          )}

          {loading ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-tangerine"
              disabled
            >
              + TAMBAH TUGAS
            </button>
          ) : user ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-tangerine"
              onClick={() => {
                setModalError(null);
                setModalOpen(true);
              }}
            >
              + TAMBAH TUGAS
            </button>
          ) : (
            <Link
              href={loginHref("/tugas")}
              className="sp-btn sp-btn-lg sp-tangerine"
            >
              + TAMBAH TUGAS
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
          Papan tugas belum bisa dimuat.{" "}
          <button
            type="button"
            className="sp-task-link"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            COBA LAGI
          </button>
        </p>
      )}

      <div className="sp-grid">
        {TASK_COLUMNS.map((column) => {
          const list = visibleTasks.filter(
            (task) => taskColumn(task) === column.id,
          );

          return (
            <section key={column.id} className="sp-col">
              <h2
                className="sp-chip sp-fs22"
                style={{ background: column.color, margin: 0 }}
              >
                {column.label} ({list.length})
              </h2>

              {list.length === 0 && (
                <p className="sp-empty">
                  {pending ? "Memuat tugas..." : "Tidak ada tugas."}
                </p>
              )}

              {(() => {
                const renderTask = (task: ApiTask) => {
                const badge = deadlineChip(task);
                const submission = submissionGroup(task.submissionStatus);

                return (
                  <article key={task.id} className="sp-card">
                    <div className="sp-task-head">
                      <span className="sp-chip sp-fs14">{task.matkul}</span>
                      {task.source === "scele" && (
                        <span className="sp-chip sp-fs13">SCELE</span>
                      )}
                    </div>

                    <h3 className="sp-card-title">{task.title}</h3>
                    {task.subtitle && (
                      <p className="sp-card-sub">{task.subtitle}</p>
                    )}

                    <div className="sp-chips">
                      {column.id !== "SELESAI" && (
                        <span
                          className="sp-chip sp-fs14"
                          style={{ background: badge.color }}
                          title={`Deadline ${formatDeadline(task.deadline)}`}
                        >
                          {badge.label}
                        </span>
                      )}
                      {column.id === "SELESAI" && submission && (
                        <span
                          className="sp-chip sp-fs14"
                          style={{ background: submission.color }}
                        >
                          {submission.label}
                        </span>
                      )}
                      <span className="sp-chip sp-fs14">
                        {formatDeadline(task.deadline)}
                      </span>
                      {task.badgeInfo && (
                        <span className="sp-chip sp-fs14">
                          {task.badgeInfo}
                        </span>
                      )}
                    </div>

                    <div className="sp-task-actions">
                      {column.id === "BELUM" && (
                        <button
                          type="button"
                          className="sp-chip sp-fs14"
                          onClick={() => void changeStatus(task, "PROSES")}
                          disabled={busyId === task.id}
                        >
                          KERJAKAN
                        </button>
                      )}
                      {column.id === "PROSES" && (
                        <button
                          type="button"
                          className="sp-chip sp-fs14"
                          onClick={() => void changeStatus(task, "SELESAI")}
                          disabled={busyId === task.id}
                        >
                          TANDAI SELESAI
                        </button>
                      )}

                      <div className="sp-spacer" />

                      {confirmDeleteId === task.id ? (
                        <>
                          <button
                            type="button"
                            className="sp-task-link sp-task-danger"
                            onClick={() => void handleDelete(task)}
                            disabled={busyId === task.id}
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
                          onClick={() => setConfirmDeleteId(task.id)}
                          disabled={busyId === task.id}
                        >
                          HAPUS
                        </button>
                      )}
                    </div>
                  </article>
                );
                };

                if (column.id !== "SELESAI") return list.map(renderTask);

                return (
                  <>
                    {list
                      .filter((task) => !task.submissionStatus)
                      .map(renderTask)}
                    {SUBMISSION_GROUPS.map((group) => {
                      const groupList = list.filter(
                        (task) => task.submissionStatus === group.id,
                      );
                      if (groupList.length === 0) return null;

                      return (
                        <div key={group.id} className="sp-task-group">
                          <h3 className="sp-task-group-title">
                            {group.label} ({groupList.length})
                          </h3>
                          {groupList.map(renderTask)}
                        </div>
                      );
                    })}
                  </>
                );
              })()}
            </section>
          );
        })}
      </div>

      {modalOpen && user && (
        <TaskModal
          initialMatkul={matkul}
          matkulOptions={matkulLabels}
          saving={saving}
          error={modalError}
          onClose={() => {
            if (!saving) setModalOpen(false);
          }}
          onSubmit={(draft) => void handleCreate(draft)}
        />
      )}

      {syncOpen && user && (
        <SyncModal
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
