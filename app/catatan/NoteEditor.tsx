"use client";

import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { ChipSelect } from "../components/Controls";
import { COLOR, NOTE_COLUMNS, type NoteKind } from "../data";
import {
  MAX_ATTACHMENTS_PER_NOTE,
  MAX_ATTACHMENT_BYTES,
  createMatkul,
  createNote,
  createPertemuan,
  deleteAttachment,
  deleteNote,
  fetchAttachmentBlob,
  saveBlobAs,
  updateNote,
  uploadAttachment,
  type Matkul,
  type Note,
} from "../lib/catatan";
import { now } from "../lib/store";
import { formatDuration, matkulOptions, pertemuanOptions } from "./shared";

const audioExt = (mime: string) =>
  mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : "webm";

// Lampiran di editor: sudah di server (serverId) atau baru, masih di memori
// (blob) dan diunggah saat SIMPAN.
type Item = {
  key: string;
  kind: "file" | "audio";
  name: string;
  duration: number | null;
  serverId?: number;
  blob?: Blob;
};

let itemSeq = 0;
const itemKey = () => `i${++itemSeq}`;

export default function NoteEditor({
  username,
  note,
  kind: initialKind,
  catalog,
  matkulId: initialMatkul,
  pertemuanId: initialPertemuan,
  onCatalog,
  onClose,
  onSaved,
}: {
  username: string;
  note?: Note;
  kind: NoteKind | null;
  catalog: Matkul[];
  matkulId: number;
  pertemuanId: number;
  onCatalog: (m: Matkul) => void;
  onClose: () => void;
  onSaved: (n: Note) => void;
}) {
  const [matkulId, setMatkulId] = useState(note?.matkulId ?? initialMatkul);
  const [pertemuanId, setPertemuanId] = useState(note?.pertemuanId ?? initialPertemuan);
  const [kind, setKind] = useState<NoteKind | null>(initialKind);
  const [title, setTitle] = useState(note?.title ?? "");
  const [text, setText] = useState(note?.body ?? "");
  // id catatan di server; terisi setelah simpan pertama walau ada lampiran gagal.
  const [savedId, setSavedId] = useState<number | null>(note?.id ?? null);
  const [items, setItems] = useState<Item[]>(
    () =>
      note?.attachments.map((a) => ({
        key: `s${a.id}`,
        kind: a.kind,
        name: a.filename,
        duration: a.durationSeconds,
        serverId: a.id,
      })) ?? [],
  );
  const [removed, setRemoved] = useState<number[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "save" | "delete" | "catalog">("");
  const [newMatkul, setNewMatkul] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [recSec, setRecSec] = useState(0);
  const [playing, setPlaying] = useState<string | null>(null);

  const textRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const timerRef = useRef<number | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);

  const matkul = catalog.find((m) => m.id === matkulId);

  // Bersihkan mikrofon, timer, dan audio saat editor ditutup.
  useEffect(
    () => () => {
      const rec = recRef.current;
      if (rec && rec.state !== "inactive") {
        rec.onstop = null;
        rec.stop();
      }
      streamRef.current?.getTracks().forEach((t) => t.stop());
      if (timerRef.current) window.clearInterval(timerRef.current);
      audioRef.current?.pause();
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    },
    [],
  );

  /* ---------- Lokasi: matkul & pertemuan ---------- */

  function pickMatkul(id: string) {
    const m = catalog.find((x) => String(x.id) === id);
    const last = m?.pertemuan.at(-1);
    if (!m || !last) return;
    setMatkulId(m.id);
    setPertemuanId(last.id);
  }

  async function addMatkul(e: FormEvent) {
    e.preventDefault();
    const name = (newMatkul ?? "").trim();
    if (!name) return;
    setError("");
    setBusy("catalog");
    try {
      const m = await createMatkul(name);
      onCatalog(m);
      setMatkulId(m.id);
      setPertemuanId(m.pertemuan.at(-1)?.id ?? 0);
      setNewMatkul(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy("");
    }
  }

  async function addPertemuan() {
    if (!matkul) return;
    setError("");
    setBusy("catalog");
    try {
      const m = await createPertemuan(matkul.id);
      onCatalog(m);
      setPertemuanId(m.pertemuan.at(-1)?.id ?? pertemuanId);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy("");
    }
  }

  /* ---------- Teks ---------- */

  // Bungkus teks terpilih dengan penanda sederhana (B, I, KODE) atau
  // jadikan baris terpilih sebagai daftar.
  function format(kindOf: "bold" | "italic" | "list" | "code") {
    const el = textRef.current;
    if (!el) return;
    const { selectionStart: a, selectionEnd: b } = el;
    const picked = text.slice(a, b);
    let insert: string;
    if (kindOf === "list") {
      insert = (picked || "")
        .split("\n")
        .map((l) => (l.startsWith("- ") ? l : `- ${l}`))
        .join("\n");
    } else {
      const mark = kindOf === "bold" ? "**" : kindOf === "italic" ? "_" : "`";
      insert = `${mark}${picked}${mark}`;
    }
    const next = text.slice(0, a) + insert + text.slice(b);
    setText(next);
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(a + insert.length, a + insert.length);
    });
  }

  /* ---------- Lampiran berkas ---------- */

  function addFiles(e: ChangeEvent<HTMLInputElement>) {
    const files = [...(e.target.files ?? [])];
    e.target.value = "";
    setError("");
    const room = MAX_ATTACHMENTS_PER_NOTE - items.length;
    const accepted: Item[] = [];
    const skipped: string[] = [];
    for (const f of files) {
      if (f.size > MAX_ATTACHMENT_BYTES) skipped.push(`"${f.name}" lebih dari 10 MB`);
      else if (f.size === 0) skipped.push(`"${f.name}" kosong`);
      else if (accepted.length >= room) skipped.push(`"${f.name}" melebihi ${MAX_ATTACHMENTS_PER_NOTE} lampiran`);
      else accepted.push({ key: itemKey(), kind: "file", name: f.name, duration: null, blob: f });
    }
    if (skipped.length) setError(`${skipped.join(", ")}: tidak dilampirkan.`);
    if (accepted.length) setItems((list) => [...list, ...accepted]);
  }

  function removeItem(item: Item) {
    if (playing === item.key) stopAudio();
    if (item.serverId) setRemoved((r) => [...r, item.serverId!]);
    setItems((list) => list.filter((x) => x.key !== item.key));
  }

  async function blobOf(item: Item): Promise<Blob> {
    if (item.blob) return item.blob;
    return fetchAttachmentBlob(item.serverId!);
  }

  function download(item: Item) {
    setError("");
    blobOf(item)
      .then((b) => saveBlobAs(b, item.name))
      .catch((e: Error) => setError(e.message));
  }

  /* ---------- Rekam suara ---------- */

  async function startRecording() {
    setError("");
    if (items.length >= MAX_ATTACHMENTS_PER_NOTE) {
      setError(`Maksimal ${MAX_ATTACHMENTS_PER_NOTE} lampiran per catatan.`);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Browser ini tidak mendukung rekam suara.");
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError("Mikrofon tidak bisa dipakai. Izinkan akses mikrofon di browser lalu coba lagi.");
      return;
    }
    const rec = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    const startedAt = now();
    rec.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data);
    };
    rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      const mime = rec.mimeType || "audio/webm";
      const blob = new Blob(chunks, { type: mime });
      const duration = Math.max(1, Math.round((now() - startedAt) / 1000));
      if (blob.size > MAX_ATTACHMENT_BYTES) {
        setError("Rekaman lebih dari 10 MB, tidak dilampirkan. Rekam lebih singkat.");
        return;
      }
      setItems((list) => {
        const n = list.filter((x) => x.kind === "audio").length + 1;
        return [
          ...list,
          { key: itemKey(), kind: "audio", name: `rekaman-${n}.${audioExt(mime)}`, duration, blob },
        ];
      });
    };
    recRef.current = rec;
    streamRef.current = stream;
    rec.start();
    setRecSec(0);
    setRecording(true);
    timerRef.current = window.setInterval(
      () => setRecSec(Math.floor((now() - startedAt) / 1000)),
      250,
    );
  }

  function stopRecording() {
    if (timerRef.current) window.clearInterval(timerRef.current);
    timerRef.current = null;
    recRef.current?.stop();
    setRecording(false);
  }

  function stopAudio() {
    audioRef.current?.pause();
    audioRef.current = null;
    if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
    audioUrlRef.current = null;
    setPlaying(null);
  }

  async function togglePlay(item: Item) {
    if (playing === item.key) return stopAudio();
    stopAudio();
    setError("");
    let blob: Blob;
    try {
      blob = await blobOf(item);
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.onended = stopAudio;
    audioRef.current = audio;
    audioUrlRef.current = url;
    try {
      await audio.play();
      setPlaying(item.key);
    } catch {
      stopAudio();
      setError("Rekaman tidak bisa diputar.");
    }
  }

  /* ---------- Simpan / batal / hapus ---------- */

  async function save() {
    if (recording) {
      setError("Hentikan rekaman dulu sebelum menyimpan.");
      return;
    }
    if (!kind) {
      setError("Pilih sub dulu: CONSIDER, QUESTION, MATERI DIPAHAMI, atau MATERI LOSS.");
      return;
    }
    const cleanTitle = title.trim();
    const cleanText = text.trim();
    if (!cleanTitle && !cleanText && items.length === 0) {
      setError("Catatan masih kosong.");
      return;
    }
    setError("");
    setBusy("save");
    const input = {
      matkulId,
      pertemuanId,
      kind,
      // Catatan berisi lampiran saja tetap butuh judul di papan.
      title: cleanTitle || (cleanText ? "" : items[0].name.replace(/\.[^.]+$/, "")),
      body: cleanText,
    };

    let saved: Note;
    try {
      saved = savedId ? await updateNote(savedId, input) : await createNote(input);
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
      return;
    }
    setSavedId(saved.id);

    // Lampiran: hapus yang dibuang, unggah yang baru. Yang gagal tetap di
    // daftar supaya bisa dicoba lagi dengan SIMPAN.
    const failures: string[] = [];
    const stillRemoved: number[] = [];
    for (const id of removed) {
      try {
        await deleteAttachment(id);
      } catch (e) {
        if ((e as { status?: number }).status !== 404) stillRemoved.push(id);
      }
    }
    setRemoved(stillRemoved);

    for (const item of items) {
      if (item.serverId || !item.blob) continue;
      try {
        const a = await uploadAttachment(saved.id, item.blob, {
          kind: item.kind,
          name: item.name,
          duration: item.duration,
        });
        setItems((list) =>
          list.map((x) => (x.key === item.key ? { ...x, serverId: a.id, blob: undefined, name: a.filename } : x)),
        );
      } catch (e) {
        failures.push(`${item.name}: ${(e as Error).message}`);
      }
    }
    setBusy("");

    if (failures.length || stillRemoved.length) {
      setError(
        `Catatan tersimpan, tapi ada lampiran yang gagal. ${failures.join(" ")}${
          stillRemoved.length ? " Lampiran lama gagal dihapus." : ""
        } Tekan SIMPAN untuk mencoba lagi.`,
      );
      return;
    }
    onSaved(saved);
  }

  async function remove() {
    if (!savedId || !window.confirm("Hapus catatan ini beserta lampirannya?")) return;
    setError("");
    setBusy("delete");
    try {
      await deleteNote(savedId);
      onClose();
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  const locked = busy !== "" || recording;

  return (
    <section className="ct-editor" aria-labelledby="ct-editor-title">
      <div className="ct-editor-head">
        <h2 id="ct-editor-title" className="sp-panel-title">
          {note ? "UBAH CATATAN" : "CATATAN BARU"}
        </h2>
        <div className="sp-spacer" />
        <button type="button" className="sp-btn sp-btn-sm sp-paper" onClick={onClose}>
          &lt; KEMBALI KE PAPAN
        </button>
      </div>

      <div className="ct-dir">
        <span className="ct-label">SIMPAN KE:</span>
        <ChipSelect
          label="Mata kuliah"
          options={matkulOptions(catalog)}
          value={String(matkulId)}
          onChange={pickMatkul}
        />
        <button
          type="button"
          className="sp-chip sp-chip-btn sp-fs14 sp-white"
          aria-expanded={newMatkul !== null}
          disabled={busy === "catalog"}
          onClick={() => setNewMatkul(newMatkul === null ? "" : null)}
        >
          + MATKUL BARU
        </button>
        <span aria-hidden="true">/</span>
        <ChipSelect
          label="Pertemuan"
          options={pertemuanOptions(matkul)}
          value={String(pertemuanId)}
          onChange={(id) => setPertemuanId(Number(id))}
        />
        <button
          type="button"
          className="sp-chip sp-chip-btn sp-fs14 sp-white"
          disabled={busy === "catalog" || !matkul}
          onClick={addPertemuan}
        >
          + PERTEMUAN BARU
        </button>
        <span aria-hidden="true">/</span>
        <div className="sp-tabs ct-subs" role="group" aria-label="Sub catatan">
          {NOTE_COLUMNS.map((c) => (
            <button
              key={c.id}
              type="button"
              className="sp-chip sp-chip-btn sp-fs14"
              aria-pressed={kind === c.id}
              style={{ background: kind === c.id ? COLOR.apricot : "#fff" }}
              onClick={() => setKind(c.id)}
            >
              {c.label}
            </button>
          ))}
        </div>
      </div>

      {newMatkul !== null && (
        <form className="ct-dir" onSubmit={addMatkul}>
          <label className="ct-label" htmlFor="ct-matkul-baru">
            MATKUL BARU:
          </label>
          <input
            id="ct-matkul-baru"
            className="sp-input"
            placeholder="mis. Struktur Data"
            value={newMatkul}
            maxLength={60}
            autoFocus
            onChange={(e) => setNewMatkul(e.target.value)}
          />
          <button type="button" className="sp-btn sp-btn-sm sp-white" onClick={() => setNewMatkul(null)}>
            BATAL
          </button>
          <button
            type="submit"
            className="sp-btn sp-btn-sm sp-hot"
            disabled={!newMatkul.trim() || busy === "catalog"}
          >
            {busy === "catalog" ? "MENYIMPAN..." : "TAMBAH MATKUL"}
          </button>
        </form>
      )}

      <p className="sp-hint">
        {kind
          ? "Dari + TAMBAH, sub sudah terpilih otomatis. Kamu tetap bisa memindahkannya."
          : "Pilih sub dulu supaya catatan masuk ke tempat yang tepat."}
      </p>

      <label className="sp-visually-hidden" htmlFor="ct-judul">
        Judul catatan
      </label>
      <input
        id="ct-judul"
        className="sp-input ct-title-input"
        placeholder="Judul catatan"
        value={title}
        maxLength={140}
        onChange={(e) => setTitle(e.target.value)}
      />

      <div className="ct-toolbar" role="toolbar" aria-label="Format teks">
        <button type="button" className="sp-chip sp-chip-btn sp-fs14 sp-white" onClick={() => format("bold")}>
          <b>B</b>
          <span className="sp-visually-hidden"> tebal</span>
        </button>
        <button type="button" className="sp-chip sp-chip-btn sp-fs14 sp-white" onClick={() => format("italic")}>
          <i>I</i>
          <span className="sp-visually-hidden"> miring</span>
        </button>
        <button type="button" className="sp-chip sp-chip-btn sp-fs14 sp-white" onClick={() => format("list")}>
          LIST
        </button>
        <button type="button" className="sp-chip sp-chip-btn sp-fs14 sp-white" onClick={() => format("code")}>
          KODE
        </button>
      </div>
      <label className="sp-visually-hidden" htmlFor="ct-isi">
        Isi catatan
      </label>
      <textarea
        id="ct-isi"
        ref={textRef}
        className="sp-input ct-textarea"
        placeholder="Tulis catatan perkuliahan di sini..."
        value={text}
        maxLength={20000}
        onChange={(e) => setText(e.target.value)}
      />

      <div className="ct-attach">
        <span className="ct-label">LAMPIRAN:</span>
        <button
          type="button"
          className="sp-btn sp-btn-sm sp-white"
          disabled={busy !== ""}
          onClick={() => fileRef.current?.click()}
        >
          + FILE
        </button>
        <input
          ref={fileRef}
          type="file"
          multiple
          className="sp-visually-hidden"
          tabIndex={-1}
          aria-label="Pilih berkas lampiran"
          onChange={addFiles}
        />
        {recording ? (
          <button type="button" className="sp-btn sp-btn-sm ct-rec" onClick={stopRecording}>
            <span className="ct-rec-dot" aria-hidden="true" />
            BERHENTI · {formatDuration(recSec)}
          </button>
        ) : (
          <button
            type="button"
            className="sp-btn sp-btn-sm sp-white"
            disabled={busy !== ""}
            onClick={startRecording}
          >
            REKAM SUARA
          </button>
        )}
        {items.map((a) => (
          <span
            key={a.key}
            className="sp-chip sp-fs14 ct-att"
            style={{ background: a.kind === "audio" ? "#ffe1e1" : COLOR.paper }}
          >
            {a.kind === "audio" ? (
              <>
                SUARA {a.name.replace(/\.[^.]+$/, "")} · {formatDuration(a.duration ?? 0)}
                <button type="button" className="ct-att-btn" onClick={() => togglePlay(a)}>
                  {playing === a.key ? "STOP" : "PUTAR"}
                </button>
              </>
            ) : (
              <button
                type="button"
                className="ct-att-btn ct-att-name"
                title="Unduh"
                onClick={() => download(a)}
              >
                FILE: {a.name}
              </button>
            )}
            <button
              type="button"
              className="ct-att-btn"
              aria-label={`Hapus lampiran ${a.name}`}
              disabled={busy !== ""}
              onClick={() => removeItem(a)}
            >
              x
            </button>
          </span>
        ))}
      </div>

      <p className="sp-error" role="alert">
        {error}
      </p>

      <div className="gs-actions">
        <span className="sp-hint">
          Tersimpan di akun {username}. Lampiran maks. 10 MB per berkas.
        </span>
        <div className="sp-spacer" />
        {savedId && (
          <button
            type="button"
            className="sp-btn sp-btn-sm sp-white"
            disabled={locked}
            onClick={remove}
          >
            {busy === "delete" ? "MENGHAPUS..." : "HAPUS"}
          </button>
        )}
        <button type="button" className="sp-btn sp-btn-sm sp-paper" disabled={busy === "save"} onClick={onClose}>
          BATAL
        </button>
        <button type="button" className="sp-btn sp-btn-lg sp-hot" disabled={locked} onClick={save}>
          {busy === "save" ? "MENYIMPAN..." : "SIMPAN"}
        </button>
      </div>
    </section>
  );
}
