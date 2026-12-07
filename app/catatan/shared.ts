import type { Matkul } from "../lib/catatan";

// Opsi dropdown dari daftar matkul & pertemuan milik akun (database).
export const matkulOptions = (list: Matkul[]) =>
  list.map((m) => ({ value: String(m.id), label: `MATKUL: ${m.name}` }));

export const pertemuanOptions = (matkul: Matkul | undefined) =>
  (matkul?.pertemuan ?? []).map((p) => ({
    value: String(p.id),
    label: `PERTEMUAN ${p.number}`,
  }));

export const LOADING_OPTION = [{ value: "", label: "MEMUAT..." }];

// Detik -> "mm:ss".
export const formatDuration = (s: number) =>
  `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
