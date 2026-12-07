"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { ChipTabs } from "../components/Controls";
import { COLOR, MATKUL, type FileType, type MatkulId, type SourceItem } from "../data";
import { userSourceInfo } from "../lib/sources";
import {
  generateAiSet,
  newId,
  now,
  putBlob,
  saveUserSource,
  type UserSource,
} from "../lib/store";

const TYPES: FileType[] = ["PDF", "DOCX", "PPT", "ZIP"];
const MAX_FILE = 50 * 1024 * 1024;

// Tebak tipe dari nama berkas.
function typeOf(name: string): FileType | null {
  const ext = name.split(".").pop()?.toLowerCase();
  if (ext === "pdf") return "PDF";
  if (ext === "doc" || ext === "docx") return "DOCX";
  if (ext === "ppt" || ext === "pptx") return "PPT";
  if (ext === "zip" || ext === "rar") return "ZIP";
  return null;
}

export default function UploadModal({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [matkul, setMatkul] = useState<MatkulId>("kalkulus1");
  const [type, setType] = useState<FileType>("PDF");
  const [access, setAccess] = useState<SourceItem["access"]>("PRIVAT");
  const [file, setFile] = useState<File | null>(null);
  const [content, setContent] = useState("");
  const [autoAi, setAutoAi] = useState(true);
  const [busy, setBusy] = useState<"" | "upload" | "ai">("");
  const [error, setError] = useState("");
  const [savedId, setSavedId] = useState("");
  const [drag, setDrag] = useState(false);

  // Buka sebagai dialog modal (fokus terkunci di dalam, Esc menutup).
  useEffect(() => {
    const d = dialogRef.current;
    if (d && !d.open) d.showModal();
  }, []);

  function pickFile(f: File | undefined) {
    if (!f) return;
    if (f.size > MAX_FILE) {
      setError("Ukuran berkas maksimal 50 MB.");
      return;
    }
    setError("");
    setFile(f);
    const t = typeOf(f.name);
    if (t) setType(t);
    if (!title.trim()) setTitle(f.name.replace(/\.[^.]+$/, "").replace(/[-_]+/g, " "));
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDrag(false);
    pickFile(e.dataTransfer.files[0]);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!title.trim()) {
      setError("Judul wajib diisi.");
      return;
    }
    setError("");
    setBusy("upload");
    const id = newId("u");
    const stamp = now();
    const src: UserSource = {
      id,
      title: title.trim(),
      matkul,
      type,
      access,
      content: content.trim(),
      date: new Date(stamp).toLocaleDateString("id-ID", {
        day: "numeric",
        month: "short",
        year: "numeric",
      }),
      createdAt: stamp,
      updatedAt: stamp,
    };
    if (file) {
      try {
        await putBlob(id, file);
        src.fileId = id;
        src.fileName = file.name;
      } catch {
        setBusy("");
        setError("Berkas gagal disimpan di browser. Coba berkas yang lebih kecil.");
        return;
      }
    }
    saveUserSource(src);
    setSavedId(id);

    if (autoAi) {
      setBusy("ai");
      try {
        await generateAiSet(userSourceInfo(src));
      } catch (err) {
        setBusy("");
        setError(
          `Source tersimpan, tapi soal belum dibuat: ${(err as Error).message} Kamu bisa membuatnya nanti dari halaman source.`,
        );
        return;
      }
    }
    router.push(`/source/${id}`);
  }

  return (
    <dialog
      ref={dialogRef}
      className="su-dialog"
      aria-labelledby="su-title"
      onClose={onClose}
      onCancel={(e) => {
        if (busy) e.preventDefault();
      }}
    >
      <form className="su-form" onSubmit={submit}>
        <div className="su-head">
          <h2 id="su-title" className="sp-panel-title">
            UNGGAH SOURCE
          </h2>
          <div className="sp-spacer" />
          <button
            type="button"
            className="sp-btn sp-btn-sm sp-white su-x"
            aria-label="Tutup"
            disabled={!!busy}
            onClick={() => dialogRef.current?.close()}
          >
            X
          </button>
        </div>

        <label className="sp-label" htmlFor="su-judul">
          JUDUL
        </label>
        <input
          id="su-judul"
          className="sp-input su-input"
          value={title}
          maxLength={120}
          placeholder="mis. Rangkuman Pertemuan 5 Kalkulus"
          onChange={(e) => setTitle(e.target.value)}
        />

        <span className="sp-label">MATKUL</span>
        <ChipTabs
          label="Mata kuliah"
          size={18}
          options={MATKUL.map((m) => ({ value: m.id, label: m.label }))}
          value={matkul}
          onChange={setMatkul}
          activeColor={COLOR.apricot}
        />

        <div className="su-row">
          <div className="su-col">
            <span className="sp-label">TIPE</span>
            <ChipTabs
              label="Tipe file"
              size={18}
              options={TYPES.map((t) => ({ value: t, label: t }))}
              value={type}
              onChange={setType}
              activeColor={COLOR.apricot}
            />
          </div>
          <div className="su-col">
            <span className="sp-label">AKSES</span>
            <ChipTabs
              label="Akses"
              size={18}
              options={[
                { value: "PRIVAT", label: "PRIVAT" },
                { value: "PUBLIK", label: "PUBLIK" },
              ]}
              value={access}
              onChange={setAccess}
              activeColor={COLOR.apricot}
            />
          </div>
        </div>

        <span className="sp-label">FILE</span>
        <div
          className={`su-drop${drag ? " su-drag" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={onDrop}
        >
          <p>{file ? file.name : "Seret berkas ke sini, atau"}</p>
          <button
            type="button"
            className="sp-btn sp-btn-sm sp-white"
            onClick={() => fileRef.current?.click()}
          >
            {file ? "GANTI FILE" : "PILIH FILE"}
          </button>
          <input
            ref={fileRef}
            type="file"
            className="sp-visually-hidden"
            tabIndex={-1}
            aria-label="Pilih berkas source"
            accept=".pdf,.doc,.docx,.ppt,.pptx,.zip,.rar"
            onChange={(e) => pickFile(e.target.files?.[0])}
          />
        </div>

        <label className="sp-label" htmlFor="su-isi">
          ISI MATERI (opsional)
        </label>
        <textarea
          id="su-isi"
          className="sp-input su-textarea"
          value={content}
          maxLength={30000}
          placeholder="Tempel teks materinya di sini supaya AI bisa membaca dan membuat soal yang lebih tepat."
          onChange={(e) => setContent(e.target.value)}
        />

        <label className="su-check">
          <input type="checkbox" checked={autoAi} onChange={(e) => setAutoAi(e.target.checked)} />
          <span>
            <strong>Buatkan soal Gym otomatis dengan AI dari source ini</strong>
            <br />
            Soal baru muncul di halaman Soal / Gym dengan label DARI SOURCE.
          </span>
        </label>

        <p className="sp-error" role="alert">
          {error}
        </p>

        <div className="gs-actions">
          {savedId && !busy ? (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-paper"
              onClick={() => router.push(`/source/${savedId}`)}
            >
              BUKA SOURCE
            </button>
          ) : (
            <button
              type="button"
              className="sp-btn sp-btn-lg sp-paper"
              disabled={!!busy}
              onClick={() => dialogRef.current?.close()}
            >
              BATAL
            </button>
          )}
          <div className="sp-spacer" />
          <button
            type="submit"
            className="sp-btn sp-btn-lg sp-hot"
            disabled={!!busy || !!savedId}
          >
            {busy === "upload"
              ? "MENYIMPAN..."
              : busy === "ai"
                ? "AI MEMBUAT SOAL..."
                : "UNGGAH >"}
          </button>
        </div>
        <p className="sp-hint">Tersimpan di browser ini dulu (belum ke server).</p>
      </form>
    </dialog>
  );
}
