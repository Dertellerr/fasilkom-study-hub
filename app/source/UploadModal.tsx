"use client";

import { useRouter } from "next/navigation";
import {
  useEffect,
  useRef,
  useState,
  type DragEvent,
  type FormEvent,
} from "react";
import { ChipSelect, ChipTabs } from "../components/Controls";
import { COLOR, FILE_COLOR } from "../data";
import { createMatkul, type Matkul } from "../lib/catatan";
import {
  MAX_SOURCE_BYTES,
  createSource,
  formatSize,
  typeOfFile,
  uploadSourceFile,
  type SourceAccess,
} from "../lib/sources";
import { generateGymSet } from "./gymSet";

type Step = "" | "simpan" | "unggah" | "ai";

const STEP_LABEL: Record<Exclude<Step, "">, string> = {
  simpan: "MENYIMPAN...",
  unggah: "MENGUNGGAH BERKAS...",
  ai: "AI MEMBUAT SOAL...",
};

// Form unggah source ke akun yang sedang login. Berkas asli tersimpan di
// database; teks materinya diambil otomatis dari PDF/DOCX/PPTX.
export default function UploadModal({
  username,
  catalog,
  onCatalog,
  onClose,
}: {
  username: string;
  catalog: Matkul[];
  onCatalog: (m: Matkul) => void;
  onClose: () => void;
}) {
  const router = useRouter();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [matkulId, setMatkulId] = useState(String(catalog[0]?.id ?? ""));
  const [newMatkul, setNewMatkul] = useState<string | null>(null);
  const [addingMatkul, setAddingMatkul] = useState(false);
  const [access, setAccess] = useState<SourceAccess>("PRIVAT");
  const [file, setFile] = useState<File | null>(null);
  const [content, setContent] = useState("");
  const [autoAi, setAutoAi] = useState(false);
  const [step, setStep] = useState<Step>("");
  const [error, setError] = useState("");
  const [savedId, setSavedId] = useState<number | null>(null);
  const [drag, setDrag] = useState(false);

  const fileType = file ? (typeOfFile(file.name) ?? "PDF") : "TEKS";
  const busy = step !== "";

  // Buka sebagai dialog modal (fokus terkunci di dalam, Esc menutup).
  useEffect(() => {
    const d = dialogRef.current;
    if (d && !d.open) d.showModal();
  }, []);

  function pickFile(f: File | undefined) {
    if (!f) return;
    if (f.size > MAX_SOURCE_BYTES) {
      setError("Ukuran berkas maksimal 25 MB.");
      return;
    }
    if (f.size === 0) {
      setError("Berkas kosong.");
      return;
    }
    setError("");
    setFile(f);
    if (!title.trim())
      setTitle(
        f.name
          .replace(/\.[^.]+$/, "")
          .replace(/[-_]+/g, " ")
          .slice(0, 120),
      );
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDrag(false);
    pickFile(e.dataTransfer.files[0]);
  }

  async function addMatkul() {
    const name = (newMatkul ?? "").trim();
    if (!name) return;
    setError("");
    setAddingMatkul(true);
    try {
      const m = await createMatkul(name);
      onCatalog(m);
      setMatkulId(String(m.id));
      setNewMatkul(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAddingMatkul(false);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!title.trim()) return setError("Judul wajib diisi.");
    if (!matkulId) return setError("Pilih mata kuliah dulu.");
    if (!file && !content.trim()) {
      return setError("Pilih berkas atau tempel isi materinya.");
    }
    setError("");

    // 1) Simpan data source (sekali saja walau langkah berikutnya diulang).
    let id = savedId;
    if (id === null) {
      setStep("simpan");
      try {
        const src = await createSource({
          title: title.trim(),
          matkulId: Number(matkulId),
          type: fileType,
          access,
          content: content.trim(),
        });
        id = src.id;
        setSavedId(id);
      } catch (err) {
        setStep("");
        return setError((err as Error).message);
      }
    }

    // 2) Unggah berkas; backend mengisi teks materi dari berkasnya.
    let src;
    if (file) {
      setStep("unggah");
      try {
        src = await uploadSourceFile(id, file, file.name);
      } catch (err) {
        setStep("");
        return setError(
          `Source tersimpan, tapi berkas gagal diunggah: ${(err as Error).message}`,
        );
      }
    }

    // 3) Opsional: soal Gym dengan AI.
    if (autoAi) {
      setStep("ai");
      try {
        await generateGymSet(id, src);
      } catch (err) {
        setStep("");
        return setError(
          `Source tersimpan, tapi soal belum dibuat: ${(err as Error).message} Kamu bisa membuatnya nanti dari halaman source.`,
        );
      }
    }
    router.push(`/source/${id}`);
  }

  const done = savedId !== null && !busy && !!error;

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
            disabled={busy}
            onClick={() => dialogRef.current?.close()}
          >
            X
          </button>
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
          {file ? (
            <p>
              <span
                className="sp-chip sp-fs14"
                style={{ background: FILE_COLOR[fileType] }}
              >
                {fileType}
              </span>{" "}
              {file.name} · {formatSize(file.size)}
            </p>
          ) : (
            <p>
              Seret berkas ke sini (PDF, DOCX, PPTX, ZIP, TXT · maks. 25 MB),
              atau
            </p>
          )}
          <button
            type="button"
            className="sp-btn sp-btn-sm sp-white"
            disabled={busy || savedId !== null}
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
            accept=".pdf,.doc,.docx,.ppt,.pptx,.zip,.rar,.txt,.md"
            onChange={(e) => {
              pickFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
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
          disabled={savedId !== null}
          onChange={(e) => setTitle(e.target.value)}
        />

        <div className="su-row">
          <div className="su-col">
            <span className="sp-label">MATKUL</span>
            <div className="sp-row sp-row-tight su-matkul">
              <ChipSelect
                label="Mata kuliah"
                options={catalog.map((m) => ({
                  value: String(m.id),
                  label: m.name,
                }))}
                value={matkulId}
                onChange={setMatkulId}
              />
              <button
                type="button"
                className="sp-chip sp-chip-btn sp-fs14 sp-white"
                aria-expanded={newMatkul !== null}
                disabled={busy || savedId !== null}
                onClick={() => setNewMatkul(newMatkul === null ? "" : null)}
              >
                + MATKUL BARU
              </button>
            </div>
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

        {newMatkul !== null && (
          <div className="sp-row sp-row-tight su-matkul">
            <label className="sp-visually-hidden" htmlFor="su-matkul-baru">
              Nama mata kuliah baru
            </label>
            <input
              id="su-matkul-baru"
              className="sp-input su-input su-grow"
              placeholder="mis. MPK Agama Islam"
              value={newMatkul}
              maxLength={60}
              autoFocus
              onChange={(e) => setNewMatkul(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void addMatkul();
                }
              }}
            />
            <button
              type="button"
              className="sp-btn sp-btn-sm sp-white"
              onClick={() => setNewMatkul(null)}
            >
              BATAL
            </button>
            <button
              type="button"
              className="sp-btn sp-btn-sm sp-hot"
              disabled={!newMatkul.trim() || addingMatkul}
              onClick={addMatkul}
            >
              {addingMatkul ? "MENYIMPAN..." : "TAMBAH"}
            </button>
          </div>
        )}

        <label className="sp-label" htmlFor="su-isi">
          ISI MATERI (opsional)
        </label>
        <textarea
          id="su-isi"
          className="sp-input su-textarea"
          value={content}
          maxLength={200000}
          disabled={savedId !== null}
          placeholder={
            file
              ? "Kosongkan: teks diambil otomatis dari berkas. Isi hanya kalau berkasnya hasil scan / tidak terbaca."
              : "Tempel teks materinya di sini kalau tidak mengunggah berkas."
          }
          onChange={(e) => setContent(e.target.value)}
        />

        <label className="su-check">
          <input
            type="checkbox"
            checked={autoAi}
            disabled={busy}
            onChange={(e) => setAutoAi(e.target.checked)}
          />
          <span>
            <strong>Buatkan soal Gym otomatis dengan AI dari source ini</strong>
            <br />
            Butuh kunci API AI (OPENROUTER_API_KEY). Soal juga bisa dibuat nanti
            atau diimpor dari berkas JSON di
          </span>
        </label>

        <p className="sp-error" role="alert">
          {error}
        </p>

        <div className="gs-actions">
          {done ? (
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
              disabled={busy}
              onClick={() => dialogRef.current?.close()}
            >
              BATAL
            </button>
          )}
          <div className="sp-spacer" />
          <button
            type="submit"
            className="sp-btn sp-btn-lg sp-hot"
            disabled={busy}
          >
            {busy ? STEP_LABEL[step] : done ? "COBA LAGI >" : "UNGGAH >"}
          </button>
        </div>
        <p className="sp-hint">Tersimpan di akun {username}.</p>
      </form>
    </dialog>
  );
}
