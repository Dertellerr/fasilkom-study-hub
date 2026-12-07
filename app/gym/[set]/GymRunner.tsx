"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { loginHref } from "../../auth";
import { useAuth } from "../../components/AuthProvider";
import { getGymSet, type GymSet } from "../../lib/sources";
import { useAllProgress, useHydrated } from "../../lib/store";
import { progressKey } from "../GymBoard";
import GymSession from "./GymSession";

type Loaded = { key: string; set: GymSet | null; error: string };

// Memuat set soal milik akun dari backend dan progres tersimpan di browser,
// lalu membuka sesi latihan.
export default function GymRunner({ slug, sourceId }: { slug: string; sourceId: number }) {
  const { user, loading } = useAuth();
  const hydrated = useHydrated();
  const progress = useAllProgress();
  const [state, setState] = useState<Loaded | null>(null);

  const key = user ? `${user.username}#${sourceId}` : "";

  useEffect(() => {
    if (!key) return;
    let cancelled = false;
    getGymSet(sourceId)
      .then((set) => {
        if (!cancelled) setState({ key, set, error: "" });
      })
      .catch((e: Error & { status?: number }) => {
        if (cancelled) return;
        setState({
          key,
          set: null,
          error:
            e.status === 404
              ? "Set soal ini tidak ada di akunmu. Buat soalnya dari halaman source."
              : e.message,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [key, sourceId]);

  const current = state?.key === key ? state : null;
  const set = current?.set;

  if (!hydrated || !set) {
    const guest = !loading && !user;
    return (
      <main className="sp-page">
        <div className="sp-content">
          <p className="sp-empty" role="status">
            {guest
              ? "Masuk dulu untuk membuka set soal milikmu."
              : current?.error || "Menyiapkan soal..."}
          </p>
          {guest ? (
            <Link href={loginHref(`/gym/${slug}`)} className="sp-btn sp-hot">
              MASUK
            </Link>
          ) : (
            current?.error && (
              <Link href="/gym" className="sp-btn sp-paper">
                &lt; KEMBALI KE GYM
              </Link>
            )
          )}
        </div>
        <div className="sp-grass" />
      </main>
    );
  }

  const pKey = progressKey(set);
  return (
    <GymSession
      // Sesi baru kalau soalnya dibuat ulang.
      key={pKey}
      slug={slug}
      progressKey={pKey}
      title={set.title}
      matkulId={set.matkul.code}
      matkul={set.matkul.name}
      questions={set.questions}
      initial={progress[pKey] ?? {}}
    />
  );
}
