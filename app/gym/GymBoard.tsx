"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "../components/AuthProvider";
import { COLOR } from "../data";
import { listGymSets, type GymSetSummary } from "../lib/sources";
import { resetProgress, useAllProgress } from "../lib/store";

const GREEN = "#6bcb77";

// Kunci progres per soal di browser. Ikut berubah kalau soalnya dibuat ulang,
// jadi progres lama tidak terbawa ke soal baru.
export const progressKey = (s: Pick<GymSetSummary, "slug" | "updatedAt">) =>
  `${s.slug}@${new Date(s.updatedAt).getTime()}`;

type Loaded = { username: string; sets: GymSetSummary[]; error: string };

export default function GymBoard() {
  const { user, loading } = useAuth();
  const username = user?.username ?? null;
  const progress = useAllProgress();
  const [state, setState] = useState<Loaded | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!username) return;
    let cancelled = false;
    listGymSets()
      .then((sets) => {
        if (!cancelled) setState({ username, sets, error: "" });
      })
      .catch((e: Error) => {
        if (!cancelled) setState({ username, sets: [], error: e.message });
      });
    return () => {
      cancelled = true;
    };
  }, [username, retry]);

  // Tamu: GymSummary sudah menampilkan kartu MASUK.
  if (!loading && !user) return null;

  const current = state?.username === username ? state : null;
  const sets = current?.sets ?? [];

  // Progres per kartu (soal yang sudah dijawab) dari penyimpanan browser.
  const doneOf = (g: GymSetSummary) =>
    Object.keys(progress[progressKey(g)] ?? {}).filter((k) => Number(k) < g.questionCount)
      .length;

  return (
    <>
      {current?.error && (
        <p className="sp-error" role="alert">
          {current.error}{" "}
          <button type="button" className="sp-btn sp-btn-sm sp-white" onClick={() => setRetry((n) => n + 1)}>
            COBA LAGI
          </button>
        </p>
      )}
      {!current && (
        <p className="sp-empty" role="status">
          Memuat set soal...
        </p>
      )}

      <div className="sp-grid">
        {sets.map((g) => {
          const n = doneOf(g);
          const full = g.questionCount > 0 && n === g.questionCount;
          const key = progressKey(g);
          return (
            <article key={g.slug} className="sp-card gy-card">
              <div className="sp-chips">
                <span className="sp-chip sp-fs14" style={{ background: COLOR.apricot }}>
                  {g.matkul.name}
                </span>
                <span className="sp-chip sp-fs14">{g.level}</span>
              </div>
              <h2 className="sp-card-title">{g.title}</h2>
              <p className="sp-card-sub">
                {g.questionCount} soal · {g.origin === "ai" ? "dibuat AI" : "dari source"}
              </p>
              <p className="gy-source">
                <span
                  className="sp-chip sp-fs13"
                  style={{ background: g.origin === "ai" ? COLOR.peach : COLOR.paper }}
                >
                  {g.origin === "ai" ? "DIBUAT AI" : "DARI SOURCE"}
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
                  aria-valuemax={g.questionCount}
                  aria-valuenow={n}
                >
                  <span
                    style={{
                      width: `${g.questionCount ? (n / g.questionCount) * 100 : 0}%`,
                      background: full ? GREEN : undefined,
                    }}
                  />
                </div>
                <span className="gy-count">
                  {n}/{g.questionCount} DIKERJAKAN
                </span>
              </div>
              {full ? (
                <Link
                  href={`/gym/${g.slug}`}
                  className="sp-btn sp-tangerine"
                  aria-label={`Ulangi ${g.title} dari awal`}
                  // Progres lama dihapus dulu, lalu sesi dimulai dari soal 1.
                  onClick={() => resetProgress(key)}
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
            DARI SOURCE
          </span>
          <h2 className="sp-card-title">
            {current && sets.length === 0 ? "Belum ada set soal" : "Soal baru dari Source"}
          </h2>
          <p className="sp-card-sub">
            Soal Gym hanya dibuat dari source milikmu. Unggah source, lalu buat soalnya dengan AI
            atau impor berkas soal JSON di halaman source.
          </p>
          <Link href="/source" className="sp-btn sp-hot">
            + UNGGAH SOURCE
          </Link>
        </article>
      </div>
    </>
  );
}
