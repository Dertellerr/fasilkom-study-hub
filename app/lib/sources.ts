// Bentuk seragam untuk source bawaan (app/data.ts) maupun unggahan pengguna
// (tersimpan di browser), dipakai halaman baca dan pembuat soal AI.
// Bukan modul klien, jadi bisa dipakai di server maupun browser.

import type { FileType, MatkulId, SourceItem } from "../data";
import type { UserSource } from "./store";

export type SourceInfo = {
  id: string;
  title: string;
  matkul: MatkulId;
  type: FileType;
  uploader: string;
  access: SourceItem["access"];
  tag: string;
  date: string;
  outline: string[];
  content: string;
  fileName?: string;
  fileId?: string;
  user: boolean;
};

export const DEFAULT_OUTLINE = ["Pendahuluan", "Isi Materi", "Contoh", "Ringkasan"];

export const sourceInfo = (s: SourceItem): SourceInfo => ({
  id: String(s.id),
  title: s.title,
  matkul: s.matkul,
  type: s.type,
  uploader: s.origin === "kating" ? "kating" : "perpustakaan",
  access: s.access,
  tag: s.tag,
  date: s.date,
  outline: s.outline,
  content: "",
  user: false,
});

export const userSourceInfo = (s: UserSource): SourceInfo => ({
  id: s.id,
  title: s.title,
  matkul: s.matkul,
  type: s.type,
  uploader: "kamu",
  access: s.access,
  tag: "UNGGAHAN",
  date: s.date,
  outline: s.content.trim() ? ["Isi Materi"] : DEFAULT_OUTLINE,
  content: s.content,
  fileName: s.fileName,
  fileId: s.fileId,
  user: true,
});
