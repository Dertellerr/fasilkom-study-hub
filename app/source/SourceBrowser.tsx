"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { loginHref } from "../auth";
import { useAuth } from "../components/AuthProvider";
import { ChipSelect, ChipTabs } from "../components/Controls";
import { COLOR, FILE_COLOR } from "../data";
import { listMatkul, type Matkul } from "../lib/catatan";
import {
  SOURCE_TYPES,
  formatDate,
  listSources,
  type Source,
  type SourceAccess,
  type SourceType,
} from "../lib/sources";
import UploadModal from "./UploadModal";

const TYPE_OPTIONS = [
  { value: "all", label: "TIPE: SEMUA" },
  ...SOURCE_TYPES.map((t) => ({ value: t, label: `TIPE: ${t}` })),
] as { value: SourceType | "all"; label: string }[];

const ACCESS_OPTIONS = [
  { value: "all", label: "AKSES: SEMUA" },
  { value: "PRIVAT", label: "PRIVAT" },
  { value: "PUBLIK", label: "PUBLIK" },
] as { value: SourceAccess | "all"; label: string }[];

type Loaded = { username: string; sources: Source[]; matkul: Matkul[]; error: string };

export default function SourceBrowser() {
  const { user, loading } = useAuth();
  const username = user?.username ?? null;
  const [state, setState] = useState<Loaded | null>(null);
  const [retry, setRetry] = useState(0);
  const [matkul, setMatkul] = useState("all");
  const [type, setType] = useState<SourceType | "all">("all");
  const [access, setAccess] = useState<SourceAccess | "all">("all");
  const [origin, setOrigin] = useState<"all" | "upload" | "scele">("all");
  const [uploading, setUploading] = useState(false);

  // Source dan daftar matkul (sama dengan Catatan) milik akun yang login.
  useEffect(() => {
    if (!username) return;
    let cancelled = false;
    Promise.all([listSources(), listMatkul()])
      .then(([sources, matkulList]) => {
        if (!cancelled) setState({ username, sources, matkul: matkulList, error: "" });
      })
      .catch((e: Error) => {
        if (!cancelled) setState({ username, sources: [], matkul: [], error: e.message });
      });
    return () => {
      cancelled = true;
    };
  }, [username, retry]);

  if (!loading && !user) {
    return (
      <section className="sp-card sp-card-paper gym-note">
        <div className="gym-note-copy">
          <p className="gym-note-title">SOURCE TERSIMPAN DI AKUNMU</p>
          <p className="sp-card-sub">
            Masuk dengan SSO UI untuk mengunggah materi per mata kuliah dan membuat soal Gym
            dari materi itu.
          </p>
        </div>
        <Link href={loginHref("/source")} className="sp-btn sp-hot">
          MASUK
        </Link>
      </section>
    );
  }

  const current = state?.username === username ? state : null;
  const sources = current?.sources ?? [];
  const catalog = current?.matkul ?? [];

  const matkulOptions = [
    { value: "all", label: "SEMUA MATKUL" },
    ...catalog.map((m) => ({ value: String(m.id), label: m.name })),
  ];

  const items = sources.filter(
    (s) =>
      (matkul === "all" || String(s.matkul.id) === matkul) &&
      (type === "all" || s.type === type) &&
      (access === "all" || s.access === access) &&
      (origin === "all" || s.origin === origin),
  );

  function upsertMatkul(m: Matkul) {
    setState((prev) =>
      prev && !prev.matkul.some((x) => x.id === m.id) ? { ...prev, matkul: [...prev.matkul, m] } : prev,
    );
  }

  return (
    <>
      <div className="sp-row">
        <span className="sp-chip sp-fs20" style={{ background: COLOR.hot }}>
          SOURCE SAYA{current ? ` · ${sources.length}` : ""}
        </span>
        <div className="sp-spacer" />
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-tangerine"
          aria-haspopup="dialog"
          disabled={!current || catalog.length === 0}
          onClick={() => setUploading(true)}
        >
          + UPLOAD SOURCE
        </button>
      </div>

      <ChipTabs
        label="Asal source"
        size={18}
        options={[
          { value: "all", label: "SEMUA" },
          { value: "upload", label: "UPLOAD SAYA" },
          { value: "scele", label: "DARI SCELE" },
        ]}
        value={origin}
        onChange={setOrigin}
        activeColor={COLOR.apricot}
      />

      <div className="sp-row sp-row-tight">
        <ChipSelect label="Mata kuliah" options={matkulOptions} value={matkul} onChange={setMatkul} />
        <ChipSelect label="Tipe file" options={TYPE_OPTIONS} value={type} onChange={setType} />
        <ChipSelect label="Akses" options={ACCESS_OPTIONS} value={access} onChange={setAccess} />
      </div>

      {current?.error ? (
        <p className="sp-error" role="alert">
          {current.error}{" "}
          <button type="button" className="sp-btn sp-btn-sm sp-white" onClick={() => setRetry((n) => n + 1)}>
            COBA LAGI
          </button>
        </p>
      ) : !current ? (
        <p className="sp-empty" role="status">
          Memuat source...
        </p>
      ) : items.length === 0 ? (
        <p className="sp-empty">
          {sources.length === 0
            ? "Kamu belum punya source. Klik + UPLOAD SOURCE untuk mengunggah materi pertama."
            : origin === "scele" && !sources.some((s) => s.origin === "scele")
              ? "Belum ada materi dari SCELE. Buka Materi Dosen / Asdos, pilih + SOURCE pada berkas, lalu SIMPAN KE SOURCE."
              : "Belum ada source yang cocok dengan filter ini."}
        </p>
      ) : (
        <div className="sp-grid">
          {items.map((s) => (
            <article key={s.id} className="sp-card">
              <span className="sp-chip sp-fs14" style={{ background: FILE_COLOR[s.type] }}>
                {s.type}
              </span>
              <h2 className="sp-card-title">
                <Link href={`/source/${s.id}`} className="sr-card-link">
                  {s.title}
                </Link>
              </h2>
              <p className="sp-card-sub">
                {s.matkul.name} · {formatDate(s.createdAt)}
              </p>
              <div className="sp-chips">
                <span className="sp-chip sp-fs14">{s.access}</span>
                {s.origin === "scele" && (
                  <span className="sp-chip sp-fs14" style={{ background: COLOR.orange }}>
                    SCELE
                  </span>
                )}
                {s.gymSet && (
                  <span className="sp-chip sp-fs14" style={{ background: COLOR.peach }}>
                    {s.gymSet.questionCount} SOAL GYM
                  </span>
                )}
              </div>
              <Link
                href={`/source/${s.id}`}
                className="sp-btn sp-btn-sm sp-paper"
                aria-label={`Baca ${s.title}`}
              >
                BACA &gt;
              </Link>
            </article>
          ))}
        </div>
      )}

      {uploading && username && (
        <UploadModal
          username={username}
          catalog={catalog}
          onCatalog={upsertMatkul}
          onClose={() => {
            setUploading(false);
            setRetry((n) => n + 1);
          }}
        />
      )}
    </>
  );
}
