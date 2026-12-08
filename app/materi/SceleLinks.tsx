"use client";

import { type FormEvent, useEffect, useState } from "react";
import { ApiError, apiJson } from "../lib/http";

type SceleLink = { id: number; matkul: string; url: string; updatedAt: string };
type Suggestion = { matkul: string; url: string };
type LinkList = { links: SceleLink[]; suggestions: Suggestion[] };

type Draft = { matkul: string; url: string };

const EMPTY: Draft = { matkul: "", url: "" };

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : "Terjadi kesalahan. Coba lagi.";
}

// Validasi ringan di browser; backend tetap memeriksa ulang.
function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value.trim());
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

function OpenLink({ url }: { url: string }) {
  return (
    <a
      className="sp-btn sp-btn-sm sp-tangerine sp-scele-open"
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      title={url}
    >
      BUKA SCELE ↗
    </a>
  );
}

export default function SceleLinks({
  username,
  refreshKey,
}: {
  username: string;
  refreshKey: number;
}) {
  const [data, setData] = useState<{ username: string; list: LinkList } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editId, setEditId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<Draft>(EMPTY);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    let cancelled = false;
    apiJson<LinkList>("/materi/links")
      .then((list) => {
        if (!cancelled) {
          setData({ username, list });
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(messageOf(err));
      });
    return () => {
      cancelled = true;
    };
  }, [username, refreshKey]);

  const list = data?.username === username ? data.list : null;

  async function reload() {
    setData({ username, list: await apiJson<LinkList>("/materi/links") });
  }

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      await action();
      await reload();
      return true;
    } catch (err) {
      setError(messageOf(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    if (!draft.matkul.trim() || !isHttpUrl(draft.url)) {
      setError("Isi nama mata kuliah dan URL yang diawali http:// atau https://.");
      return;
    }
    if (await run(() => apiJson("/materi/links", "POST", draft))) {
      setDraft(EMPTY);
      setAdding(false);
    }
  }

  async function handleSave(event: FormEvent) {
    event.preventDefault();
    if (editId === null) return;
    if (!editDraft.matkul.trim() || !isHttpUrl(editDraft.url)) {
      setError("Isi nama mata kuliah dan URL yang diawali http:// atau https://.");
      return;
    }
    if (await run(() => apiJson(`/materi/links/${editId}`, "PUT", editDraft))) {
      setEditId(null);
    }
  }

  function handleDelete(link: SceleLink) {
    if (!window.confirm(`Hapus link SCELE untuk ${link.matkul}?`)) return;
    void run(() => apiJson(`/materi/links/${link.id}`, "DELETE"));
  }

  function startEdit(link: SceleLink) {
    setEditId(link.id);
    setEditDraft({ matkul: link.matkul, url: link.url });
    setError(null);
  }

  const links = list?.links ?? [];
  const suggestions = list?.suggestions ?? [];

  return (
    <section className="sp-card sp-panel sp-scele-links">
      <div className="sp-materi-head">
        <h2 className="sp-panel-title">LINK SCELE PER MATKUL</h2>
        {!adding && (
          <button
            type="button"
            className="sp-btn sp-btn-sm sp-white"
            onClick={() => {
              setAdding(true);
              setError(null);
            }}
            disabled={busy || list === null}
          >
            + TAMBAH LINK
          </button>
        )}
      </div>
      <p className="sp-card-sub">
        Buka halaman kursus SCELE langsung untuk melihat materi terbaru dari
        dosen dan asdos. Link tersimpan di akunmu.
      </p>

      {error && (
        <div className="sp-sync-note" data-tone="error" role="alert">
          <span>{error}</span>
        </div>
      )}

      {list === null && !error ? (
        <p className="sp-empty">Memuat link...</p>
      ) : (
        <ul className="sp-scele-list">
          {links.map((link) =>
            editId === link.id ? (
              <li key={link.id} className="sp-scele-row">
                <form className="sp-scele-form" onSubmit={(e) => void handleSave(e)}>
                  <input
                    className="sp-input"
                    value={editDraft.matkul}
                    maxLength={120}
                    onChange={(e) => setEditDraft({ ...editDraft, matkul: e.target.value })}
                    aria-label="Nama mata kuliah"
                    required
                  />
                  <input
                    className="sp-input"
                    type="url"
                    value={editDraft.url}
                    maxLength={500}
                    onChange={(e) => setEditDraft({ ...editDraft, url: e.target.value })}
                    aria-label="URL kursus SCELE"
                    required
                  />
                  <button type="submit" className="sp-btn sp-btn-sm sp-tangerine" disabled={busy}>
                    SIMPAN
                  </button>
                  <button
                    type="button"
                    className="sp-btn sp-btn-sm sp-white"
                    onClick={() => setEditId(null)}
                    disabled={busy}
                  >
                    BATAL
                  </button>
                </form>
              </li>
            ) : (
              <li key={link.id} className="sp-scele-row">
                <span className="sp-scele-name" title={link.url}>
                  {link.matkul}
                </span>
                <OpenLink url={link.url} />
                <button
                  type="button"
                  className="sp-task-link"
                  onClick={() => startEdit(link)}
                  disabled={busy}
                >
                  EDIT
                </button>
                <button
                  type="button"
                  className="sp-task-link"
                  onClick={() => handleDelete(link)}
                  disabled={busy}
                >
                  HAPUS
                </button>
              </li>
            ),
          )}

          {suggestions.map((s) => (
            <li key={`s-${s.matkul}`} className="sp-scele-row" data-suggestion>
              <span className="sp-scele-name" title={s.url}>
                {s.matkul} <span className="sp-materi-type">· dari sync</span>
              </span>
              <OpenLink url={s.url} />
              <button
                type="button"
                className="sp-task-link"
                onClick={() =>
                  void run(() => apiJson("/materi/links", "POST", { matkul: s.matkul, url: s.url }))
                }
                disabled={busy}
                title="Simpan agar bisa diedit dan tetap ada walau belum sync"
              >
                SIMPAN
              </button>
            </li>
          ))}

          {links.length === 0 && suggestions.length === 0 && !adding && (
            <li className="sp-empty">
              Belum ada link. Tekan <b>+ TAMBAH LINK</b> atau <b>SYNC SCELE</b>{" "}
              supaya link kursus terisi otomatis.
            </li>
          )}
        </ul>
      )}

      {adding && (
        <form className="sp-scele-form" onSubmit={(e) => void handleAdd(e)}>
          <input
            className="sp-input"
            placeholder="Mata kuliah (mis. Kalkulus 1)"
            value={draft.matkul}
            maxLength={120}
            onChange={(e) => setDraft({ ...draft, matkul: e.target.value })}
            aria-label="Nama mata kuliah"
            required
          />
          <input
            className="sp-input"
            type="url"
            placeholder="https://scele.cs.ui.ac.id/course/view.php?id=..."
            value={draft.url}
            maxLength={500}
            onChange={(e) => setDraft({ ...draft, url: e.target.value })}
            aria-label="URL kursus SCELE"
            required
          />
          <button type="submit" className="sp-btn sp-btn-sm sp-tangerine" disabled={busy}>
            SIMPAN
          </button>
          <button
            type="button"
            className="sp-btn sp-btn-sm sp-white"
            onClick={() => {
              setAdding(false);
              setDraft(EMPTY);
            }}
            disabled={busy}
          >
            BATAL
          </button>
        </form>
      )}
    </section>
  );
}
