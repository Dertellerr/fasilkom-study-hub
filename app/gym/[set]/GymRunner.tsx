"use client";

import Link from "next/link";
import { matkulLabel, type MatkulId } from "../../data";
import { useAiSets, useAllProgress, useHydrated } from "../../lib/store";
import type { Question } from "../questions";
import GymSession from "./GymSession";

// Memuat soal (bawaan atau buatan AI) dan progres tersimpan, lalu membuka
// sesi latihan. Progres hanya ada di browser, jadi sesi dimulai setelah
// halaman aktif di browser.
export default function GymRunner({
  slug,
  preset,
}: {
  slug: string;
  preset?: { title: string; matkul: MatkulId; questions: Question[] };
}) {
  const hydrated = useHydrated();
  const aiSets = useAiSets();
  const progress = useAllProgress();
  const ai = preset ? undefined : aiSets.find((s) => s.slug === slug);
  const set = preset ?? ai;

  if (!hydrated || !set) {
    return (
      <main className="sp-page">
        <div className="sp-content">
          <p className="sp-empty" role="status">
            {hydrated
              ? "Set soal ini tidak ada di browser ini. Buat lagi dari halaman source."
              : "Menyiapkan soal..."}
          </p>
          {hydrated && (
            <Link href="/gym" className="sp-btn sp-paper">
              &lt; KEMBALI KE GYM
            </Link>
          )}
        </div>
        <div className="sp-grass" />
      </main>
    );
  }

  return (
    <GymSession
      // Sesi baru kalau set AI dibuat ulang.
      key={ai ? `${slug}-${ai.createdAt}` : slug}
      slug={slug}
      title={set.title}
      matkulId={set.matkul}
      matkul={matkulLabel(set.matkul)}
      questions={set.questions}
      initial={progress[slug] ?? {}}
    />
  );
}
