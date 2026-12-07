"use client";

import Link from "next/link";
import { useRef, useState, type ReactNode } from "react";
import { loginHref } from "../../auth";
import { useAuth } from "../../components/AuthProvider";
import Panda from "../../components/Panda";
import { COLOR } from "../../data";
import { apiUrl } from "../../lib/api";
import { addLossNote } from "../../lib/catatan";
import { callAi, now, saveAnswer, type Progress } from "../../lib/store";
import type { Question } from "../questions";

/* ---------- Tipe & konstanta ---------- */

type Status = "benar" | "salah" | "lewati";
type Answer = { choice: number | null; status: Status };
type View = "latihan" | "hasil" | "review";
type Filter = "semua" | "benar" | "salah";
type Tone = "idle" | "selected" | "correct" | "wrong" | "dim" | "faded";
type SaveState = "idle" | "saving" | "saved" | "guest" | "error";

const LETTER = ["A", "B", "C", "D"];
const GREEN = "#6bcb77";
const RED = "#ff6b6b";
const SOON = "Segera hadir";

const isDone = (a?: Answer) => a?.status === "benar" || a?.status === "salah";
const isWrong = (a?: Answer) => a?.status !== "benar";

type Summary =
  | { state: "idle" | "loading" }
  | { state: "done"; text: string; weak: string[] }
  | { state: "error"; text: string };

function formatTime(ms: number) {
  const s = Math.round(ms / 1000);
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
}

/* ---------- Komponen kecil ---------- */

function TopBar({
  title,
  color,
  children,
}: {
  title: string;
  color: string;
  children: ReactNode;
}) {
  return (
    <header className="sp-top">
      <Link href="/gym" className="sp-btn sp-paper">
        &lt; GYM
      </Link>
      <h1 className="sp-title gs-title" style={{ background: color }}>
        {title}
      </h1>
      <div className="sp-spacer" />
      {children}
    </header>
  );
}

function Option({
  index,
  text,
  tone,
  tag,
  onClick,
}: {
  index: number;
  text: string;
  tone: Tone;
  tag?: string;
  onClick?: () => void;
}) {
  const body = (
    <>
      <span className="gs-opt-badge" aria-hidden="true">
        {LETTER[index]}
      </span>
      <span className="gs-opt-text">
        <span className="sp-visually-hidden">Opsi {LETTER[index]}: </span>
        {text}
      </span>
      {tag && <span className="sp-chip sp-white sp-fs14">{tag}</span>}
    </>
  );
  const cls = `gs-opt gs-${tone}`;
  return onClick ? (
    <button
      type="button"
      className={cls}
      onClick={onClick}
      aria-pressed={tone === "selected"}
    >
      {body}
    </button>
  ) : (
    <div className={cls}>{body}</div>
  );
}

// Warna kotak nomor pada "Daftar soal".
function numColor(a: Answer | undefined, current: boolean) {
  if (a?.status === "benar") return GREEN;
  if (a?.status === "salah") return RED;
  if (current) return COLOR.apricot;
  if (a?.status === "lewati") return COLOR.peach;
  return "#ffffff";
}

/* ---------- Sesi latihan ---------- */

// Jawaban tersimpan dari sesi sebelumnya (soal yang dilewati tidak disimpan).
function fromProgress(initial: Progress, count: number) {
  const answers: Record<number, Answer> = {};
  for (const [k, v] of Object.entries(initial)) {
    const i = Number(k);
    if (i >= 0 && i < count) answers[i] = { choice: v.c, status: v.s };
  }
  return answers;
}

export default function GymSession({
  slug,
  progressKey,
  title,
  matkulId,
  matkul,
  questions,
  initial,
}: {
  slug: string;
  /** Kunci progres per soal di browser (berganti kalau soal dibuat ulang). */
  progressKey: string;
  title: string;
  /** Kode matkul akun (mis. "kalkulus1"), untuk MATERI LOSS di Catatan. */
  matkulId: string;
  matkul: string;
  questions: Question[];
  initial: Progress;
}) {
  const { user } = useAuth();
  // Urutan soal di putaran ini (indeks ke `questions`).
  const [round, setRound] = useState(() => questions.map((_, i) => i));
  const [answers, setAnswers] = useState(() => fromProgress(initial, questions.length));
  // Lanjutkan dari soal pertama yang belum dikerjakan.
  const [pos, setPos] = useState(() => {
    const p = questions.findIndex((_, i) => !isDone(answers[i]));
    return p < 0 ? 0 : p;
  });
  const [selected, setSelected] = useState<number | null>(null);
  const [hint, setHint] = useState(false);
  const [streak, setStreak] = useState(0);
  // Semua soal sudah dikerjakan sebelumnya: langsung tampilkan hasil.
  const [view, setView] = useState<View>(() =>
    questions.every((_, i) => isDone(answers[i])) ? "hasil" : "latihan",
  );
  const [elapsed, setElapsed] = useState(0);
  const [summary, setSummary] = useState<Summary>({ state: "idle" });
  const [lossAdded, setLossAdded] = useState<string[]>([]);
  const [lossError, setLossError] = useState("");
  const [resultFilter, setResultFilter] = useState<Filter>("semua");
  const [reviewFilter, setReviewFilter] = useState<Filter>("semua");
  const [reviewQ, setReviewQ] = useState(0);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  // Waktu mulai dicatat saat interaksi pertama (bukan saat render).
  const startRef = useRef<number | null>(null);
  const savedRef = useRef(false);

  const total = round.length;
  const qIdx = round[pos];
  const q = questions[qIdx];
  const ans = answers[qIdx];
  const done = isDone(ans);

  const benar = round.filter((i) => answers[i]?.status === "benar").length;
  const salah = round.filter((i) => answers[i]?.status === "salah").length;
  const salahAll = total - benar; // salah + dilewati
  const sisa = total - benar - salah;

  const markStart = () => {
    if (startRef.current === null) startRef.current = now();
  };

  function goTo(p: number) {
    setPos(p);
    setSelected(null);
    setHint(false);
    window.scrollTo({ top: 0 });
  }

  function saveAttempt(finalAnswers: Record<number, Answer>, elapsedMs: number) {
    if (savedRef.current) return;

    const correct = round.filter((i) => finalAnswers[i]?.status === "benar").length;
    const wrong = round.filter((i) => finalAnswers[i]?.status === "salah").length;
    const answered = correct + wrong;
    const skipped = Math.max(0, total - answered);

    if (!user) {
      setSaveState("guest");
      return;
    }

    savedRef.current = true;
    setSaveState("saving");

    void fetch(apiUrl("/gym/attempts"), {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        setSlug: slug,
        setTitle: title,
        matkul,
        totalQuestions: total,
        answeredQuestions: answered,
        correctAnswers: correct,
        skippedQuestions: skipped,
        durationSeconds: Math.max(0, Math.round(elapsedMs / 1000)),
      }),
    })
      .then((response) => {
        if (response.status === 401) {
          savedRef.current = false;
          setSaveState("guest");
          return;
        }
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        setSaveState("saved");
      })
      .catch(() => {
        savedRef.current = false;
        setSaveState("error");
      });
  }

  function finish(finalAnswers: Record<number, Answer> = answers) {
    const elapsedMs = startRef.current === null ? 0 : now() - startRef.current;
    setElapsed(elapsedMs);
    setResultFilter("semua");
    setView("hasil");
    window.scrollTo({ top: 0 });
    // Riwayat latihan ke database akun (statistik Gym) + rangkuman AI.
    saveAttempt(finalAnswers, elapsedMs);
    void summarize(finalAnswers);
  }

  // Minta AI merangkum hasil putaran ini.
  async function summarize(from: Record<number, Answer> = answers) {
    setSummary({ state: "loading" });
    const items = round.map((i) => {
      const qq = questions[i];
      const a = from[i];
      return {
        topic: qq.topic,
        text: qq.text,
        status: a?.status ?? "lewati",
        mine: a?.choice != null ? qq.options[a.choice] : "-",
        correct: qq.options[qq.answer],
      };
    });
    try {
      const res = await callAi<{ summary: string; weakTopics: string[] }>("rangkum", {
        title,
        matkul,
        items,
      });
      setSummary({ state: "done", text: res.summary, weak: res.weakTopics });
    } catch (e) {
      setSummary({ state: "error", text: (e as Error).message });
    }
  }

  // Simpan topik yang belum dikuasai ke Catatan Kuliah > MATERI LOSS
  // (database akun, pertemuan terakhir matkul ini).
  async function addLoss(key: string, noteTitle: string, text: string) {
    if (!user) {
      setLossError("Masuk dulu supaya catatan tersimpan ke akunmu.");
      return;
    }
    setLossError("");
    setLossAdded((l) => [...l, key]);
    try {
      await addLossNote(matkulId, noteTitle, text);
    } catch (e) {
      setLossAdded((l) => l.filter((k) => k !== key));
      setLossError((e as Error).message);
    }
  }

  // Lanjut ke soal berikutnya yang belum disentuh; kalau tidak ada, selesai.
  function advance(from: Record<number, Answer>) {
    for (let k = 1; k <= total; k++) {
      const p = (pos + k) % total;
      if (!from[round[p]]) return goTo(p);
    }
    finish(from);
  }

  function choose(i: number) {
    if (done) return;
    markStart();
    setSelected(i);
  }

  function submit() {
    if (selected === null || done) return;
    markStart();
    const ok = selected === q.answer;
    setAnswers({
      ...answers,
      [qIdx]: { choice: selected, status: ok ? "benar" : "salah" },
    });
    // Progres tersimpan di browser supaya kartu set di halaman Gym ikut berubah.
    saveAnswer(progressKey, qIdx, selected, ok);
    setStreak(ok ? streak + 1 : 0);
    setHint(false);
  }

  function skip() {
    markStart();
    const next = { ...answers, [qIdx]: { choice: null, status: "lewati" } as Answer };
    setAnswers(next);
    advance(next);
  }

  function retryWrong() {
    const wrong = round.filter((i) => isWrong(answers[i]));
    if (wrong.length === 0) return;
    setRound(wrong);
    setAnswers({});
    setPos(0);
    setSelected(null);
    setHint(false);
    setSummary({ state: "idle" });
    startRef.current = null;
    savedRef.current = false;
    setSaveState("idle");
    setView("latihan");
    window.scrollTo({ top: 0 });
  }

  const matches = (i: number, f: Filter) =>
    f === "semua" ||
    (f === "benar" ? answers[i]?.status === "benar" : isWrong(answers[i]));

  function openReview(target?: number) {
    const f: Filter =
      target !== undefined ? "semua" : salahAll > 0 ? "salah" : "semua";
    setReviewFilter(f);
    setReviewQ(target ?? round.find((i) => matches(i, f)) ?? round[0]);
    setView("review");
    window.scrollTo({ top: 0 });
  }

  function changeReviewFilter(f: Filter) {
    setReviewFilter(f);
    const list = round.filter((i) => matches(i, f));
    if (!list.includes(reviewQ) && list.length > 0) setReviewQ(list[0]);
  }

  const upper = title.toUpperCase();

  /* ---------- Tampilan: Hasil latihan ---------- */
  if (view === "hasil") {
    const answered = benar + salah;
    // Akurasi dihitung dari soal yang benar-benar dijawab, sama seperti
    // ringkasan Gym di backend (soal yang dilewati tidak menurunkan akurasi).
    const acc = answered ? Math.round((benar / answered) * 100) : 0;
    const rows = round.filter((i) => matches(i, resultFilter));
    const weakTopics = [
      ...new Set(round.filter((i) => isWrong(answers[i])).map((i) => questions[i].topic)),
    ].slice(0, 2);
    const aiWeak =
      summary.state === "done" && summary.weak.length > 0 ? summary.weak : weakTopics;

    return (
      <main className="sp-page">
        <TopBar title="HASIL LATIHAN" color={COLOR.peach}>
          <span className="sp-chip sp-white sp-fs18">{upper}</span>
        </TopBar>

        <div className="sp-content">
          <div className="gs-result">
            <section className="gs-panel gs-score" aria-label="Skor">
              <span
                className="sp-chip sp-fs16"
                style={{ background: COLOR.apricot }}
              >
                SKOR KAMU
              </span>
              <p className="gs-score-num">
                {benar} / {total}
              </p>
              <p className="gs-muted">
                Akurasi {acc}% · Waktu {elapsed ? formatTime(elapsed) : "-"}
              </p>
              {saveState === "saving" && (
                <p className="gs-muted" role="status">
                  Menyimpan progres...
                </p>
              )}
              {saveState === "saved" && (
                <p className="gs-muted" role="status">
                  Progres tersimpan ke akunmu.
                </p>
              )}
              {saveState === "guest" && (
                <p className="gs-muted">
                  <Link href={loginHref("/gym")} className="sp-link-button">
                    Masuk
                  </Link>{" "}
                  untuk menyimpan progres ini.
                </p>
              )}
              {saveState === "error" && (
                <p className="gs-muted" role="status">
                  Progres belum tersimpan.{" "}
                  <button
                    type="button"
                    className="sp-link-button"
                    onClick={() => saveAttempt(answers, elapsed)}
                  >
                    Coba lagi
                  </button>
                </p>
              )}
              <Panda
                className="gs-panda-lg"
                follow={false}
                mood={acc >= 60 ? "happy" : "sad"}
              />
              <div className="gs-stack">
                <button
                  type="button"
                  className="sp-btn sp-hot sp-btn-lg"
                  onClick={retryWrong}
                  disabled={salahAll === 0}
                >
                  ULANGI YANG SALAH
                </button>
                <button
                  type="button"
                  className="sp-btn sp-btn-lg"
                  style={{ background: COLOR.apricot }}
                  onClick={() => openReview()}
                >
                  REVIEW PEMBAHASAN
                </button>
                <Link href="/gym" className="sp-btn sp-paper sp-btn-lg">
                  SELESAI
                </Link>
              </div>
            </section>

            <section className="gs-panel" aria-labelledby="gs-jawaban">
              <div className="gs-panel-head">
                <h2 id="gs-jawaban" className="gs-panel-title">
                  JAWABAN KAMU
                </h2>
                <div className="sp-spacer" />
                <div className="gs-filters" role="group" aria-label="Saring jawaban">
                  {(
                    [
                      ["semua", "SEMUA", COLOR.apricot],
                      ["benar", `BENAR (${benar})`, GREEN],
                      ["salah", `SALAH (${salahAll})`, RED],
                    ] as const
                  ).map(([f, label, color]) => (
                    <button
                      key={f}
                      type="button"
                      className="sp-chip sp-chip-btn sp-fs14"
                      aria-pressed={resultFilter === f}
                      style={{
                        background: resultFilter === f ? color : "#fff",
                      }}
                      onClick={() => setResultFilter(f)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <ol className="gs-list">
                {rows.map((i) => {
                  const a = answers[i];
                  const ok = a?.status === "benar";
                  const no = round.indexOf(i) + 1;
                  return (
                    <li key={i} className={`gs-res-row ${ok ? "gs-ok" : "gs-bad"}`}>
                      <span className="gs-no">{no}</span>
                      <span className="gs-res-text">
                        {questions[i].text.replace(/\s+/g, " ")}
                      </span>
                      <span
                        className="sp-chip sp-fs13"
                        style={{ background: ok ? GREEN : RED }}
                      >
                        KAMU: {a?.choice != null ? LETTER[a.choice] : "-"}
                      </span>
                      <span className="sp-chip sp-fs13" style={{ background: GREEN }}>
                        BENAR: {LETTER[questions[i].answer]}
                      </span>
                      <span
                        className="sp-chip sp-fs13"
                        style={{ background: ok ? GREEN : RED }}
                      >
                        {ok ? "BENAR" : a?.status === "salah" ? "SALAH" : "LEWAT"}
                      </span>
                      <button
                        type="button"
                        className="sp-btn sp-paper gs-btn-xs"
                        onClick={() => openReview(i)}
                        aria-label={`Lihat pembahasan soal ${no}`}
                      >
                        LIHAT
                      </button>
                    </li>
                  );
                })}
                {rows.length === 0 && <li className="sp-empty">Tidak ada soal di sini.</li>}
              </ol>
              {rows.length > 6 && (
                <p className="gs-muted gs-center gs-small">
                  Gulir untuk melihat soal 7 sampai {rows.length}
                </p>
              )}
            </section>
          </div>

          <section className="gs-ai" aria-labelledby="gs-ai-title" aria-busy={summary.state === "loading"}>
            <div className="gs-ai-head">
              <Panda className="gs-panda-sm" follow={false} />
              <h2 id="gs-ai-title" className="gs-panel-title">
                RANGKUMAN AI
              </h2>
              <span className="sp-chip sp-white sp-fs13">CLAUDE</span>
              <div className="sp-spacer" />
              <button
                type="button"
                className="sp-btn sp-paper sp-btn-sm"
                disabled={summary.state === "loading"}
                onClick={() => summarize()}
              >
                {summary.state === "idle" ? "RANGKUM DENGAN AI" : "RANGKUM ULANG"}
              </button>
            </div>
            <p className={summary.state === "error" ? "sp-error" : "gs-ai-text"} role="status">
              {summary.state === "loading"
                ? "AI sedang membaca jawabanmu..."
                : summary.state === "done" || summary.state === "error"
                  ? summary.text
                  : weakTopics.length > 0
                    ? `Fokus belajar ke ${weakTopics.join(" dan ")}. Klik RANGKUM DENGAN AI untuk saran belajar.`
                    : `Semua benar, mantap! Klik RANGKUM DENGAN AI untuk ringkasan latihan ini.`}
            </p>
            {aiWeak.length > 0 && (
              <div className="gs-ai-row">
                <span className="gs-ai-label">TOPIK LEMAH:</span>
                {aiWeak.map((t) => (
                  <span key={t} className="sp-chip sp-fs14" style={{ background: "#ffe1e1" }}>
                    {t}
                  </span>
                ))}
              </div>
            )}
            <div className="gs-actions">
              {aiWeak.length > 0 && (
                <button
                  type="button"
                  className="sp-btn sp-btn-sm"
                  style={{ background: COLOR.peach }}
                  disabled={lossAdded.includes("hasil")}
                  onClick={() =>
                    addLoss(
                      "hasil",
                      `Dari Gym: ${title}`,
                      `Topik yang perlu dipelajari ulang: ${aiWeak.join(", ")}.`,
                    )
                  }
                >
                  {lossAdded.includes("hasil") ? "SUDAH DI MATERI LOSS" : "TAMBAH KE MATERI LOSS"}
                </button>
              )}
              <div className="sp-spacer" />
              <button type="button" className="sp-btn sp-hot sp-btn-sm" title={SOON}>
                BUAT RENCANA BELAJAR
              </button>
            </div>
            {lossError && (
              <p className="sp-error" role="alert">
                {lossError}
              </p>
            )}
          </section>
        </div>

        <div className="sp-grass" />
      </main>
    );
  }

  /* ---------- Tampilan: Review pembahasan ---------- */
  if (view === "review") {
    const list = round.filter((i) => matches(i, reviewFilter));
    const at = list.indexOf(reviewQ);
    const rq = questions[reviewQ];
    const ra = answers[reviewQ];
    const no = round.indexOf(reviewQ) + 1;

    return (
      <main className="sp-page">
        <TopBar title="REVIEW PEMBAHASAN" color={COLOR.orange}>
          <span className="sp-chip sp-white sp-fs18">{upper}</span>
        </TopBar>

        <div className="sp-content">
          <div className="gs-review">
            <nav className="gs-panel" aria-label="Daftar soal review">
              <div className="gs-filters" role="group" aria-label="Saring soal">
                {(
                  [
                    ["semua", "SEMUA"],
                    ["salah", `SALAH (${salahAll})`],
                    ["benar", `BENAR (${benar})`],
                  ] as const
                ).map(([f, label]) => (
                  <button
                    key={f}
                    type="button"
                    className="sp-chip sp-chip-btn sp-fs14"
                    aria-pressed={reviewFilter === f}
                    style={{
                      background: reviewFilter === f ? COLOR.apricot : "#fff",
                    }}
                    onClick={() => changeReviewFilter(f)}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <ol className="gs-list gs-rev-list">
                {list.map((i) => {
                  const ok = answers[i]?.status === "benar";
                  return (
                    <li key={i}>
                      <button
                        type="button"
                        className="gs-rev-row"
                        aria-current={i === reviewQ ? "true" : undefined}
                        style={{
                          background: i === reviewQ ? COLOR.apricot : COLOR.paper,
                        }}
                        onClick={() => setReviewQ(i)}
                      >
                        <span className="gs-no">{round.indexOf(i) + 1}</span>
                        <span className="gs-rev-topic">{questions[i].topic}</span>
                        <span
                          className="sp-chip sp-fs13"
                          style={{ background: ok ? GREEN : RED }}
                        >
                          {ok ? "BENAR" : answers[i]?.status === "salah" ? "SALAH" : "LEWAT"}
                        </span>
                      </button>
                    </li>
                  );
                })}
                {list.length === 0 && <li className="sp-empty">Tidak ada soal di sini.</li>}
              </ol>
            </nav>

            <section className="gs-panel gs-review-main" aria-label={`Soal ${no}`}>
              <div className="gs-chips">
                <span className="sp-chip sp-fs14">SOAL {no}</span>
                <span className="sp-chip sp-fs14">{rq.topic}</span>
                <span className="sp-chip sp-fs14" style={{ background: COLOR.peach }}>
                  {rq.level}
                </span>
              </div>
              <p className="gs-qtext gs-qtext-sm">{rq.text}</p>
              <div className="gs-options">
                {rq.options.map((o, i) => {
                  const correct = i === rq.answer;
                  const mine = ra?.choice === i;
                  return (
                    <Option
                      key={i}
                      index={i}
                      text={o}
                      tone={correct ? "correct" : mine ? "wrong" : "faded"}
                      tag={
                        correct
                          ? mine
                            ? "JAWABANMU · BENAR"
                            : "JAWABAN BENAR"
                          : mine
                            ? "JAWABANMU"
                            : undefined
                      }
                    />
                  );
                })}
              </div>
              <div className="gs-explain">
                <h2>PEMBAHASAN</h2>
                <p>{rq.explanation}</p>
              </div>
              <div className="gs-actions">
                <button
                  type="button"
                  className="sp-btn sp-paper sp-btn-sm"
                  disabled={at <= 0}
                  onClick={() => setReviewQ(list[at - 1])}
                >
                  &lt; SEBELUMNYA
                </button>
                <div className="sp-spacer" />
                <button
                  type="button"
                  className="sp-btn sp-btn-sm"
                  style={{ background: COLOR.apricot }}
                  title={SOON}
                >
                  ULANG BESOK
                </button>
                <button
                  type="button"
                  className="sp-btn sp-btn-sm"
                  style={{ background: COLOR.peach }}
                  disabled={lossAdded.includes(`q${reviewQ}`)}
                  onClick={() =>
                    addLoss(`q${reviewQ}`, rq.topic, `Dari Gym (${title}): ${rq.text.replace(/\s+/g, " ")}`)
                  }
                >
                  {lossAdded.includes(`q${reviewQ}`) ? "SUDAH DI MATERI LOSS" : "TAMBAH KE MATERI LOSS"}
                </button>
                {at >= 0 && at < list.length - 1 ? (
                  <button
                    type="button"
                    className="sp-btn sp-hot sp-btn-sm"
                    onClick={() => setReviewQ(list[at + 1])}
                  >
                    SELANJUTNYA &gt;
                  </button>
                ) : (
                  <button
                    type="button"
                    className="sp-btn sp-hot sp-btn-sm"
                    onClick={() => setView("hasil")}
                  >
                    KE HASIL &gt;
                  </button>
                )}
              </div>
              {lossError && (
                <p className="sp-error" role="alert">
                  {lossError}
                </p>
              )}
            </section>
          </div>
        </div>

        <div className="sp-grass" />
      </main>
    );
  }

  /* ---------- Tampilan: Mengerjakan soal & umpan balik ---------- */
  const ok = ans?.status === "benar";
  const answeredCount = benar + salah;

  return (
    <main className="sp-page">
      <TopBar title={upper} color={COLOR.peach}>
        <span className="sp-chip sp-white sp-fs18">MODE: LATIHAN</span>
        <span className="sp-chip sp-white sp-fs18" aria-label={`Streak ${streak} benar berturut-turut`}>
          STREAK {streak}
        </span>
      </TopBar>

      <div className="sp-content">
        <div className="gs-row">
          <div className="gs-main">
            <div className="gs-progress-row">
              <span className="sp-chip sp-fs18" style={{ background: COLOR.apricot }}>
                SOAL {pos + 1} DARI {total}
              </span>
              <div
                className="gs-bar"
                role="progressbar"
                aria-label="Soal terjawab"
                aria-valuemin={0}
                aria-valuemax={total}
                aria-valuenow={answeredCount}
              >
                <span style={{ width: `${(answeredCount / total) * 100}%` }} />
              </div>
            </div>

            <section className="gs-card" aria-label={`Soal ${pos + 1}`}>
              <div className="gs-chips">
                <span className="sp-chip sp-fs14">{matkul.toUpperCase()}</span>
                <span className="sp-chip sp-fs14">{q.topic.toUpperCase()}</span>
                <span className="sp-chip sp-fs14" style={{ background: COLOR.apricot }}>
                  {q.level}
                </span>
              </div>
              <p className="gs-qtext">{q.text}</p>
            </section>

            <div className="gs-options" role="group" aria-label="Pilihan jawaban">
              {q.options.map((o, i) => {
                if (!done)
                  return (
                    <Option
                      key={i}
                      index={i}
                      text={o}
                      tone={selected === i ? "selected" : "idle"}
                      tag={selected === i ? "DIPILIH" : undefined}
                      onClick={() => choose(i)}
                    />
                  );
                const correct = i === q.answer;
                const mine = ans?.choice === i;
                return (
                  <Option
                    key={i}
                    index={i}
                    text={o}
                    tone={correct ? "correct" : mine ? "wrong" : "dim"}
                    tag={
                      correct ? (ok ? "BENAR" : "JAWABAN BENAR") : mine ? "JAWABANMU" : undefined
                    }
                  />
                );
              })}
            </div>

            {done ? (
              <>
                <section className={`gs-feedback ${ok ? "gs-ok" : "gs-bad"}`} role="status">
                  <Panda className="gs-panda-sm" follow={false} mood={ok ? "happy" : "sad"} />
                  <div>
                    <h2>{ok ? "BENAR! Mantap, lanjutkan!" : "BELUM TEPAT, tidak apa-apa!"}</h2>
                    <p>Pembahasan: {q.explanation}</p>
                  </div>
                </section>
                <div className="gs-actions">
                  {!ok && (
                    <button
                      type="button"
                      className="sp-btn sp-btn-sm"
                      style={{ background: COLOR.peach }}
                      disabled={lossAdded.includes(`q${qIdx}`)}
                      onClick={() =>
                        addLoss(`q${qIdx}`, q.topic, `Dari Gym (${title}): ${q.text.replace(/\s+/g, " ")}`)
                      }
                    >
                      {lossAdded.includes(`q${qIdx}`) ? "SUDAH DI MATERI LOSS" : "TAMBAH KE MATERI LOSS"}
                    </button>
                  )}
                  <div className="sp-spacer" />
                  <button
                    type="button"
                    className="sp-btn sp-hot gs-btn-xl"
                    onClick={() => advance(answers)}
                  >
                    LANJUT &gt;
                  </button>
                </div>
                {lossError && (
                  <p className="sp-error" role="alert">
                    {lossError}
                  </p>
                )}
              </>
            ) : (
              <div className="gs-actions">
                <button
                  type="button"
                  className="sp-btn sp-paper sp-btn-lg"
                  aria-expanded={hint}
                  onClick={() => setHint(!hint)}
                >
                  PETUNJUK
                </button>
                <button type="button" className="sp-btn sp-paper sp-btn-lg" onClick={skip}>
                  LEWATI
                </button>
                <div className="sp-spacer" />
                <button
                  type="button"
                  className="sp-btn sp-hot gs-btn-xl"
                  onClick={submit}
                  disabled={selected === null}
                >
                  JAWAB &gt;
                </button>
              </div>
            )}
          </div>

          <aside className="gs-side">
            <nav className="gs-panel" aria-labelledby="gs-daftar">
              <h2 id="gs-daftar" className="gs-panel-title">
                DAFTAR SOAL
              </h2>
              <ol className="gs-grid">
                {round.map((i, p) => (
                  <li key={i}>
                    <button
                      type="button"
                      className="gs-num"
                      style={{ background: numColor(answers[i], p === pos) }}
                      aria-current={p === pos ? "step" : undefined}
                      aria-label={`Soal ${p + 1}${
                        answers[i] ? `, ${answers[i].status === "lewati" ? "dilewati" : answers[i].status}` : ""
                      }`}
                      onClick={() => goTo(p)}
                    >
                      {p + 1}
                    </button>
                  </li>
                ))}
              </ol>
            </nav>

            {done ? (
              <section className="gs-panel gs-panel-paper" aria-labelledby="gs-sesi">
                <h2 id="gs-sesi" className="gs-panel-title gs-fs18">
                  SESI INI
                </h2>
                <div className="gs-chips">
                  <span className="sp-chip sp-fs14" style={{ background: GREEN }}>
                    BENAR {benar}
                  </span>
                  <span className="sp-chip sp-fs14" style={{ background: RED }}>
                    SALAH {salah}
                  </span>
                  <span className="sp-chip sp-white sp-fs14">SISA {sisa}</span>
                </div>
              </section>
            ) : (
              <section className="gs-panel gs-panel-paper gs-panda-card" aria-live="polite">
                <Panda className="gs-panda-lg" follow={false} />
                <p>
                  {hint ? `Petunjuk: ${q.hint}` : "Pelan-pelan, baca soalnya dulu ya!"}
                </p>
              </section>
            )}
          </aside>
        </div>
      </div>

      <div className="sp-grass" />
    </main>
  );
}
