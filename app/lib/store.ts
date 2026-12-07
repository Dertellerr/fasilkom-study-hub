"use client";

// Penyimpanan di browser ini (localStorage + IndexedDB): source unggahan,
// soal buatan AI, dan progres per soal Gym. Catatan Kuliah & sticky note
// tersimpan per akun di backend (lihat lib/catatan.ts).

import { useSyncExternalStore } from "react";
import {
  matkulLabel,
  type FileType,
  type MatkulId,
  type SourceItem,
} from "../data";
import type { Question } from "../gym/questions";
import type { SourceInfo } from "./sources";

/* ---------- Inti: baca/tulis JSON + berlangganan perubahan ---------- */

const PREFIX = "stucil.";
const cache = new Map<string, { raw: string | null; value: unknown }>();
const listeners = new Set<() => void>();

function read<T>(key: string, fallback: T): T {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(PREFIX + key);
  } catch {
    // localStorage bisa diblokir (mode privat tertentu).
  }
  const hit = cache.get(key);
  if (hit && hit.raw === raw) return hit.value as T;
  let value: T = fallback;
  if (raw) {
    try {
      value = JSON.parse(raw) as T;
    } catch {
      value = fallback;
    }
  }
  cache.set(key, { raw, value });
  return value;
}

function write<T>(key: string, value: T) {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(value));
  } catch {
    // Penyimpanan penuh atau diblokir: data hanya bertahan sampai halaman ditutup.
    cache.set(key, { raw: JSON.stringify(value), value });
  }
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  // Ikut berubah kalau data diubah dari tab lain.
  const onStorage = (e: StorageEvent) => {
    if (!e.key || e.key.startsWith(PREFIX)) listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

// `fallback` harus nilai tetap (konstanta di luar komponen).
function useStored<T>(key: string, fallback: T): T {
  return useSyncExternalStore(
    subscribe,
    () => read(key, fallback),
    () => fallback,
  );
}

const noop = () => () => {};
// true setelah halaman aktif di browser (data browser sudah bisa dibaca).
export function useHydrated() {
  return useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
}

// Hanya dipanggil dari event handler.
export const now = () => Date.now();
export const newId = (prefix: string) =>
  `${prefix}${now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

/* ---------- Source unggahan pengguna ---------- */

export type UserSource = {
  id: string; // diawali "u"
  title: string;
  matkul: MatkulId;
  type: FileType;
  access: SourceItem["access"];
  content: string;
  fileName?: string;
  fileId?: string; // berkas asli di IndexedDB
  date: string; // tanggal unggah (teks tampilan)
  createdAt: number;
  updatedAt: number;
};

const NO_SOURCES: UserSource[] = [];
export const useUserSources = () => useStored("sources", NO_SOURCES);

export function saveUserSource(src: UserSource) {
  const list = read("sources", NO_SOURCES).filter((s) => s.id !== src.id);
  write("sources", [src, ...list]);
}

export function updateUserSourceContent(id: string, content: string) {
  write(
    "sources",
    read("sources", NO_SOURCES).map((s) =>
      s.id === id ? { ...s, content, updatedAt: now() } : s,
    ),
  );
}

export function deleteUserSource(id: string) {
  const src = read("sources", NO_SOURCES).find((s) => s.id === id);
  if (src?.fileId) void deleteBlob(src.fileId);
  write(
    "sources",
    read("sources", NO_SOURCES).filter((s) => s.id !== id),
  );
}

/* ---------- Set soal Gym buatan AI ---------- */

export type AiSet = {
  slug: string; // "ai-<sourceId>"
  sourceId: string;
  sourceTitle: string;
  matkul: MatkulId;
  title: string;
  questions: Question[];
  createdAt: number;
};

const NO_SETS: AiSet[] = [];
export const useAiSets = () => useStored("aiSets", NO_SETS);
export const aiSlug = (sourceId: string | number) => `ai-${sourceId}`;

export function saveAiSet(set: AiSet) {
  const list = read("aiSets", NO_SETS).filter((s) => s.slug !== set.slug);
  write("aiSets", [set, ...list]);
  // Soal baru: progres lama untuk set ini tidak berlaku lagi.
  resetProgress(set.slug);
}

// Minta AI membuat soal dari satu source, lalu simpan sebagai set Gym.
export async function generateAiSet(src: SourceInfo): Promise<AiSet> {
  const { questions } = await callAi<{ questions: Question[] }>("soal", {
    source: {
      title: src.title,
      matkul: matkulLabel(src.matkul),
      outline: src.outline,
      content: src.content,
    },
  });
  const set: AiSet = {
    slug: aiSlug(src.id),
    sourceId: src.id,
    sourceTitle: src.title,
    matkul: src.matkul,
    title: `Soal AI: ${src.title}`,
    questions,
    createdAt: now(),
  };
  saveAiSet(set);
  return set;
}

export function deleteAiSet(slug: string) {
  write(
    "aiSets",
    read("aiSets", NO_SETS).filter((s) => s.slug !== slug),
  );
  resetProgress(slug);
}

/* ---------- Progres Gym ---------- */

// Jawaban terakhir per soal (indeks soal di set). Soal yang dilewati
// tidak dihitung sebagai dikerjakan.
export type Progress = Record<string, { c: number; s: "benar" | "salah" }>;
type AllProgress = Record<string, Progress>;

const NO_PROGRESS: AllProgress = {};
export const useAllProgress = () => useStored("gymProgress", NO_PROGRESS);
export const readProgress = (slug: string): Progress =>
  read("gymProgress", NO_PROGRESS)[slug] ?? {};

export function saveAnswer(slug: string, index: number, c: number, ok: boolean) {
  const all = read("gymProgress", NO_PROGRESS);
  write("gymProgress", {
    ...all,
    [slug]: { ...all[slug], [index]: { c, s: ok ? "benar" : "salah" } },
  });
}

export function resetProgress(slug: string) {
  const all = { ...read("gymProgress", NO_PROGRESS) };
  if (!(slug in all)) return;
  delete all[slug];
  write("gymProgress", all);
}

/* ---------- Berkas (file & rekaman suara) di IndexedDB ---------- */

const DB = "stucil-files";
const STORE = "blobs";

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function tx<T>(
  mode: IDBTransactionMode,
  run: (s: IDBObjectStore) => IDBRequest,
): Promise<T> {
  const db = await openDb();
  return new Promise<T>((resolve, reject) => {
    const req = run(db.transaction(STORE, mode).objectStore(STORE));
    req.onsuccess = () => resolve(req.result as T);
    req.onerror = () => reject(req.error);
  }).finally(() => db.close());
}

export const putBlob = (id: string, blob: Blob) =>
  tx<IDBValidKey>("readwrite", (s) => s.put(blob, id));
export const getBlob = (id: string) =>
  tx<Blob | undefined>("readonly", (s) => s.get(id));
export const deleteBlob = (id: string) =>
  tx<undefined>("readwrite", (s) => s.delete(id)).catch(() => undefined);

// Unduh berkas yang tersimpan; false kalau berkasnya sudah tidak ada.
export async function downloadBlob(id: string, name: string) {
  const blob = await getBlob(id).catch(() => undefined);
  if (!blob) return false;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return true;
}

/* ---------- Panggil route AI ---------- */

export async function callAi<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/ai/${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Tidak bisa menghubungi server. Periksa koneksi.");
  }
  const data = (await res.json().catch(() => ({}))) as T & { error?: string };
  if (!res.ok) throw new Error(data.error ?? "AI sedang bermasalah.");
  return data;
}
