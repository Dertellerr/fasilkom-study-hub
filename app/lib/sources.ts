// Klien REST Source Terdahulu dan set soal Gym dari source. Semua data
// tersimpan di backend per akun SSO; mata kuliahnya sama dengan Catatan.

import type { Question } from "../gym/questions";
import { apiJson, apiSend, apiUpload, saveBlobAs } from "./http";

export type SourceType = "PDF" | "DOCX" | "PPT" | "ZIP" | "TEKS";
export type SourceAccess = "PRIVAT" | "PUBLIK";
export type MatkulRef = { id: number; code: string; name: string };

export type Source = {
  id: number;
  title: string;
  type: SourceType;
  access: SourceAccess;
  origin: "upload" | "scele";
  matkul: MatkulRef;
  content: string; // kosong di daftar; terisi saat dibuka
  file: { name: string; mime: string; size: number } | null;
  gymSet: { slug: string; title: string; questionCount: number; origin: "manual" | "ai" } | null;
  createdAt: string;
  updatedAt: string;
};

export type GymSetSummary = {
  slug: string;
  sourceId: number;
  sourceTitle: string;
  matkul: MatkulRef;
  title: string;
  level: string;
  origin: "manual" | "ai";
  questionCount: number;
  updatedAt: string;
};

export type GymSet = GymSetSummary & { questions: Question[] };

export const MAX_SOURCE_BYTES = 25 * 1024 * 1024;

export const SOURCE_TYPES: SourceType[] = ["PDF", "DOCX", "PPT", "ZIP", "TEKS"];

// Tebak tipe dari nama berkas.
export function typeOfFile(name: string): SourceType | null {
  const ext = name.split(".").pop()?.toLowerCase();
  if (ext === "pdf") return "PDF";
  if (ext === "doc" || ext === "docx") return "DOCX";
  if (ext === "ppt" || ext === "pptx") return "PPT";
  if (ext === "zip" || ext === "rar") return "ZIP";
  if (ext === "txt" || ext === "md") return "TEKS";
  return null;
}

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" });

export const formatSize = (bytes: number) =>
  bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`;

/* ---------- Source ---------- */

export const listSources = () =>
  apiJson<{ sources: Source[] }>("/sources").then((r) => r.sources);

export const getSource = (id: number) => apiJson<Source>(`/sources/${id}`);

export const createSource = (input: {
  title: string;
  matkulId: number;
  type: SourceType;
  access: SourceAccess;
  content: string;
}) => apiJson<Source>("/sources", "POST", input);

export const updateSource = (
  id: number,
  input: Partial<{ title: string; matkulId: number; access: SourceAccess; content: string }>,
) => apiJson<Source>(`/sources/${id}`, "PATCH", input);

export const deleteSource = (id: number) => apiJson<{ ok: boolean }>(`/sources/${id}`, "DELETE");

// Unggah berkas asli; backend mengisi teks materi otomatis bila masih kosong.
export const uploadSourceFile = (id: number, file: Blob, name: string) =>
  apiUpload<Source>(`/sources/${id}/file`, "PUT", file, name);

export async function downloadSourceFile(src: Pick<Source, "id" | "file">) {
  if (!src.file) return;
  const blob = await (await apiSend(`/sources/${src.id}/file`)).blob();
  saveBlobAs(blob, src.file.name);
}

export const isPdfSource = (src: Pick<Source, "file">) =>
  !!src.file && (src.file.mime === "application/pdf" || /\.pdf$/i.test(src.file.name));

// Ambil berkas PDF asli untuk ditampilkan di halaman (bukan diunduh). Hanya
// berkas yang benar-benar PDF (diawali %PDF-) yang dibuatkan URL blob.
export async function loadSourcePdfUrl(sourceId: number): Promise<string> {
  const buf = await (await apiSend(`/sources/${sourceId}/file`)).arrayBuffer();
  const head = new TextDecoder("latin1").decode(new Uint8Array(buf, 0, Math.min(5, buf.byteLength)));
  if (head !== "%PDF-") throw new Error("Berkas lampiran bukan PDF yang valid.");
  return URL.createObjectURL(new Blob([buf], { type: "application/pdf" }));
}

/* ---------- Sesi Chat Panda ---------- */

export type ChatMsg = { role: "user" | "assistant"; content: string };

export type SourceChat = {
  notes: string; // catatan baca AI, landasan setiap jawaban
  messages: ChatMsg[];
  readAt: string;
  updatedAt: string;
};

export const MAX_CHAT_MESSAGES = 100;

// null = Panda belum membaca source ini.
export async function getSourceChat(sourceId: number): Promise<SourceChat | null> {
  try {
    return await apiJson<SourceChat>(`/sources/${sourceId}/chat`);
  } catch (e) {
    if ((e as { status?: number }).status === 404) return null;
    throw e;
  }
}

// `notes` hanya diisi setelah membaca (ulang); tanpa notes = simpan riwayat saja.
export const saveSourceChat = (
  sourceId: number,
  input: { notes?: string; messages: ChatMsg[] },
) =>
  apiJson<SourceChat>(`/sources/${sourceId}/chat`, "PUT", {
    ...input,
    messages: input.messages
      .slice(-MAX_CHAT_MESSAGES)
      .map((m) => ({ role: m.role, content: m.content.slice(0, 8000) })),
  });

/* ---------- Set soal Gym ---------- */

export const gymSlug = (sourceId: number) => `source-${sourceId}`;

export function sourceIdFromSlug(slug: string): number | null {
  const m = /^source-(\d{1,9})$/.exec(slug);
  return m ? Number(m[1]) : null;
}

export const listGymSets = () =>
  apiJson<{ sets: GymSetSummary[] }>("/sources/gym/sets").then((r) => r.sets);

export const getGymSet = (sourceId: number) => apiJson<GymSet>(`/sources/${sourceId}/gym-set`);

export const saveGymSet = (
  sourceId: number,
  input: { title?: string; level?: string; origin: "manual" | "ai"; questions: Question[] },
) => apiJson<GymSet>(`/sources/${sourceId}/gym-set`, "PUT", input);

export const deleteGymSet = (sourceId: number) =>
  apiJson<{ ok: boolean }>(`/sources/${sourceId}/gym-set`, "DELETE");

// Baca berkas JSON soal: array soal, atau { title?, questions: [...] }.
export async function readQuestionFile(
  file: File,
): Promise<{ title?: string; questions: Question[] }> {
  let data: unknown;
  try {
    data = JSON.parse(await file.text());
  } catch {
    throw new Error("Berkas bukan JSON yang valid.");
  }
  const obj = Array.isArray(data) ? { questions: data } : (data as Record<string, unknown>);
  if (!obj || !Array.isArray(obj.questions) || obj.questions.length === 0) {
    throw new Error('JSON harus berisi daftar soal, mis. { "questions": [ ... ] }.');
  }
  return {
    title: typeof obj.title === "string" ? obj.title : undefined,
    questions: obj.questions as Question[],
  };
}
