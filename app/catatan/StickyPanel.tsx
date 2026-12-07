"use client";

import { useEffect, useState } from "react";
import { useAuth } from "../components/AuthProvider";
import {
  STICKY_COLORS,
  createSticky,
  deleteSticky,
  listStickies,
  type Sticky,
} from "../lib/catatan";

const COLOR_NAMES = ["kuning", "peach", "krem", "oranye"];

type Loaded = { username: string; list: Sticky[]; error: string };

// Panel kanan: catatan tempel singkat, tidak terikat matkul.
export default function StickyPanel() {
  const { user, loading } = useAuth();
  const username = user?.username ?? null;
  const [state, setState] = useState<Loaded | null>(null);
  const [draft, setDraft] = useState<{ text: string; color: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!username) return;
    let cancelled = false;
    listStickies()
      .then((list) => {
        if (!cancelled) setState({ username, list, error: "" });
      })
      .catch((e: Error) => {
        if (!cancelled) setState({ username, list: [], error: e.message });
      });
    return () => {
      cancelled = true;
    };
  }, [username]);

  // Abaikan data akun sebelumnya saat akun berganti.
  const current = state?.username === username ? state : null;
  const stickies = current?.list ?? [];

  async function add() {
    if (!draft?.text.trim() || !username) return;
    setBusy(true);
    setError("");
    try {
      const s = await createSticky(draft.text.trim(), draft.color);
      setState((prev) =>
        prev && prev.username === username ? { ...prev, list: [s, ...prev.list] } : prev,
      );
      setDraft(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(s: Sticky) {
    setError("");
    try {
      await deleteSticky(s.id);
      setState((prev) =>
        prev ? { ...prev, list: prev.list.filter((x) => x.id !== s.id) } : prev,
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (!loading && !user) {
    return (
      <aside className="ct-sticky" aria-labelledby="ct-sticky-title">
        <div className="ct-sticky-head">
          <h2 id="ct-sticky-title" className="sp-panel-title ct-box-title">
            STICKY NOTE
          </h2>
        </div>
        <p className="ct-muted">Masuk dulu untuk memakai sticky note.</p>
      </aside>
    );
  }

  return (
    <aside className="ct-sticky" aria-labelledby="ct-sticky-title">
      <div className="ct-sticky-head">
        <h2 id="ct-sticky-title" className="sp-panel-title ct-box-title">
          STICKY NOTE
        </h2>
        <div className="sp-spacer" />
        <button
          type="button"
          className="sp-btn sp-btn-sm ct-plus"
          aria-label="Tambah sticky note"
          aria-expanded={!!draft}
          disabled={!current}
          onClick={() => setDraft(draft ? null : { text: "", color: STICKY_COLORS[0] })}
        >
          +
        </button>
      </div>

      {draft && (
        <div className="ct-stick ct-stick-new" style={{ background: draft.color }}>
          <label className="sp-visually-hidden" htmlFor="ct-sticky-text">
            Isi sticky note
          </label>
          <textarea
            id="ct-sticky-text"
            className="ct-stick-input"
            placeholder="Tulis pengingat singkat..."
            value={draft.text}
            maxLength={280}
            autoFocus
            onChange={(e) => setDraft({ ...draft, text: e.target.value })}
          />
          <div className="ct-swatches" role="group" aria-label="Warna sticky note">
            {STICKY_COLORS.map((c, i) => (
              <button
                key={c}
                type="button"
                className="ct-swatch"
                style={{ background: c }}
                aria-label={`Warna ${COLOR_NAMES[i]}`}
                aria-pressed={draft.color === c}
                onClick={() => setDraft({ ...draft, color: c })}
              />
            ))}
          </div>
          <div className="ct-stick-actions">
            <button type="button" className="sp-btn sp-btn-sm sp-white" onClick={() => setDraft(null)}>
              BATAL
            </button>
            <button
              type="button"
              className="sp-btn sp-btn-sm sp-hot"
              disabled={!draft.text.trim() || busy}
              onClick={add}
            >
              {busy ? "MENYIMPAN..." : "SIMPAN"}
            </button>
          </div>
        </div>
      )}

      {(error || current?.error) && (
        <p className="sp-error" role="alert">
          {error || current?.error}
        </p>
      )}
      {!current && <p className="ct-muted">Memuat sticky note...</p>}
      {current && !current.error && stickies.length === 0 && !draft && (
        <p className="ct-muted">Belum ada sticky note. Klik + untuk menambah.</p>
      )}
      <ul className="ct-stick-list">
        {stickies.map((s) => (
          <li key={s.id} className="ct-stick" style={{ background: s.color }}>
            <p>{s.text}</p>
            <button
              type="button"
              className="ct-stick-x"
              aria-label={`Hapus sticky note: ${s.text}`}
              onClick={() => remove(s)}
            >
              x
            </button>
          </li>
        ))}
      </ul>

      <p className="ct-muted ct-small">Sticky note tidak terikat matkul. Tersimpan di akunmu.</p>
    </aside>
  );
}
