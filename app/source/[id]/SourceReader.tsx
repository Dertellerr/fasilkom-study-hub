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
  readQuestionFile,
  saveGymSet,
  updateSource,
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
                          onClick={() => setActive(i)}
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
            ) : hasText ? (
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

/* ---------- Panel Tanya AI ---------- */

type Msg = { role: "user" | "assistant"; content: string; error?: boolean };

function AiChat({ source, section }: { source: Source; section?: string }) {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [pending, setPending] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);

  // Gulir ke pesan terbaru.
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, pending]);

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

  async function send(question: string) {
    const q = question.trim();
    if (!q || pending) return;
    const history = [...messages.filter((m) => !m.error), { role: "user" as const, content: q }];
    setMessages([...messages, { role: "user", content: q }]);
    setText("");
    setPending(true);
    try {
      const { reply } = await callAi<{ reply: string }>("chat", {
        source: {
          title: source.title,
          matkul: source.matkul.name,
          outline: outlineOf(source.content).map((s) => s.title),
          content: source.content,
        },
        messages: history.map(({ role, content }) => ({ role, content })),
      });
      setMessages((m) => [...m, { role: "assistant", content: reply }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: (e as Error).message, error: true }]);
    } finally {
      setPending(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(text);
  }

  return (
    <aside className="gs-panel gs-panel-paper sr-chat" aria-labelledby="sr-chat">
      <div className="sr-chat-head">
        <Panda className="sr-chat-panda" follow={false} />
        <h2 id="sr-chat" className="gs-panel-title">
          TANYA AI
        </h2>
        <span className="sp-chip sp-fs13 sp-white">CLAUDE</span>
      </div>
      <p className="sr-muted sr-small">
        Tanya apa saja tentang source ini. Jawaban AI bisa keliru, cek lagi ke materinya ya.
      </p>

      <div className="sr-chat-list" ref={listRef} aria-live="polite">
        {messages.length === 0 && (
          <p className="sr-bubble sr-ai">
            Halo! Aku bisa merangkum, menjelaskan ulang, atau membuat soal dari &ldquo;{source.title}
            &rdquo;.
          </p>
        )}
        {messages.map((m, i) => (
          <p
            key={i}
            className={`sr-bubble ${m.role === "user" ? "sr-user" : m.error ? "sr-err" : "sr-ai"}`}
          >
            <span className="sp-visually-hidden">{m.role === "user" ? "Kamu: " : "AI: "}</span>
            {m.content}
          </p>
        ))}
        {pending && <p className="sr-bubble sr-ai sr-typing">AI sedang mengetik...</p>}
      </div>

      <div className="sp-chips">
        {suggestions.map(([label, prompt]) => (
          <button
            key={label}
            type="button"
            className="sp-chip sp-chip-btn sp-fs13 sp-white"
            disabled={pending}
            onClick={() => send(prompt)}
          >
            {label}
          </button>
        ))}
      </div>

      <form className="sr-chat-form" onSubmit={onSubmit}>
        <label htmlFor="sr-q" className="sp-visually-hidden">
          Pertanyaan untuk AI
        </label>
        <input
          id="sr-q"
          className="sp-input sr-chat-input"
          placeholder="Tulis pertanyaan..."
          value={text}
          maxLength={2000}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" className="sp-btn sp-btn-sm sp-hot" disabled={pending || !text.trim()}>
          KIRIM
        </button>
      </form>
    </aside>
  );
}
