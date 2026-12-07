"use client";

import Link from "next/link";
import { useState } from "react";
import { ChipSelect, ChipTabs } from "../components/Controls";
import {
  COLOR,
  FILE_COLOR,
  MATKUL,
  SOURCES,
  matkulLabel,
  type FileType,
  type MatkulId,
  type SourceItem,
} from "../data";
import { aiSlug, useAiSets, useUserSources } from "../lib/store";
import UploadModal from "./UploadModal";

type Origin = SourceItem["origin"] | "saya";

const ORIGINS: { value: Origin; label: string }[] = [
  { value: "perpus", label: "PERPUS" },
  { value: "kating", label: "KATING" },
  { value: "saya", label: "UNGGAHAN SAYA" },
];

const MATKUL_OPTIONS = [
  { value: "all", label: "SEMUA MATKUL" },
  ...MATKUL.map((m) => ({ value: m.id, label: m.label })),
] as { value: MatkulId | "all"; label: string }[];

const TYPE_OPTIONS = [
  { value: "all", label: "TIPE: SEMUA" },
  ...(["PDF", "DOCX", "PPT", "ZIP"] as const).map((t) => ({
    value: t,
    label: `TIPE: ${t}`,
  })),
] as { value: FileType | "all"; label: string }[];

const ACCESS_OPTIONS = [
  { value: "all", label: "AKSES: SEMUA" },
  { value: "PUBLIK", label: "PUBLIK" },
  { value: "PRIVAT", label: "PRIVAT" },
] as { value: SourceItem["access"] | "all"; label: string }[];

type Card = {
  id: string;
  type: FileType;
  title: string;
  sub: string;
  matkul: MatkulId;
  access: SourceItem["access"];
  tag: string;
};

export default function SourceBrowser() {
  const [origin, setOrigin] = useState<Origin>("kating");
  const [matkul, setMatkul] = useState<MatkulId | "all">("all");
  const [type, setType] = useState<FileType | "all">("all");
  const [access, setAccess] = useState<SourceItem["access"] | "all">("all");
  const [uploading, setUploading] = useState(false);
  const userSources = useUserSources();
  const aiSets = useAiSets();

  const all: Card[] =
    origin === "saya"
      ? userSources.map((s) => ({
          id: s.id,
          type: s.type,
          title: s.title,
          sub: `${matkulLabel(s.matkul)} · ${s.date}`,
          matkul: s.matkul,
          access: s.access,
          tag: "UNGGAHAN",
        }))
      : SOURCES.filter((s) => s.origin === origin).map((s) => ({ ...s, id: String(s.id) }));

  const items = all.filter(
    (s) =>
      (matkul === "all" || s.matkul === matkul) &&
      (type === "all" || s.type === type) &&
      (access === "all" || s.access === access),
  );

  return (
    <>
      <div className="sp-row">
        <ChipTabs
          label="Asal file"
          options={ORIGINS}
          value={origin}
          onChange={setOrigin}
          activeColor={COLOR.hot}
          idleColor={COLOR.paper}
        />
        <div className="sp-spacer" />
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-tangerine"
          aria-haspopup="dialog"
          onClick={() => setUploading(true)}
        >
          + UPLOAD (PRIVAT / PUBLIK)
        </button>
      </div>

      <div className="sp-row sp-row-tight">
        <span className="sp-chip sp-fs16 sp-white">FASILKOM</span>
        <span className="sp-chip sp-fs16 sp-white">SEMESTER 1</span>
        <ChipSelect
          label="Mata kuliah"
          options={MATKUL_OPTIONS}
          value={matkul}
          onChange={setMatkul}
        />
        <ChipSelect
          label="Tipe file"
          options={TYPE_OPTIONS}
          value={type}
          onChange={setType}
        />
        <ChipSelect
          label="Akses"
          options={ACCESS_OPTIONS}
          value={access}
          onChange={setAccess}
        />
      </div>

      {items.length === 0 ? (
        <p className="sp-empty">
          {origin === "saya" && all.length === 0
            ? "Kamu belum mengunggah source. Klik + UPLOAD untuk menambahkan."
            : "Belum ada file yang cocok dengan filter ini."}
        </p>
      ) : (
        <div className="sp-grid">
          {items.map((s) => {
            const hasAi = aiSets.some((g) => g.slug === aiSlug(s.id));
            return (
              <article key={s.id} className="sp-card">
                <span
                  className="sp-chip sp-fs14"
                  style={{ background: FILE_COLOR[s.type] }}
                >
                  {s.type}
                </span>
                <h2 className="sp-card-title">
                  <Link href={`/source/${s.id}`} className="sr-card-link">
                    {s.title}
                  </Link>
                </h2>
                <p className="sp-card-sub">{s.sub}</p>
                <div className="sp-chips">
                  <span className="sp-chip sp-fs14">{s.access}</span>
                  <span className="sp-chip sp-fs14">{s.tag}</span>
                  {hasAi && (
                    <span className="sp-chip sp-fs14" style={{ background: COLOR.peach }}>
                      ADA SOAL AI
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
            );
          })}
        </div>
      )}

      {uploading && <UploadModal onClose={() => setUploading(false)} />}
    </>
  );
}
