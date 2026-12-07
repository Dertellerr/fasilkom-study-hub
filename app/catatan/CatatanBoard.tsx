"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { loginHref } from "../auth";
import { useAuth } from "../components/AuthProvider";
import { ChipSelect } from "../components/Controls";
import { NOTE_COLUMNS, type NoteKind } from "../data";
import {
  downloadAttachment,
  listMatkul,
  listNotes,
  type Matkul,
  type Note,
} from "../lib/catatan";
import NoteEditor from "./NoteEditor";
import {
  LOADING_OPTION,
  formatDuration,
  matkulOptions,
  pertemuanOptions,
} from "./shared";
import StickyPanel from "./StickyPanel";

// Editor terbuka: catatan baru (dengan atau tanpa sub terpilih) atau ubah catatan.
type Editing = { note?: Note; kind: NoteKind | null } | null;

// Hasil fetch selalu dicap dengan kunci permintaannya supaya data akun lain
// atau pertemuan lain tidak pernah tampil (mis. setelah logout/login).
type Loaded<T> = { key: string; data: T; error: null } | { key: string; data: null; error: string };

type Location = { matkulId: number; pertemuanId: number };

export default function CatatanBoard() {
  const { user, loading } = useAuth();
  const username = user?.username ?? null;

  const [catalogState, setCatalogState] = useState<Loaded<Matkul[]> | null>(null);
  const [catalogTry, setCatalogTry] = useState(0);
  const [picked, setPicked] = useState<Location | null>(null);
  const [notesState, setNotesState] = useState<Loaded<Note[]> | null>(null);
  const [notesVersion, setNotesVersion] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);

  const catalogKey = username ? `${username}#${catalogTry}` : "";
  const catalog = catalogState?.key === catalogKey ? catalogState : null;
  const matkulList = catalog?.data ?? [];

  // Lokasi terpilih; kalau belum memilih (atau pilihan bukan milik akun ini),
  // pakai matkul pertama dan pertemuan terakhirnya.
  const pickedMatkul = matkulList.find((m) => m.id === picked?.matkulId);
  const matkul = pickedMatkul ?? matkulList[0];
  const pertemuan =
    (pickedMatkul && matkul?.pertemuan.find((p) => p.id === picked?.pertemuanId)) ||
    matkul?.pertemuan.at(-1);

  const notesKey = username && pertemuan ? `${username}#${pertemuan.id}` : "";
  const notes = notesState?.key === notesKey ? notesState : null;

  // Muat matkul & pertemuan milik akun saat halaman dibuka / akun berganti.
  useEffect(() => {
    if (!catalogKey) return;
    let cancelled = false;
    listMatkul()
      .then((data) => {
        if (!cancelled) setCatalogState({ key: catalogKey, data, error: null });
      })
      .catch((e: Error) => {
        if (!cancelled) setCatalogState({ key: catalogKey, data: null, error: e.message });
      });
    return () => {
      cancelled = true;
    };
  }, [catalogKey]);

  // Muat catatan setiap matkul/pertemuan berganti atau setelah ada perubahan
  // (notesVersion naik setelah simpan/hapus).
  const pertemuanId = pertemuan?.id;
  useEffect(() => {
    if (!notesKey || !pertemuanId) return;
    let cancelled = false;
    listNotes(pertemuanId)
      .then((data) => {
        if (!cancelled) setNotesState({ key: notesKey, data, error: null });
      })
      .catch((e: Error) => {
        if (!cancelled) setNotesState({ key: notesKey, data: null, error: e.message });
      });
    return () => {
      cancelled = true;
    };
  }, [notesKey, pertemuanId, notesVersion]);

  function upsertMatkul(next: Matkul) {
    setCatalogState((s) =>
      s?.data
        ? {
            ...s,
            data: s.data.some((m) => m.id === next.id)
              ? s.data.map((m) => (m.id === next.id ? next : m))
              : [...s.data, next],
          }
        : s,
    );
  }

  function selectMatkul(id: string) {
    const m = matkulList.find((x) => String(x.id) === id);
    const last = m?.pertemuan.at(-1);
    if (m && last) setPicked({ matkulId: m.id, pertemuanId: last.id });
  }

  function selectPertemuan(id: string) {
    if (matkul) setPicked({ matkulId: matkul.id, pertemuanId: Number(id) });
  }

  function open(next: Editing) {
    setEditing(next);
    window.scrollTo({ top: 0 });
  }

  function closeEditor() {
    setEditing(null);
    setNotesVersion((v) => v + 1);
  }

  function onSaved(n: Note) {
    // Tampilkan papan tempat catatan itu disimpan.
    setPicked({ matkulId: n.matkulId, pertemuanId: n.pertemuanId });
    closeEditor();
  }

  if (!loading && !user) {
    return (
      <div className="ct-layout">
        <div className="ct-main">
          <section className="sp-card sp-card-paper gym-note">
            <div className="gym-note-copy">
              <p className="gym-note-title">SIMPAN CATATAN DI AKUNMU</p>
              <p className="sp-card-sub">
                Masuk dengan SSO UI supaya catatan, lampiran, dan sticky note
                tersimpan per akun dan tetap ada setelah logout.
              </p>
            </div>
            <Link href={loginHref("/catatan")} className="sp-btn sp-hot">
              MASUK
            </Link>
          </section>
        </div>
        <StickyPanel />
      </div>
    );
  }

  const ready = !!(matkul && pertemuan);

  return (
    <div className="ct-layout">
      <div className="ct-main">
        {editing && matkul && pertemuan ? (
          <NoteEditor
            key={editing.note?.id ?? `baru-${editing.kind ?? "pilih"}`}
            username={username ?? ""}
            note={editing.note}
            kind={editing.kind}
            catalog={matkulList}
            matkulId={matkul.id}
            pertemuanId={pertemuan.id}
            onCatalog={upsertMatkul}
            onClose={closeEditor}
            onSaved={onSaved}
          />
        ) : (
          <>
            <div className="sp-row sp-row-tight">
              <ChipSelect
                label="Mata kuliah"
                size={20}
                options={ready ? matkulOptions(matkulList) : LOADING_OPTION}
                value={ready ? String(matkul.id) : ""}
                onChange={selectMatkul}
              />
              <ChipSelect
                label="Pertemuan"
                size={20}
                options={ready ? pertemuanOptions(matkul) : LOADING_OPTION}
                value={ready ? String(pertemuan.id) : ""}
                onChange={selectPertemuan}
              />
              <div className="sp-spacer" />
              <button
                type="button"
                className="sp-btn sp-btn-lg sp-hot"
                disabled={!ready}
                onClick={() => open({ kind: null })}
              >
                + CATATAN BARU
              </button>
            </div>

            {catalog?.error && (
              <p className="sp-error" role="alert">
                {catalog.error}{" "}
                <button
                  type="button"
                  className="sp-btn sp-btn-sm sp-white"
                  onClick={() => setCatalogTry((n) => n + 1)}
                >
                  COBA LAGI
                </button>
              </p>
            )}
            {notes?.error && (
              <p className="sp-error" role="alert">
                {notes.error}{" "}
                <button
                  type="button"
                  className="sp-btn sp-btn-sm sp-white"
                  onClick={() => setNotesVersion((v) => v + 1)}
                >
                  COBA LAGI
                </button>
              </p>
            )}

            <div className="ct-grid" aria-busy={!notes}>
              {NOTE_COLUMNS.map((col) => {
                const list = (notes?.data ?? []).filter((n) => n.kind === col.id);
                return (
                  <section
                    key={col.id}
                    className="sp-card sp-board ct-box"
                    style={{ background: col.color }}
                    aria-labelledby={`ct-${col.id}`}
                  >
                    <div className="ct-box-head">
                      <h2 id={`ct-${col.id}`} className="sp-panel-title ct-box-title">
                        {col.label}
                      </h2>
                      <span className="sp-chip sp-white sp-fs14" aria-label={`${list.length} catatan`}>
                        {notes ? list.length : "…"}
                      </span>
                    </div>
                    {!notes && !catalog?.error && <p className="sp-note ct-empty">Memuat catatan...</p>}
                    {notes?.data && list.length === 0 && (
                      <p className="sp-note ct-empty">Belum ada catatan.</p>
                    )}
                    {list.map((n) => (
                      <NoteCard key={n.id} note={n} onOpen={() => open({ note: n, kind: n.kind })} />
                    ))}
                    <button
                      type="button"
                      className="sp-btn sp-btn-sm sp-paper"
                      aria-label={`Tambah catatan ${col.label}`}
                      disabled={!ready}
                      onClick={() => open({ kind: col.id })}
                    >
                      + TAMBAH
                    </button>
                  </section>
                );
              })}
            </div>
          </>
        )}
      </div>

      <StickyPanel />
    </div>
  );
}

function NoteCard({ note, onOpen }: { note: Note; onOpen: () => void }) {
  const [error, setError] = useState("");

  return (
    <article className="sp-note ct-note">
      <button type="button" className="ct-note-open" onClick={onOpen}>
        <span className="ct-note-title">{note.title || "Tanpa judul"}</span>
        {note.body && <span className="ct-note-text">{note.body}</span>}
        <span className="sp-visually-hidden"> (buka untuk mengubah)</span>
      </button>
      {note.attachments.length > 0 && (
        <div className="sp-chips">
          {note.attachments.map((a) => (
            <button
              key={a.id}
              type="button"
              className="sp-chip sp-chip-btn sp-fs13"
              style={{ background: a.kind === "audio" ? "#ffe1e1" : "#fff5eb" }}
              title="Unduh lampiran"
              onClick={() => {
                setError("");
                downloadAttachment(a).catch((e: Error) => setError(e.message));
              }}
            >
              {a.kind === "audio"
                ? `SUARA ${formatDuration(a.durationSeconds ?? 0)}`
                : `FILE: ${a.filename}`}
            </button>
          ))}
        </div>
      )}
      {error && (
        <p className="sp-error" role="alert">
          {error}
        </p>
      )}
    </article>
  );
}
