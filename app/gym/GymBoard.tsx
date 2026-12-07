"use client";

import Link from "next/link";
import { COLOR, matkulLabel, type MatkulId } from "../data";
import { resetProgress, useAiSets, useAllProgress } from "../lib/store";

export type GymCard = {
  slug: string;
  matkul: MatkulId;
  title: string;
  sub: string;
  level: string;
  sourceId: string;
  sourceTitle: string;
  total: number;
  ai?: boolean;
};

const GREEN = "#6bcb77";

export default function GymBoard({ sets }: { sets: GymCard[] }) {
  const progress = useAllProgress();
  const aiSets = useAiSets();

  const cards: GymCard[] = [
    ...sets,
    ...aiSets.map((s) => ({
      slug: s.slug,
      matkul: s.matkul,
      title: s.title,
      sub: `${s.questions.length} soal · dibuat AI`,
      level: "CAMPURAN",
      sourceId: s.sourceId,
      sourceTitle: s.sourceTitle,
      total: s.questions.length,
      ai: true,
    })),
  ];

  // Progres per kartu (soal yang sudah dijawab) dari penyimpanan browser.
  // Statistik akun (minggu ini, akurasi, streak) ada di GymSummary.
  const doneOf = (c: GymCard) =>
    Object.keys(progress[c.slug] ?? {}).filter((k) => Number(k) < c.total).length;

  return (
    <>
      <div className="sp-grid">
        {cards.map((g) => {
          const n = doneOf(g);
          const full = g.total > 0 && n === g.total;
          return (
            <article key={g.slug} className="sp-card gy-card">
              <div className="sp-chips">
                <span className="sp-chip sp-fs14" style={{ background: COLOR.apricot }}>
                  {matkulLabel(g.matkul)}
                </span>
                <span className="sp-chip sp-fs14">{g.level}</span>
              </div>
              <h2 className="sp-card-title">{g.title}</h2>
              <p className="sp-card-sub">{g.sub}</p>
              <p className="gy-source">
                <span
                  className="sp-chip sp-fs13"
                  style={{ background: g.ai ? COLOR.peach : COLOR.paper }}
                >
                  {g.ai ? "DIBUAT AI" : "DARI SOURCE"}
                </span>
                <Link href={`/source/${g.sourceId}`} className="gy-source-link">
                  {g.sourceTitle}
                </Link>
              </p>
              <div className="gy-progress">
                <div
                  className="gs-bar gy-bar"
                  role="progressbar"
                  aria-label={`Progres ${g.title}`}
                  aria-valuemin={0}
                  aria-valuemax={g.total}
                  aria-valuenow={n}
                >
                  <span
                    style={{
                      width: `${g.total ? (n / g.total) * 100 : 0}%`,
                      background: full ? GREEN : undefined,
                    }}
                  />
                </div>
                <span className="gy-count">
                  {n}/{g.total} DIKERJAKAN
                </span>
              </div>
              {full ? (
                <Link
                  href={`/gym/${g.slug}`}
                  className="sp-btn sp-tangerine"
                  aria-label={`Ulangi ${g.title} dari awal`}
                  // Progres lama dihapus dulu, lalu sesi dimulai dari soal 1.
                  onClick={() => resetProgress(g.slug)}
                >
                  ULANGI
                </Link>
              ) : (
                <Link
                  href={`/gym/${g.slug}`}
                  className="sp-btn sp-tangerine"
                  aria-label={`${n ? "Lanjutkan" : "Mulai"} ${g.title}`}
                >
                  {n ? "LANJUTKAN" : "MULAI"} &gt;
                </Link>
              )}
            </article>
          );
        })}

        <article className="sp-card gy-new">
          <span className="sp-chip sp-fs14" style={{ background: COLOR.peach }}>
            DIBUAT AI
          </span>
          <h2 className="sp-card-title">Soal baru dari Source</h2>
          <p className="sp-card-sub">
            Unggah source atau buka source lalu klik BUAT SOAL GYM. AI akan menyusun soalnya di
            sini.
          </p>
          <Link href="/source" className="sp-btn sp-hot">
            + UNGGAH SOURCE
          </Link>
        </article>
      </div>
    </>
  );
}
