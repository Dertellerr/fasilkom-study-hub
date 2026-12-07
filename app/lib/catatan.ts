// Klien REST untuk Catatan Kuliah. Semua data tersimpan di backend per akun
// SSO (cookie sesi ikut terkirim), bukan di browser.

import type { NoteKind } from "../data";
import { apiUrl } from "./api";

export type Pertemuan = { id: number; number: number; title: string | null };

export type Matkul = {
  id: number;
  code: string; // mis. "kalkulus1", dipakai Gym untuk MATERI LOSS
  name: string;
  pertemuan: Pertemuan[];
};

export type Attachment = {
  id: number;
  kind: "file" | "audio";
  filename: string;
  mime: string;
  size: number;
  durationSeconds: number | null;
};

export type Note = {
  id: number;
  matkulId: number;
  pertemuanId: number;
  kind: NoteKind;
  title: string;
  body: string;
  attachments: Attachment[];
  createdAt: string;
  updatedAt: string;
};

export type Sticky = { id: number; text: string; color: string; createdAt: string };

export const STICKY_COLORS = ["#ffe08a", "#ffc099", "#fff5eb", "#ffb45c"];

export const MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024;
export const MAX_ATTACHMENTS_PER_NOTE = 10;

export class CatatanError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function errorFrom(res: Response): Promise<CatatanError> {
  if (res.status === 401) {
    return new CatatanError(401, "Sesi berakhir. Masuk lagi untuk melanjutkan.");
  }
  let message = "Permintaan gagal. Coba lagi.";
  try {
    const data = (await res.json()) as { detail?: unknown };
    const detail = data.detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      message = String((detail as { message: unknown }).message);
    } else if (Array.isArray(detail)) {
      message = "Isian tidak valid. Periksa lagi lalu simpan.";
    }
  } catch {
    // Badan respons bukan JSON: pakai pesan umum.
  }
  return new CatatanError(res.status, message);
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(apiUrl(`/catatan${path}`), {
      ...init,
      credentials: "include",
      cache: "no-store",
    });
  } catch {
    throw new CatatanError(
      0,
      "Server catatan tidak bisa dihubungi. Pastikan backend berjalan.",
    );
  }
  if (!res.ok) throw await errorFrom(res);
  return res;
}

async function json<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await send(path, {
    method,
    headers:
      body === undefined
        ? { Accept: "application/json" }
        : { Accept: "application/json", "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return (await res.json()) as T;
}

/* ---------- Mata kuliah & pertemuan ---------- */

export const listMatkul = () =>
  json<{ matkul: Matkul[] }>("/matkul").then((r) => r.matkul);

export const createMatkul = (name: string) =>
  json<Matkul>("/matkul", "POST", { name });

// Tanpa nomor = pertemuan berikutnya.
export const createPertemuan = (matkulId: number) =>
  json<Matkul>(`/matkul/${matkulId}/pertemuan`, "POST", {});

/* ---------- Item catatan ---------- */

export type NoteInput = {
  matkulId: number;
  pertemuanId: number;
  kind: NoteKind;
  title: string;
  body: string;
};

export const listNotes = (pertemuanId: number) =>
  json<{ notes: Note[] }>(`/notes?pertemuanId=${pertemuanId}`).then((r) => r.notes);

export const createNote = (input: NoteInput) => json<Note>("/notes", "POST", input);

export const updateNote = (id: number, input: Partial<NoteInput>) =>
  json<Note>(`/notes/${id}`, "PATCH", input);

export const deleteNote = (id: number) =>
  json<{ ok: boolean }>(`/notes/${id}`, "DELETE");

/* ---------- Lampiran ---------- */

export async function uploadAttachment(
  noteId: number,
  blob: Blob,
  meta: { kind: "file" | "audio"; name: string; duration?: number | null },
): Promise<Attachment> {
  const params = new URLSearchParams({ kind: meta.kind });
  if (meta.duration != null) params.set("duration", String(meta.duration));
  const res = await send(`/notes/${noteId}/attachments?${params}`, {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": blob.type || "application/octet-stream",
      // Header HTTP hanya boleh ASCII; backend men-decode ulang.
      "X-File-Name": encodeURIComponent(meta.name),
    },
    body: blob,
  });
  return (await res.json()) as Attachment;
}

export const deleteAttachment = (id: number) =>
  json<{ ok: boolean }>(`/attachments/${id}`, "DELETE");

export async function fetchAttachmentBlob(id: number): Promise<Blob> {
  return (await send(`/attachments/${id}`)).blob();
}

// Unduh blob (dari server atau yang belum diunggah) sebagai berkas.
export function saveBlobAs(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function downloadAttachment(a: Pick<Attachment, "id" | "filename">) {
  saveBlobAs(await fetchAttachmentBlob(a.id), a.filename);
}

/* ---------- Sticky note ---------- */

export const listStickies = () =>
  json<{ stickies: Sticky[] }>("/stickies").then((r) => r.stickies);

export const createSticky = (text: string, color: string) =>
  json<Sticky>("/stickies", "POST", { text, color });

export const deleteSticky = (id: number) =>
  json<{ ok: boolean }>(`/stickies/${id}`, "DELETE");

/* ---------- Dipakai Gym ---------- */

// Tambahkan materi yang belum dikuasai ke kolom MATERI LOSS pada pertemuan
// terakhir mata kuliah set latihan itu.
export async function addLossNote(matkulCode: string, title: string, body: string) {
  const matkul = (await listMatkul()).find((m) => m.code === matkulCode);
  const pertemuan = matkul?.pertemuan.at(-1);
  if (!matkul || !pertemuan) {
    throw new CatatanError(404, "Mata kuliah ini belum ada di Catatan Kuliah-mu.");
  }
  return createNote({
    matkulId: matkul.id,
    pertemuanId: pertemuan.id,
    kind: "loss",
    title: title.slice(0, 140),
    body: body.slice(0, 20_000),
  });
}
