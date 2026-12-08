"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useAuth } from "../components/AuthProvider";
import { ChipSelect, ChipTabs } from "../components/Controls";
import { COLOR, type Role } from "../data";
import { ApiError, apiJson } from "../lib/http";
import SyncModal, { type SyncInfo, type SyncMode } from "../tugas/SyncModal";
import SceleLinks from "./SceleLinks";

type Kind = "SLIDE" | "DOKUMEN" | "REKAMAN" | "LATIHAN" | "LINK" | "HALAMAN";

type Materi = {
  id: number;
  courseId: number;
  matkul: string;
  section: string;
  sectionOrder: number;
  position: number;
  title: string;
  kind: Kind;
  role: Role;
  module: string;
  fileType: string | null;
  folder: string | null;
  url: string;
  done: boolean;
  sourceId: number | null;
  lastSyncedAt: string;
};

type ImportResult = {
  imported: Materi[];
  failed: { id: number; title: string; message: string }[];
  mock: boolean;
};

const MAX_IMPORT = 10;
const IMPORTABLE_TYPES = new Set(["PDF", "DOCX", "PPT", "ZIP", "TEKS"]);

// Sama dengan aturan backend: berkas PDF/DOCX/PPT/ZIP/TEKS atau halaman.
function canImport(item: Materi): boolean {
  if (item.module === "page") return true;
  if (item.module !== "resource" && item.module !== "folder") return false;
  return item.fileType === null || IMPORTABLE_TYPES.has(item.fileType);
}

type MateriList = { items: Materi[]; lastSyncedAt: string | null };

type SyncResult = MateriList & {
  created: number;
  updated: number;
  removed: number;
  courses: number;
  failedCourses: string[];
  mock: boolean;
};

type Notice = { tone: "ok" | "mock" | "error"; text: string } | null;

const ROLE_COLOR: Record<Role, string> = {
  DOSEN: COLOR.orange,
  ASDOS: COLOR.apricot,
};

const KIND_COLOR: Record<Kind, string> = {
  SLIDE: COLOR.peach,
  DOKUMEN: COLOR.paper,
  REKAMAN: COLOR.hot,
  LATIHAN: COLOR.tangerine,
  LINK: COLOR.white,
  HALAMAN: COLOR.white,
};

const KINDS: Kind[] = ["SLIDE", "DOKUMEN", "REKAMAN", "LATIHAN", "LINK", "HALAMAN"];

const IMPORT_COPY: Record<SyncMode, string> = {
  live:
    "Berkas yang dipilih diunduh dari SCELE lalu disimpan ke Source Terdahulu (sub DARI SCELE), jadi bisa dibaca, ditanya ke Chat Panda, dan dibuat soal Gym.",
  fallback:
    "Berkas yang dipilih diunduh dari SCELE lalu disimpan ke Source Terdahulu (sub DARI SCELE).",
  mock: "Mode contoh aktif di server. Source berisi teks contoh akan dibuat tanpa menghubungi SCELE.",
};

const MODE_COPY: Record<SyncMode, string> = {
  live:
    "Seluruh materi (slide, dokumen, rekaman, tautan, isi folder) dari mata kuliah SCELE yang sedang berjalan akan ditarik ke sini. Proses ini bisa memakan waktu hingga satu menit.",
  fallback:
    "Materi ditarik dari SCELE. Bila SCELE tidak dapat dihubungi, data contoh akan dipakai.",
  mock: "Mode contoh aktif di server. Materi contoh akan dimuat tanpa menghubungi SCELE.",
};

function formatTime(value: string | null): string {
  if (!value) return "belum pernah";
  return new Date(value).toLocaleString("id-ID", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : "Terjadi kesalahan. Coba lagi.";
}

export default function MateriBrowser() {
  const { user, loading } = useAuth();
  const [data, setData] = useState<{ username: string; list: MateriList } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [role, setRole] = useState<Role | "all">("all");
  const [matkul, setMatkul] = useState("all");
  const [kind, setKind] = useState<Kind | "all">("all");
  const [query, setQuery] = useState("");
  const [hideDone, setHideDone] = useState(false);

  const [syncOpen, setSyncOpen] = useState(false);
  const [syncInfo, setSyncInfo] = useState<SyncInfo | null>(null);
  const [syncInfoLoading, setSyncInfoLoading] = useState(false);
  const [syncInfoError, setSyncInfoError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [modalKind, setModalKind] = useState<"sync" | "import">("sync");
  const [linksKey, setLinksKey] = useState(0);

  useEffect(() => {
    if (loading || !user) return;
    const username = user.username;
    let cancelled = false;
    apiJson<MateriList>("/materi")
      .then((list) => {
        if (!cancelled) {
          setData({ username, list });
          setLoadError(null);
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoadError(messageOf(error));
      });
    return () => {
      cancelled = true;
    };
  }, [user, loading, reloadKey]);

  const current = user && data?.username === user.username ? data.list : null;
  const items = useMemo(() => current?.items ?? [], [current]);
  const pending = loading || (user !== null && current === null && !loadError);

  const matkulOptions = useMemo(() => {
    const labels = [...new Set(items.map((item) => item.matkul))];
    return [
      { value: "all", label: "SEMUA MATKUL" },
      ...labels.map((label) => ({ value: label, label })),
    ];
  }, [items]);

  const grouped = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const visible = items.filter(
      (item) =>
        (role === "all" || item.role === role) &&
        (matkul === "all" || item.matkul === matkul) &&
        (kind === "all" || item.kind === kind) &&
        (!hideDone || !item.done) &&
        (!needle ||
          `${item.title} ${item.section} ${item.folder ?? ""}`
            .toLowerCase()
            .includes(needle)),
    );
    const byMatkul = new Map<string, Map<string, Materi[]>>();
    for (const item of visible) {
      const sections = byMatkul.get(item.matkul) ?? new Map<string, Materi[]>();
      const list = sections.get(item.section) ?? [];
      list.push(item);
      sections.set(item.section, list);
      byMatkul.set(item.matkul, sections);
    }
    return [...byMatkul.entries()];
  }, [items, role, matkul, kind, query, hideDone]);

  const progress = useMemo(() => {
    const result = new Map<string, { done: number; total: number }>();
    for (const item of items) {
      const entry = result.get(item.matkul) ?? { done: 0, total: 0 };
      entry.total += 1;
      if (item.done) entry.done += 1;
      result.set(item.matkul, entry);
    }
    return result;
  }, [items]);

  async function loadSyncInfo() {
    setSyncInfoLoading(true);
    setSyncInfoError(null);
    setSyncInfo(null);
    try {
      setSyncInfo(await apiJson<SyncInfo>("/materi/sync-scele"));
    } catch (error) {
      setSyncInfoError(messageOf(error));
    } finally {
      setSyncInfoLoading(false);
    }
  }

  function openSync() {
    setModalKind("sync");
    setSyncError(null);
    setNotice(null);
    setSyncOpen(true);
    void loadSyncInfo();
  }

  function openImport() {
    if (selected.length === 0) return;
    setModalKind("import");
    setSyncError(null);
    setNotice(null);
    setSyncOpen(true);
    void loadSyncInfo();
  }

  function toggleSelected(item: Materi) {
    if (selected.includes(item.id)) {
      setSelected(selected.filter((id) => id !== item.id));
      return;
    }
    if (selected.length >= MAX_IMPORT) {
      setNotice({
        tone: "error",
        text: `Maksimal ${MAX_IMPORT} materi sekali simpan. Simpan dulu yang sudah dipilih.`,
      });
      return;
    }
    setSelected([...selected, item.id]);
  }

  async function handleImport(username: string, password: string) {
    if (!user || !syncInfo || selected.length === 0) return;
    setSyncing(true);
    setSyncError(null);
    try {
      const result = await apiJson<ImportResult>(
        "/materi/import",
        "POST",
        syncInfo.requiresPassword
          ? { ids: selected, username, password }
          : { ids: selected },
      );
      const updated = new Map(result.imported.map((item) => [item.id, item]));
      setData((previous) =>
        previous && previous.username === user.username
          ? {
              ...previous,
              list: {
                ...previous.list,
                items: previous.list.items.map((it) => updated.get(it.id) ?? it),
              },
            }
          : previous,
      );
      const failedIds = new Set(result.failed.map((f) => f.id));
      setSelected((previous) => previous.filter((id) => failedIds.has(id)));
      setSyncOpen(false);
      let text = `${result.imported.length} materi tersimpan di Source Terdahulu (sub DARI SCELE).`;
      if (result.failed.length) {
        text += ` Gagal: ${result.failed.map((f) => `${f.title} (${f.message})`).join("; ")}`;
      }
      if (result.mock) text = `Mode contoh: ${text}`;
      setNotice({
        tone: result.mock ? "mock" : result.failed.length ? "error" : "ok",
        text,
      });
    } catch (error) {
      setSyncError(messageOf(error));
    } finally {
      setSyncing(false);
    }
  }

  async function handleSync(username: string, password: string) {
    if (!user || !syncInfo) return;
    setSyncing(true);
    setSyncError(null);
    try {
      const result = await apiJson<SyncResult>(
        "/materi/sync-scele",
        "POST",
        syncInfo.requiresPassword ? { username, password } : {},
      );
      setData({ username: user.username, list: result });
      setLoadError(null);
      setMatkul("all");
      setLinksKey((key) => key + 1);
      setSyncOpen(false);
      const parts = [
        `${result.courses} matkul dibaca`,
        `${result.created} materi baru`,
        `${result.updated} diperbarui`,
      ];
      if (result.removed) parts.push(`${result.removed} dihapus dari SCELE`);
      let text = `Sync selesai: ${parts.join(", ")}.`;
      if (result.failedCourses.length) {
        text += ` Gagal dibaca: ${result.failedCourses.join(", ")}.`;
      }
      if (result.mock) text = `Data contoh dimuat. ${text}`;
      setNotice({
        tone: result.mock ? "mock" : result.failedCourses.length ? "error" : "ok",
        text,
      });
    } catch (error) {
      setSyncError(messageOf(error));
    } finally {
      setSyncing(false);
    }
  }

  async function toggleDone(item: Materi) {
    if (!user) return;
    setBusyId(item.id);
    try {
      const { item: updated } = await apiJson<{ item: Materi }>(
        `/materi/${item.id}`,
        "PATCH",
        { done: !item.done },
      );
      setData((previous) =>
        previous && previous.username === user.username
          ? {
              ...previous,
              list: {
                ...previous.list,
                items: previous.list.items.map((it) => (it.id === updated.id ? updated : it)),
              },
            }
          : previous,
      );
    } catch (error) {
      setNotice({ tone: "error", text: messageOf(error) });
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <div className="sp-row">
        <ChipTabs
          label="Sumber materi"
          options={[
            { value: "all", label: "SEMUA" },
            { value: "DOSEN", label: "DOSEN" },
            { value: "ASDOS", label: "ASDOS" },
          ]}
          value={role}
          onChange={setRole}
          activeColor={COLOR.apricot}
        />
        <div className="sp-spacer" />
        <span className="sp-sync-hint">
          Terakhir sync: {formatTime(current?.lastSyncedAt ?? null)}
        </span>
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-tangerine"
          onClick={openSync}
          disabled={!user || syncing}
          title="Tarik seluruh materi dari SCELE"
        >
          {syncing && modalKind === "sync" ? "MENYINKRONKAN..." : "SYNC SCELE"}
        </button>
      </div>

      {items.length > 0 && (
        <div className="sp-row sp-row-tight">
          <ChipSelect
            label="Mata kuliah"
            size={16}
            options={matkulOptions}
            value={matkul}
            onChange={setMatkul}
          />
          <ChipSelect
            label="Jenis materi"
            size={16}
            options={[
              { value: "all" as const, label: "SEMUA JENIS" },
              ...KINDS.map((k) => ({ value: k, label: k })),
            ]}
            value={kind}
            onChange={setKind}
          />
          <input
            className="sp-input sp-materi-search"
            type="search"
            placeholder="Cari materi..."
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            aria-label="Cari materi"
          />
          <label className="sp-materi-toggle">
            <input
              type="checkbox"
              checked={hideDone}
              onChange={(event) => setHideDone(event.target.checked)}
            />
            Sembunyikan yang sudah dipelajari
          </label>
        </div>
      )}

      {selected.length > 0 && (
        <div className="sp-sync-note sp-materi-selbar" role="status">
          <span>
            {selected.length} materi dipilih (maks. {MAX_IMPORT}).
          </span>
          <span className="sp-row sp-row-tight">
            <button
              type="button"
              className="sp-btn sp-btn-sm sp-white"
              onClick={() => setSelected([])}
              disabled={syncing}
            >
              BATAL PILIH
            </button>
            <button
              type="button"
              className="sp-btn sp-btn-sm sp-tangerine"
              onClick={openImport}
              disabled={syncing}
            >
              SIMPAN KE SOURCE
            </button>
          </span>
        </div>
      )}

      {notice && (
        <div className="sp-sync-note" data-tone={notice.tone} role="status">
          <span>{notice.text}</span>
          <button type="button" className="sp-task-link" onClick={() => setNotice(null)}>
            TUTUP
          </button>
        </div>
      )}

      {loadError && (
        <div className="sp-sync-note" data-tone="error" role="alert">
          <span>{loadError}</span>
          <button
            type="button"
            className="sp-task-link"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            COBA LAGI
          </button>
        </div>
      )}

      {user && <SceleLinks username={user.username} refreshKey={linksKey} />}

      {pending ? (
        <p className="sp-empty">Memuat materi...</p>
      ) : items.length === 0 && !loadError ? (
        <section className="sp-card sp-panel">
          <h2 className="sp-panel-title">Belum ada materi</h2>
          <p className="sp-card-sub">
            Tekan <b>SYNC SCELE</b> untuk menarik seluruh slide, dokumen, rekaman,
            dan latihan dari mata kuliah SCELE-mu yang sedang berjalan.
          </p>
        </section>
      ) : grouped.length === 0 && items.length > 0 ? (
        <p className="sp-empty">Tidak ada materi yang cocok dengan filter.</p>
      ) : (
        <div className="sp-grid sp-materi-grid">
          {grouped.map(([name, sections]) => {
            const stat = progress.get(name);
            return (
              <section key={name} className="sp-card sp-panel">
                <div className="sp-materi-head">
                  <h2 className="sp-panel-title">{name}</h2>
                  {stat && (
                    <span className="sp-chip sp-fs13 sp-white">
                      {stat.done}/{stat.total} DIPELAJARI
                    </span>
                  )}
                </div>
                {[...sections.entries()].map(([section, list]) => (
                  <details key={section} className="sp-materi-section" open>
                    <summary>
                      {section} <span className="sp-materi-count">({list.length})</span>
                    </summary>
                    <ul className="sp-materi-list">
                      {list.map((item) => (
                        <li
                          key={item.id}
                          className="sp-materi-item"
                          data-done={item.done || undefined}
                        >
                          <input
                            type="checkbox"
                            checked={item.done}
                            disabled={busyId === item.id}
                            onChange={() => void toggleDone(item)}
                            aria-label={`Tandai ${item.title} sudah dipelajari`}
                          />
                          <span
                            className="sp-chip sp-fs13"
                            style={{ background: ROLE_COLOR[item.role] }}
                          >
                            {item.role}
                          </span>
                          <span
                            className="sp-chip sp-fs13"
                            style={{ background: KIND_COLOR[item.kind] }}
                          >
                            {item.kind}
                          </span>
                          <a
                            className="sp-materi-link"
                            href={item.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            title={item.folder ? `${item.folder} / ${item.title}` : item.title}
                          >
                            {item.folder && (
                              <span className="sp-materi-folder">{item.folder} / </span>
                            )}
                            {item.title}
                            {item.fileType && (
                              <span className="sp-materi-type"> · {item.fileType}</span>
                            )}
                          </a>
                          {item.sourceId !== null ? (
                            <Link
                              href={`/source/${item.sourceId}`}
                              className="sp-chip sp-fs13 sp-materi-src"
                              style={{ background: COLOR.peach }}
                            >
                              DI SOURCE &gt;
                            </Link>
                          ) : canImport(item) ? (
                            <button
                              type="button"
                              className="sp-chip sp-chip-btn sp-fs13"
                              aria-pressed={selected.includes(item.id)}
                              style={{
                                background: selected.includes(item.id)
                                  ? COLOR.tangerine
                                  : COLOR.white,
                              }}
                              onClick={() => toggleSelected(item)}
                              title="Pilih untuk disimpan ke Source Terdahulu"
                            >
                              {selected.includes(item.id) ? "✓ DIPILIH" : "+ SOURCE"}
                            </button>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  </details>
                ))}
              </section>
            );
          })}
        </div>
      )}

      {items.length > 0 && (
        <p className="sp-sync-hint">
          Judul materi membuka SCELE di tab baru (perlu login SCELE di browser).
          Supaya bisa dibuka langsung di STucil, pilih <b>+ SOURCE</b> pada
          berkas lalu <b>SIMPAN KE SOURCE</b>: hanya berkas yang kamu pilih
          yang diunduh. Label DOSEN/ASDOS dan jenis materi ditebak dari nama
          section dan judul materi.
        </p>
      )}

      {syncOpen && user && (
        <SyncModal
          info={syncInfo}
          infoLoading={syncInfoLoading}
          infoError={syncInfoError}
          syncing={syncing}
          error={syncError}
          defaultUsername={user.username}
          modeCopy={modalKind === "import" ? IMPORT_COPY : MODE_COPY}
          title={modalKind === "import" ? `SIMPAN ${selected.length} MATERI` : "SYNC SCELE"}
          submitLabel={modalKind === "import" ? "SIMPAN KE SOURCE" : "SYNC SCELE"}
          busyLabel={modalKind === "import" ? "MENGUNDUH..." : "MENYINKRONKAN..."}
          onRetryInfo={() => void loadSyncInfo()}
          onClose={() => {
            if (!syncing) setSyncOpen(false);
          }}
          onSubmit={(username, password) =>
            void (modalKind === "import"
              ? handleImport(username, password)
              : handleSync(username, password))
          }
        />
      )}
    </>
  );
}
