"use client";

import { useEffect, useState, type FormEvent } from "react";
import { MATKUL } from "../data";

export type TaskDraft = {
  matkul: string;
  title: string;
  subtitle: string;
  deadline: string;
};

export default function TaskModal({
  initialMatkul,
  matkulOptions,
  saving,
  error,
  onClose,
  onSubmit,
}: {
  initialMatkul?: string;
  /** Sama dengan opsi filter matkul di papan (termasuk kelas dari SCELE). */
  matkulOptions?: string[];
  saving: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (draft: TaskDraft) => void;
}) {
  const fallbackOptions = MATKUL.map((item) => item.label);
  const options =
    matkulOptions && matkulOptions.length > 0
      ? matkulOptions
      : fallbackOptions;
  const initialValue =
    initialMatkul && initialMatkul !== "all"
      ? initialMatkul
      : (options[0] ?? "");
  const mergedOptions = options.includes(initialValue)
    ? options
    : [initialValue, ...options];

  const [matkul, setMatkul] = useState(initialValue);
  const [title, setTitle] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [deadline, setDeadline] = useState("");

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !saving) onClose();
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, saving]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit({
      matkul,
      title: title.trim(),
      subtitle: subtitle.trim(),
      deadline,
    });
  }

  return (
    <div
      className="sp-modal-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !saving) onClose();
      }}
    >
      <div
        className="sp-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="task-modal-title"
      >
        <div className="sp-modal-head">
          <h2 id="task-modal-title" className="sp-modal-title">
            TAMBAH TUGAS
          </h2>
          <button
            type="button"
            className="sp-modal-close"
            onClick={onClose}
            disabled={saving}
            aria-label="Tutup modal tambah tugas"
          >
            ×
          </button>
        </div>

        <form className="sp-modal-form" onSubmit={handleSubmit}>
          <label className="sp-field">
            <span className="sp-label">MATKUL</span>
            <select
              className="sp-input"
              value={matkul}
              onChange={(event) => setMatkul(event.target.value)}
              disabled={saving}
              required
            >
              {mergedOptions.map((label) => (
                <option key={label} value={label}>
                  {label}
                </option>
              ))}
            </select>
          </label>

          <label className="sp-field">
            <span className="sp-label">JUDUL</span>
            <input
              className="sp-input"
              type="text"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={200}
              placeholder="Mis. Tugas Individu 4"
              autoFocus
              disabled={saving}
              required
            />
          </label>

          <label className="sp-field">
            <span className="sp-label">SUBJUDUL</span>
            <input
              className="sp-input"
              type="text"
              value={subtitle}
              onChange={(event) => setSubtitle(event.target.value)}
              maxLength={300}
              placeholder="Mis. Integral tentu & aplikasinya"
              disabled={saving}
            />
          </label>

          <label className="sp-field">
            <span className="sp-label">DEADLINE</span>
            <input
              className="sp-input"
              type="date"
              value={deadline}
              onChange={(event) => setDeadline(event.target.value)}
              disabled={saving}
              required
            />
          </label>

          {error && (
            <p className="sp-modal-error" role="alert">
              {error}
            </p>
          )}

          <div className="sp-modal-actions">
            <button
              type="button"
              className="sp-btn sp-white"
              onClick={onClose}
              disabled={saving}
            >
              BATAL
            </button>
            <button
              type="submit"
              className="sp-btn sp-tangerine"
              disabled={saving}
            >
              {saving ? "MENYIMPAN..." : "SIMPAN TUGAS"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
