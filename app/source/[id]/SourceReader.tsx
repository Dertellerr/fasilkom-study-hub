"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import Panda from "../../components/Panda";
import { COLOR, FILE_COLOR, matkulLabel } from "../../data";
import { userSourceInfo, type SourceInfo } from "../../lib/sources";
import {
  aiSlug,
  callAi,
  deleteAiSet,
  deleteUserSource,
  downloadBlob,
  generateAiSet,
  updateUserSourceContent,
  useAiSets,
  useHydrated,
  useUserSources,
} from "../../lib/store";

const SOON = "Segera hadir";
const SKELETON = [100, 94, 97, 72];

/* ---------- Pembungkus: source bawaan atau unggahan ---------- */

export default function SourceReader({
  source,
  userId,
}: {
  source?: SourceInfo;
  userId?: string;
}) {
  const hydrated = useHydrated();
  const userSources = useUserSources();
  const own = userId ? userSources.find((s) => s.id === userId) : undefined;
  const info = source ?? (own ? userSourceInfo(own) : undefined);

  if (!info) {
    return (
      <main className="sp-page">
        <div className="sp-content">
          <p className="sp-empty" role="status">
            {hydrated
              ? "Source ini tidak ada di browser ini. Mungkin sudah dihapus atau diunggah di perangkat lain."
              : "Membuka source..."}
          </p>
          {hydrated && (
            <Link href="/source" className="sp-btn sp-paper">
              &lt; KEMBALI KE SOURCE
            </Link>
          )}
        </div>
        <div className="sp-grass" />
      </main>
    );
  }
  return <ReaderView key={info.id} info={info} />;
}

/* ---------- Tampilan baca ---------- */

function ReaderView({ info }: { info: SourceInfo }) {
  const router = useRouter();
  const aiSets = useAiSets();
  const aiSet = aiSets.find((s) => s.slug === aiSlug(info.id));
  const [active, setActive] = useState(0);
  const [gen, setGen] = useState<"idle" | "loading" | "done">("idle");
  const [genError, setGenError] = useState("");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(info.content);
  const [fileMissing, setFileMissing] = useState(false);

  const minutes = Math.max(
    3,
    info.content ? Math.round(info.content.split(/\s+/).length / 200) : info.outline.length * 2,
  );
  const paragraphs = info.content.split(/\n\s*\n/).filter((p) => p.trim());

  async function makeQuestions(src: SourceInfo) {
    setGen("loading");
    setGenError("");
    try {
      await generateAiSet(src);
      setGen("done");
    } catch (e) {
      setGen("idle");
      setGenError((e as Error).message);
    }
  }

  function saveEdit() {
    if (!info.user) return;
    const updated = { ...info, content: draft };
    updateUserSourceContent(info.id, draft);
    setEditing(false);
    // Isi source berubah: soal AI yang sudah ada dibuat ulang supaya sesuai.
    if (aiSet && draft !== info.content) void makeQuestions(updated);
  }

  function removeSource() {
    if (!window.confirm(`Hapus "${info.title}" dari browser ini?`)) return;
    deleteUserSource(info.id);
    if (aiSet) deleteAiSet(aiSet.slug);
    router.push("/source");
  }

  async function download() {
    if (!info.fileId || !info.fileName) return;
    setFileMissing(!(await downloadBlob(info.fileId, info.fileName)));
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
        <Link href="/kalender" className="sp-btn sp-white">
          JADWAL KULIAH
        </Link>
        <Link href="/login" className="sp-btn sp-hot">
          MASUK
        </Link>
      </header>

      <div className="sp-content">
        <div className="sr-layout">
          {/* Kiri: daftar isi & lampiran */}
          <aside className="sr-side">
            <nav className="gs-panel sr-toc" aria-labelledby="sr-toc">
              <h2 id="sr-toc" className="gs-panel-title gs-fs18">
                DAFTAR ISI
              </h2>
              <ol>
                {info.outline.map((h, i) => (
                  <li key={h}>
                    <a
                      href={`#bagian-${i + 1}`}
                      className="sr-toc-link"
                      aria-current={active === i ? "location" : undefined}
                      onClick={() => setActive(i)}
                    >
                      {i + 1}. {h}
                    </a>
                  </li>
                ))}
              </ol>
            </nav>
            <section className="gs-panel gs-panel-paper sr-attach" aria-labelledby="sr-lampiran">
              <h2 id="sr-lampiran" className="gs-panel-title gs-fs18">
                LAMPIRAN
              </h2>
              <span className="sp-chip sp-fs14" style={{ background: FILE_COLOR[info.type] }}>
                {info.type}
              </span>
              {info.user && !info.fileId ? (
                <p className="sr-file sr-muted">Tidak ada berkas yang dilampirkan.</p>
              ) : (
                <>
                  <p className="sr-file">
                    {info.fileName ?? `${info.title}.${info.type.toLowerCase()}`}
                  </p>
                  <button
                    type="button"
                    className="sp-btn sp-btn-sm sp-white"
                    title={info.fileId ? undefined : SOON}
                    onClick={info.fileId ? download : undefined}
                  >
                    UNDUH
                  </button>
                </>
              )}
              {fileMissing && <p className="sp-error">Berkas tidak ditemukan di browser ini.</p>}
            </section>
          </aside>

          {/* Tengah: isi materi */}
          <article className="sr-article">
            <div className="sp-chips">
              <span className="sp-chip sp-fs14" style={{ background: COLOR.apricot }}>
                {matkulLabel(info.matkul)}
              </span>
              <span className="sp-chip sp-fs14" style={{ background: COLOR.peach }}>
                {info.type}
              </span>
              <span className="sp-chip sp-fs14">{info.tag}</span>
              <span className="sp-chip sp-fs14">{info.access}</span>
            </div>
            <h1 className="sr-h1">{info.title}</h1>
            <p className="sr-meta">
              Diunggah oleh {info.uploader} · {info.date} · {minutes} menit baca
            </p>
            <hr className="sr-rule" />

            {editing ? (
              <div className="sr-edit">
                <label className="sp-label" htmlFor="sr-draft">
                  ISI MATERI
                </label>
                <textarea
                  id="sr-draft"
                  className="sp-input sr-textarea"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Tempel atau ketik isi materi di sini. Pisahkan paragraf dengan baris kosong."
                />
                {aiSet && (
                  <p className="sp-hint">
                    Soal AI dari source ini akan dibuat ulang setelah isinya disimpan.
                  </p>
                )}
                <div className="gs-actions">
                  <button type="button" className="sp-btn sp-btn-sm sp-white" onClick={removeSource}>
                    HAPUS SOURCE
                  </button>
                  <div className="sp-spacer" />
                  <button
                    type="button"
                    className="sp-btn sp-btn-sm sp-paper"
                    onClick={() => {
                      setDraft(info.content);
                      setEditing(false);
                    }}
                  >
                    BATAL
                  </button>
                  <button type="button" className="sp-btn sp-btn-sm sp-hot" onClick={saveEdit}>
                    SIMPAN
                  </button>
                </div>
              </div>
            ) : paragraphs.length > 0 ? (
              <section className="sr-section" id="bagian-1">
                {paragraphs.map((p, i) => (
                  <p key={i} className="sr-text">
                    {p}
                  </p>
                ))}
              </section>
            ) : (
              info.outline.map((h, i) => (
                <section key={h} className="sr-section" id={`bagian-${i + 1}`}>
                  <h2 className="sr-h2">
                    {i + 1}. {h}
                  </h2>
                  <p className="sr-muted">
                    Isi bagian ini menyusul. Sementara ini baru kerangka materi.
                  </p>
                  <div className="sr-skeleton" aria-hidden="true">
                    {SKELETON.map((w, k) => (
                      <span key={k} style={{ width: `${(w + i * 7 + k * 3) % 40 + 60}%` }} />
                    ))}
                  </div>
                  {i === 1 && (
                    <div className="sr-example">
                      <span className="sp-chip sp-fs14" style={{ background: COLOR.apricot }}>
                        CONTOH
                      </span>
                      <div className="sr-skeleton" aria-hidden="true">
                        <span style={{ width: "88%" }} />
                        <span style={{ width: "64%" }} />
                      </div>
                    </div>
                  )}
                </section>
              ))
            )}

            {info.user && !editing && (
              <button
                type="button"
                className="sp-btn sp-btn-sm sp-paper sr-edit-btn"
                onClick={() => {
                  setDraft(info.content);
                  setEditing(true);
                }}
              >
                EDIT ISI
              </button>
            )}

            <hr className="sr-rule" />
            <div className="gs-actions">
              <Link href="/source" className="sp-btn sp-btn-sm sp-paper">
                &lt; KEMBALI
              </Link>
              <div className="sp-spacer" />
              {aiSet && gen !== "loading" && (
                <Link href={`/gym/${aiSet.slug}`} className="sp-btn sp-btn-sm sp-tangerine">
                  LIHAT DI GYM ({aiSet.questions.length} SOAL)
                </Link>
              )}
              <button
                type="button"
                className="sp-btn sp-btn-sm sp-hot"
                disabled={gen === "loading"}
                onClick={() => makeQuestions(info)}
              >
                {gen === "loading"
                  ? "AI SEDANG MEMBUAT SOAL..."
                  : aiSet
                    ? "BUAT ULANG SOAL GYM"
                    : "BUAT SOAL GYM DARI SOURCE INI >"}
              </button>
            </div>
            <p className="sr-status" role="status">
              {gen === "done" && "Soal baru sudah masuk ke Soal / Gym dengan label DARI SOURCE."}
            </p>
            {genError && (
              <p className="sp-error" role="alert">
                {genError}
              </p>
            )}
          </article>

          {/* Kanan: tanya AI */}
          <AiChat info={info} section={info.outline[active]} />
        </div>
      </div>

      <div className="sp-grass" />
    </main>
  );
}

/* ---------- Panel Tanya AI ---------- */

type Msg = { role: "user" | "assistant"; content: string; error?: boolean };

function AiChat({ info, section }: { info: SourceInfo; section?: string }) {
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
      `Jelaskan ulang bagian "${section ?? info.outline[0]}" dengan bahasa yang lebih sederhana.`,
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
          title: info.title,
          matkul: matkulLabel(info.matkul),
          outline: info.outline,
          content: info.content,
        },
        messages: history.map(({ role, content }) => ({ role, content })),
      });
      setMessages((m) => [...m, { role: "assistant", content: reply }]);
    } catch (e) {
      setMessages((m) => [
        ...m,
        { role: "assistant", content: (e as Error).message, error: true },
      ]);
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
            Halo! Aku bisa merangkum, menjelaskan ulang, atau membuat soal dari &ldquo;{info.title}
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
