"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { loginHref } from "../auth";
import { useAuth } from "../components/AuthProvider";
import { apiUrl } from "../lib/api";

type GymSummaryData = {
  week: {
    questionsAnswered: number;
    questionsCorrect: number;
    accuracy: number;
    attempts: number;
  };
  streakDays: number;
  lastActiveDate: string | null;
};

type FetchState =
  | { username: string; summary: GymSummaryData; error: false }
  | { username: string; summary: null; error: true }
  | null;

const EMPTY_SUMMARY: GymSummaryData = {
  week: {
    questionsAnswered: 0,
    questionsCorrect: 0,
    accuracy: 0,
    attempts: 0,
  },
  streakDays: 0,
  lastActiveDate: null,
};

export default function GymSummary() {
  const { user, loading } = useAuth();
  const [state, setState] = useState<FetchState>(null);

  useEffect(() => {
    if (loading || !user) return;

    const username = user.username;
    let cancelled = false;

    fetch(apiUrl("/gym/summary"), {
      credentials: "include",
      cache: "no-store",
    })
      .then(async (response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return (await response.json()) as GymSummaryData;
      })
      .then((summary) => {
        if (!cancelled) setState({ username, summary, error: false });
      })
      .catch(() => {
        if (!cancelled) setState({ username, summary: null, error: true });
      });

    return () => {
      cancelled = true;
    };
  }, [user, loading]);

  // Abaikan data lama saat akun berganti atau pengguna logout.
  const current = user && state?.username === user.username ? state : null;
  const data = current?.summary ?? EMPTY_SUMMARY;
  const error = current?.error ?? false;
  const pending = loading || (user !== null && current === null);

  const stats = [
    {
      label: "MINGGU INI",
      value: pending ? "..." : `${data.week.questionsAnswered} soal`,
      sub:
        !user && !loading
          ? "masuk untuk mulai mencatat"
          : data.week.attempts > 0
            ? "dikerjakan"
            : "belum ada latihan",
    },
    {
      label: "AKURASI",
      value:
        pending || data.week.questionsAnswered === 0
          ? pending
            ? "..."
            : "—"
          : `${data.week.accuracy}%`,
      sub: "rata-rata benar",
    },
    {
      label: "STREAK",
      value: pending ? "..." : `${data.streakDays} hari`,
      sub: "belajar berturut-turut",
    },
  ];

  return (
    <>
      {!user && !loading && (
        <section className="sp-card sp-card-paper sp-account-note">
          <div className="sp-account-note-copy">
            <p className="sp-account-note-title">SIMPAN PROGRES DI AKUNMU</p>
            <p className="sp-card-sub">
              Masuk dengan SSO UI supaya soal, akurasi, dan streak tercatat per
              akun.
            </p>
          </div>
          <Link href={loginHref("/gym")} className="sp-btn sp-hot">
            MASUK
          </Link>
        </section>
      )}

      <div className="sp-grid">
        {stats.map((stat) => (
          <section key={stat.label} className="sp-card sp-card-paper">
            <span className="sp-chip sp-fs14">{stat.label}</span>
            <p className="sp-card-title">{stat.value}</p>
            <p className="sp-card-sub">{stat.sub}</p>
          </section>
        ))}
      </div>

      {error && (
        <p className="sp-empty" role="status">
          Ringkasan Gym belum bisa dimuat. Coba muat ulang halaman.
        </p>
      )}
    </>
  );
}
