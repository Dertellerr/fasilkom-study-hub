"use client";

// Penyimpanan di browser ini (localStorage): hanya progres per soal Gym.
// Source, set soal, Catatan Kuliah, dan sticky note tersimpan per akun di
// backend (lihat lib/sources.ts dan lib/catatan.ts).

import { useSyncExternalStore } from "react";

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
