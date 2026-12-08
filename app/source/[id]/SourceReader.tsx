"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { loginHref } from "../../auth";
import AuthStatus from "../../components/AuthStatus";
import { useAuth } from "../../components/AuthProvider";
import LockedLink from "../../components/LockedLink";
import Panda from "../../components/Panda";
import { COLOR, FILE_COLOR } from "../../data";
import {
  deleteSource,
  downloadSourceFile,
  formatDate,
  formatSize,
  getSource,
  getSourceChat,
  isPdfSource,
  loadSourcePdfUrl,
  readQuestionFile,
  saveGymSet,
  saveSourceChat,
  updateSource,
  type ChatMsg,
  type Source,
} from "../../lib/sources";
import { callAi } from "../../lib/store";
import { generateGymSet, outlineOf } from "../gymSet";

type Loaded = { key: string; source: Source | null; error: string };

/* ---------- Pembungkus: muat source milik akun ---------- */

export default function SourceReader({ sourceId }: { sourceId: number }) {
  const { user, loading } = useAuth();
  const [state, setState] = useState<Loaded | null>(null);
  const key = user ? `${user.username}#${sourceId}` : "";

  useEffect(() => {
    if (!key) return;
    let cancelled = false;
    getSource(sourceId)
      .then((source) => {
        if (!cancelled) setState({ key, source, error: "" });
      })
      .catch((e: Error & { status?: number }) => {
        if (cancelled) return;
        setState({
          key,
          source: null,
          error: e.status === 404 ? "Source ini tidak ada di akunmu." : e.message,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [key, sourceId]);

  const current = state?.key === key ? state : null;
  const guest = !loading && !user;

  if (!current?.source) {
    return (
      <main className="sp-page">
        <div className="sp-content">
          <p className="sp-empty" role="status">
            {guest ? "Masuk dulu untuk membuka source milikmu." : current?.error || "Membuka source..."}
          </p>
          {guest ? (
            <Link href={loginHref(`/source/${sourceId}`)} className="sp-btn sp-hot">
              MASUK
            </Link>
          ) : (
            current?.error && (
              <Link href="/source" className="sp-btn sp-paper">
                &lt; KEMBALI KE SOURCE
              </Link>
            )
          )}
        </div>
        <div className="sp-grass" />
      </main>
    );
  }

  return (
    <ReaderView
      key={current.source.id}
      source={current.source}
      onChange={(source) => setState({ key, source, error: "" })}
    />
  );
}

/* ---------- Tampilan baca ---------- */

function ReaderView({ source, onChange }: { source: Source; onChange: (s: Source) => void }) {
  const router = useRouter();
  const importRef = useRef<HTMLInputElement>(null);
  const [active, setActive] = useState(0);
  const [gen, setGen] = useState<"" | "ai" | "import">("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [draftTitle, setDraftTitle] = useState(source.title);
  const [draft, setDraft] = useState(source.content);
  const [saving, setSaving] = useState(false);
  // Lampiran PDF ditampilkan sebagai file aslinya; TEKS = hasil ekstrak.
  const pdf = isPdfSource(source);
  const [view, setView] = useState<"pdf" | "teks">(pdf ? "pdf" : "teks");
  const showPdf = pdf && view === "pdf";

  // Index blok = anchor daftar isi (outlineOf memakai pemisah yang sama).
  const blocks = source.content.split(/\n\s*\n/);
  const hasText = source.content.trim().length > 0;
  const sections = outlineOf(source.content);
  const words = source.content.trim() ? source.content.trim().split(/\s+/).length : 0;
  const minutes = Math.max(1, Math.round(words / 200));
  const gymSet = source.gymSet;

  function setGym(next: Source["gymSet"]) {
    onChange({ ...source, gymSet: next });
  }

  async function makeWithAi() {
    setGen("ai");
    setError("");
    setStatus("");
    try {
      const set = await generateGymSet(source.id, source);
      setGym({ slug: set.slug, title: set.title, questionCount: set.questionCount, origin: set.origin });
      setStatus(`${set.questionCount} soal AI sudah masuk ke Soal / Gym.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setGen("");
    }
  }

  async function importJson(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setGen("import");
    setError("");
    setStatus("");
    try {
      const parsed = await readQuestionFile(file);
      const set = await saveGymSet(source.id, { ...parsed, origin: "manual" });
      setGym({ slug: set.slug, title: set.title, questionCount: set.questionCount, origin: set.origin });
      setStatus(`${set.questionCount} soal dari ${file.name} sudah masuk ke Soal / Gym.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setGen("");
    }
  }

  async function saveEdit() {
    setSaving(true);
    setError("");
    try {
      const updated = await updateSource(source.id, { title: draftTitle.trim(), content: draft });
      onChange(updated);
      setEditing(false);
      if (gymSet && draft.trim() !== source.content.trim()) {
        setStatus("Isi tersimpan. Soal Gym tidak berubah otomatis; buat ulang kalau perlu.");
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function removeSource() {
    if (!window.confirm(`Hapus "${source.title}" beserta berkas dan soal Gym-nya?`)) return;
    setError("");
    try {
      await deleteSource(source.id);
      router.push("/source");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function download() {
    setError("");
    downloadSourceFile(source).catch((e: Error) => setError(e.message));
  }

  return (
    <main className="sp-page">
      <header className="sp-top">
        <Link href="/source" className="sp-btn sp-paper">
          &lt; SOURCE
        </Link>
        <p className="sp-title" style={{ background: COLOR.apricot }}>
          SOURCE TERDAHULU
        </p>
        <div className="sp-spacer" />
        <LockedLink href="/kalender" className="sp-btn sp-white">
          JADWAL KULIAH
        </LockedLink>
        <AuthStatus variant="sub" />
      </header>

      <div className="sp-content">
        <div className="sr-layout">
          {/* Kiri: daftar isi & lampiran */}
          <aside className="sr-side">
            <nav className="gs-panel sr-toc" aria-labelledby="sr-toc">
              <h2 id="sr-toc" className="gs-panel-title gs-fs18">
                DAFTAR ISI
              </h2>
              {!hasText ? (
                <p className="sr-muted sr-small">Belum ada teks materi.</p>
              ) : (
                <ol>
                  {(sections.length ? sections : [{ id: "bagian-0", title: "Isi Materi", index: 0 }]).map(
                    (s, i) => (
                      <li key={s.id + s.title}>
                        <a
                          href={`#${s.id}`}
                          className="sr-toc-link"
                          aria-current={active === i ? "location" : undefined}
                          onClick={(e) => {
                            setActive(i);
                            // Daftar isi menunjuk ke teks: pindah dari PDF dulu.
                            if (showPdf && !editing) {
                              e.preventDefault();
                              setView("teks");
                              setTimeout(() => document.getElementById(s.id)?.scrollIntoView(), 0);
                            }
                          }}
                        >
                          {i + 1}. {s.title}
                        </a>
                      </li>
                    ),
                  )}
                </ol>
              )}
            </nav>
            <section className="gs-panel gs-panel-paper sr-attach" aria-labelledby="sr-lampiran">
              <h2 id="sr-lampiran" className="gs-panel-title gs-fs18">
                LAMPIRAN
              </h2>
              <span className="sp-chip sp-fs14" style={{ background: FILE_COLOR[source.type] }}>
                {source.type}
              </span>
              {source.file ? (
                <>
                  <p className="sr-file">
                    {source.file.name} · {formatSize(source.file.size)}
                  </p>
                  <button type="button" className="sp-btn sp-btn-sm sp-white" onClick={download}>
                    UNDUH
                  </button>
                </>
              ) : (
                <p className="sr-file sr-muted">Tidak ada berkas yang dilampirkan.</p>
              )}
            </section>
          </aside>

          {/* Tengah: isi materi */}
          <article className="sr-article">
            <div className="sp-chips">
              <span className="sp-chip sp-fs14" style={{ background: COLOR.apricot }}>
                {source.matkul.name}
              </span>
              <span className="sp-chip sp-fs14" style={{ background: COLOR.peach }}>
                {source.type}
              </span>
              <span className="sp-chip sp-fs14">{source.access}</span>
            </div>
            <h1 className="sr-h1">{source.title}</h1>
            <p className="sr-meta">
              Diunggah oleh kamu · {formatDate(source.createdAt)}
              {words > 0 && ` · ${minutes} menit baca`}
            </p>
            <hr className="sr-rule" />

            {pdf && !editing && (
              <div className="sr-views" role="group" aria-label="Tampilan materi">
                <button
                  type="button"
                  className={`sp-btn sp-btn-sm ${view === "pdf" ? "sp-hot" : "sp-white"}`}
                  aria-pressed={view === "pdf"}
                  onClick={() => setView("pdf")}
                >
                  PDF ASLI
                </button>
                <button
                  type="button"
                  className={`sp-btn sp-btn-sm ${view === "teks" ? "sp-hot" : "sp-white"}`}
                  aria-pressed={view === "teks"}
                  onClick={() => setView("teks")}
                >
                  TEKS
                </button>
              </div>
            )}
            {/* Tetap terpasang saat pindah ke TEKS supaya PDF tidak diunduh ulang. */}
            {pdf && <PdfViewer source={source} hidden={!showPdf || editing} />}

            {editing ? (
              <div className="sr-edit">
                <label className="sp-label" htmlFor="sr-judul">
                  JUDUL
                </label>
                <input
                  id="sr-judul"
                  className="sp-input su-input"
                  value={draftTitle}
                  maxLength={120}
                  onChange={(e) => setDraftTitle(e.target.value)}
                />
                <label className="sp-label" htmlFor="sr-draft">
                  ISI MATERI
                </label>
                <textarea
                  id="sr-draft"
                  className="sp-input sr-textarea"
                  value={draft}
                  maxLength={200000}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Tempel atau ketik isi materi di sini. Pisahkan paragraf dengan baris kosong."
                />
                <div className="gs-actions">
                  <button type="button" className="sp-btn sp-btn-sm sp-white" onClick={removeSource}>
                    HAPUS SOURCE
                  </button>
                  <div className="sp-spacer" />
                  <button
                    type="button"
                    className="sp-btn sp-btn-sm sp-paper"
                    disabled={saving}
                    onClick={() => {
                      setDraft(source.content);
                      setDraftTitle(source.title);
                      setEditing(false);
                    }}
                  >
                    BATAL
                  </button>
                  <button
                    type="button"
                    className="sp-btn sp-btn-sm sp-hot"
                    disabled={saving || !draftTitle.trim()}
                    onClick={saveEdit}
                  >
                    {saving ? "MENYIMPAN..." : "SIMPAN"}
                  </button>
                </div>
              </div>
            ) : showPdf ? null : hasText ? (
              <section className="sr-section">
                {blocks.map((p, i) =>
                  p.trim() ? (
                    <p key={i} id={`bagian-${i}`} className="sr-text">
                      {p.trim()}
                    </p>
                  ) : null,
                )}
              </section>
            ) : (
              <p className="sr-muted">
                Teks materi belum ada (berkasnya mungkin hasil scan). Klik EDIT untuk menempel isi
                materinya supaya bisa dibaca, ditanyakan ke AI, dan dibuat soal.
              </p>
            )}

            {!editing && (
              <button
                type="button"
                className="sp-btn sp-btn-sm sp-paper sr-edit-btn"
                onClick={() => {
                  setDraft(source.content);
                  setDraftTitle(source.title);
                  setEditing(true);
                }}
              >
                EDIT / HAPUS
              </button>
            )}

            <hr className="sr-rule" />
            <div className="gs-actions">
              <Link href="/source" className="sp-btn sp-btn-sm sp-paper">
                &lt; KEMBALI
              </Link>
              <div className="sp-spacer" />
              {gymSet && !gen && (
                <Link href={`/gym/${gymSet.slug}`} className="sp-btn sp-btn-sm sp-tangerine">
                  LIHAT DI GYM ({gymSet.questionCount} SOAL)
                </Link>
              )}
              <button
                type="button"
                className="sp-btn sp-btn-sm sp-white"
                disabled={!!gen}
                title="Berkas .json berisi { title, questions: [...] }"
                onClick={() => importRef.current?.click()}
              >
                {gen === "import" ? "MENGIMPOR..." : "IMPOR SOAL (JSON)"}
              </button>
              <input
                ref={importRef}
                type="file"
                accept=".json,application/json"
                className="sp-visually-hidden"
                tabIndex={-1}
                aria-label="Pilih berkas soal JSON"
                onChange={importJson}
              />
              <button
                type="button"
                className="sp-btn sp-btn-sm sp-hot"
                disabled={!!gen || !hasText}
                onClick={makeWithAi}
              >
                {gen === "ai"
                  ? "AI SEDANG MEMBUAT SOAL..."
                  : gymSet
                    ? "BUAT ULANG DENGAN AI"
                    : "BUAT SOAL GYM DENGAN AI >"}
              </button>
            </div>
            <p className="sr-status" role="status">
              {status}
            </p>
            {error && (
              <p className="sp-error" role="alert">
                {error}
              </p>
            )}
          </article>

          {/* Kanan: tanya AI */}
          <AiChat source={source} section={sections[active]?.title} />
        </div>
      </div>

      <div className="sp-grass" />
    </main>
  );
}

/* ---------- PDF asli di tengah ---------- */

type PdfState = { key: string; url: string; error: string };

function PdfViewer({ source, hidden }: { source: Source; hidden: boolean }) {
  const [state, setState] = useState<PdfState | null>(null);
  // Berkas diganti = updatedAt berubah = muat ulang.
  const key = `${source.id}@${source.updatedAt}`;

  useEffect(() => {
    let cancelled = false;
    let url = "";
    loadSourcePdfUrl(source.id)
      .then((u) => {
        if (cancelled) {
          URL.revokeObjectURL(u);
          return;
        }
        url = u;
        setState({ key, url: u, error: "" });
      })
      .catch((e: Error) => {
        if (!cancelled) setState({ key, url: "", error: e.message });
      });
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [key, source.id]);

  const current = state?.key === key ? state : null;
  const name = source.file?.name ?? "materi.pdf";

  return (
    <div className="sr-pdf" hidden={hidden}>
      {current?.url ? (
        <>
          <iframe className="sr-pdf-frame" src={`${current.url}#view=FitH`} title={`PDF asli: ${name}`} />
          <a className="sr-pdf-open" href={current.url} target="_blank" rel="noopener noreferrer">
            BUKA PDF DI TAB BARU
          </a>
        </>
      ) : (
        <p className={current?.error ? "sp-error" : "sr-muted"} role="status">
          {current?.error || "Membuka file PDF..."}
        </p>
      )}
    </div>
  );
}

/* ---------- Panel Chat Panda ---------- */

type Msg = ChatMsg & { error?: boolean };

type ChatState =
  | { status: "loading" }
  | { status: "error"; error: string }
  | { status: "none" }
  | { status: "ready"; notes: string; readAt: string; messages: Msg[] };

function AiChat({ source, section }: { source: Source; section?: string }) {
  const [chat, setChat] = useState<ChatState>({ status: "loading" });
  const [reading, setReading] = useState(false);
  const [readError, setReadError] = useState("");
  const [saveError, setSaveError] = useState("");
  const [text, setText] = useState("");
  const [pending, setPending] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const listRef = useRef<HTMLDivElement>(null);
  const pdf = isPdfSource(source);
  const canRead = pdf || source.content.trim().length > 0;

  // Sesi yang sudah tersimpan: kembali ke halaman tidak perlu membaca ulang.
  useEffect(() => {
    let cancelled = false;
    getSourceChat(source.id)
      .then((saved) => {
        if (cancelled) return;
        setChat(
          saved
            ? { status: "ready", notes: saved.notes, readAt: saved.readAt, messages: saved.messages }
            : { status: "none" },
        );
      })
      .catch((e: Error) => {
        if (!cancelled) setChat({ status: "error", error: e.message });
      });
    return () => {
      cancelled = true;
    };
  }, [source.id, attempt]);

  const messages = chat.status === "ready" ? chat.messages : [];

  // Gulir ke pesan terbaru.
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [chat, pending, reading]);

  const stale =
    chat.status === "ready" && new Date(source.updatedAt).getTime() > new Date(chat.readAt).getTime();

  async function startReading() {
    if (reading) return;
    setReading(true);
    setReadError("");
    setSaveError("");
    try {
      const { notes, greeting } = await callAi<{ notes: string; greeting: string }>("baca", {
        sourceId: source.id,
      });
      const first: Msg[] = [{ role: "assistant", content: greeting }];
      const saved = await saveSourceChat(source.id, { notes, messages: first });
      setChat({ status: "ready", notes: saved.notes, readAt: saved.readAt, messages: saved.messages });
    } catch (e) {
      setReadError((e as Error).message);
    } finally {
      setReading(false);
    }
  }

  function rereadSource() {
    if (
      !window.confirm(
        "Panda akan membaca ulang materi ini dan riwayat chat-nya dihapus. Lanjutkan?",
      )
    )
      return;
    void startReading();
  }

  async function send(question: string) {
    const q = question.trim();
    if (!q || pending || chat.status !== "ready") return;
    const { notes } = chat;
    const history: ChatMsg[] = [
      ...chat.messages.filter((m) => !m.error).map(({ role, content }) => ({ role, content })),
      { role: "user", content: q },
    ];
    setChat({ ...chat, messages: [...chat.messages, { role: "user", content: q }] });
    setText("");
    setPending(true);
    setSaveError("");
    let reply: string;
    try {
      reply = (
        await callAi<{ reply: string }>("chat", {
          source: {
            title: source.title,
            matkul: source.matkul.name,
            outline: outlineOf(source.content).map((s) => s.title),
            content: source.content,
          },
          notes,
          messages: history,
        })
      ).reply;
    } catch (e) {
      setChat((c) =>
        c.status === "ready"
          ? { ...c, messages: [...c.messages, { role: "assistant", content: (e as Error).message, error: true }] }
          : c,
      );
      setPending(false);
      return;
    }
    setChat((c) =>
      c.status === "ready" ? { ...c, messages: [...c.messages, { role: "assistant", content: reply }] } : c,
    );
    setPending(false);
    try {
      await saveSourceChat(source.id, { messages: [...history, { role: "assistant", content: reply }] });
    } catch (e) {
      setSaveError(`Chat belum tersimpan: ${(e as Error).message}`);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(text);
  }

  const ready = chat.status === "ready";
  const suggestions = [
    ["RANGKUM MATERI", "Rangkum materi ini dalam poin-poin singkat."],
    [
      "JELASKAN ULANG",
      section
        ? `Jelaskan ulang bagian "${section}" dengan bahasa yang lebih sederhana.`
        : "Jelaskan ulang inti materi ini dengan bahasa yang lebih sederhana.",
    ],
    ["BUAT 5 SOAL", "Buatkan 5 soal latihan singkat dari materi ini beserta jawabannya."],
  ] as const;

  return (
    <aside className="gs-panel gs-panel-paper sr-chat" aria-labelledby="sr-chat">
      <div className="sr-chat-head">
        <Panda className="sr-chat-panda" follow={false} />
        <h2 id="sr-chat" className="gs-panel-title">
          CHAT PANDA
        </h2>
        <div className="sp-spacer" />
        {ready && (
          <button
            type="button"
            className="sp-chip sp-chip-btn sp-fs13 sp-white"
            disabled={reading || pending}
            onClick={rereadSource}
            title="Panda membaca ulang materi; riwayat chat dihapus"
          >
            {reading ? "MEMBACA..." : "BACA ULANG"}
          </button>
        )}
      </div>
      <p className="sr-muted sr-small">
        {ready
          ? "Panda sudah membaca materi ini. Jawaban AI bisa keliru, cek lagi ke materinya ya."
          : "Panda perlu membaca materinya dulu sebelum bisa menjawab pertanyaanmu."}
      </p>
      {stale && !reading && (
        <p className="sr-chat-note" role="status">
          Materi diubah setelah Panda membacanya. Tekan BACA ULANG supaya Panda tahu isi terbarunya.
        </p>
      )}

      <div className="sr-chat-list" ref={listRef} aria-live="polite">
        {chat.status === "loading" && <p className="sr-bubble sr-ai sr-typing">Membuka Chat Panda...</p>}
        {chat.status === "error" && (
          <div className="sr-chat-start">
            <p className="sr-bubble sr-err">{chat.error}</p>
            <button
              type="button"
              className="sp-btn sp-btn-sm sp-white"
              onClick={() => {
                setChat({ status: "loading" });
                setAttempt((n) => n + 1);
              }}
            >
              COBA LAGI
            </button>
          </div>
        )}
        {chat.status === "none" && !reading && (
          <div className="sr-chat-start">
            <p className="sr-bubble sr-ai">
              {canRead
                ? `Halo! Tekan MULAI CHAT PANDA supaya aku membaca ${pdf ? "file PDF asli" : "isi materi"} "${source.title}" dulu. Setelah itu tanya apa saja, aku jawab berdasarkan materinya.`
                : "Materi ini belum punya isi yang bisa kubaca. Klik EDIT untuk menempel teks materinya dulu ya."}
            </p>
            <button
              type="button"
              className="sp-btn sp-hot sr-chat-start-btn"
              disabled={!canRead}
              onClick={() => void startReading()}
            >
              MULAI CHAT PANDA
            </button>
          </div>
        )}
        {messages.map((m, i) => (
          <p
            key={i}
            className={`sr-bubble ${m.role === "user" ? "sr-user" : m.error ? "sr-err" : "sr-ai"}`}
          >
            <span className="sp-visually-hidden">{m.role === "user" ? "Kamu: " : "Panda: "}</span>
            {m.content}
          </p>
        ))}
        {reading && (
          <p className="sr-bubble sr-ai sr-typing">
            Panda sedang membaca {pdf ? "file PDF" : "materi"}... (bisa sampai 1-2 menit)
          </p>
        )}
        {readError && !reading && <p className="sr-bubble sr-err">{readError}</p>}
        {pending && <p className="sr-bubble sr-ai sr-typing">Panda sedang mengetik...</p>}
      </div>
      {saveError && (
        <p className="sp-error sr-small" role="alert">
          {saveError}
        </p>
      )}

      <div className="sp-chips">
        {suggestions.map(([label, prompt]) => (
          <button
            key={label}
            type="button"
            className="sp-chip sp-chip-btn sp-fs13 sp-white"
            disabled={!ready || pending || reading}
            onClick={() => send(prompt)}
          >
            {label}
          </button>
        ))}
      </div>

      <form className="sr-chat-form" onSubmit={onSubmit}>
        <label htmlFor="sr-q" className="sp-visually-hidden">
          Pertanyaan untuk Panda
        </label>
        <input
          id="sr-q"
          className="sp-input sr-chat-input"
          placeholder={ready ? "Tulis pertanyaan..." : "Tekan MULAI CHAT PANDA dulu"}
          value={text}
          maxLength={2000}
          disabled={!ready || reading}
          onChange={(e) => setText(e.target.value)}
        />
        <button
          type="submit"
          className="sp-btn sp-btn-sm sp-hot"
          disabled={!ready || pending || reading || !text.trim()}
        >
          KIRIM
        </button>
      </form>
    </aside>
  );
}
