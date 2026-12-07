// Buat set soal Gym dari sebuah source dengan AI, lalu simpan ke akun.

import type { Question } from "../gym/questions";
import { getSource, saveGymSet, type Source } from "../lib/sources";
import { callAi } from "../lib/store";

export async function generateGymSet(sourceId: number, loaded?: Source) {
  const src = loaded && loaded.id === sourceId ? loaded : await getSource(sourceId);
  const { questions } = await callAi<{ questions: Question[] }>("soal", {
    source: {
      title: src.title,
      matkul: src.matkul.name,
      outline: outlineOf(src.content).map((s) => s.title),
      content: src.content,
    },
  });
  return saveGymSet(sourceId, { title: `Soal AI: ${src.title}`, origin: "ai", questions });
}

export type Section = { id: string; title: string; index: number };

// Daftar isi dari teks materi: baris pendek yang tampak seperti judul
// (BAB 1, HURUF BESAR). Index = posisi blok/paragraf (halaman PDF dipisah
// baris kosong) tempat judul itu berada.
export function outlineOf(content: string): Section[] {
  const out: Section[] = [];
  const seen = new Set<string>();
  content.split(/\n\s*\n/).forEach((block, index) => {
    for (const raw of block.split("\n")) {
      const line = raw.trim();
      if (line.length < 4 || line.length > 70 || seen.has(line)) continue;
      const numbered = /^(BAB|Bab)\s+[0-9IVXLC]+\b/.test(line);
      const upper =
        line.length >= 8 &&
        /[A-Z]{3}/.test(line) &&
        line === line.toUpperCase() &&
        !/[.?!:;,]$/.test(line) &&
        !/^[0-9\s.]+$/.test(line);
      if (numbered || upper) {
        seen.add(line);
        out.push({ id: `bagian-${index}`, title: line, index });
      }
    }
  });
  return out.slice(0, 40);
}
