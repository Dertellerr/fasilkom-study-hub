"use client";

import { useState } from "react";
import { ChipSelect, ChipTabs } from "../components/Controls";
import {
  COLOR,
  FILE_COLOR,
  MATKUL,
  SOURCES,
  type FileType,
  type MatkulId,
  type SourceItem,
} from "../data";

const ORIGINS = [
  { value: "perpus", label: "PERPUS" },
  { value: "kating", label: "KATING" },
] as const;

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

export default function SourceBrowser() {
  const [origin, setOrigin] = useState<SourceItem["origin"]>("kating");
  const [matkul, setMatkul] = useState<MatkulId | "all">("all");
  const [type, setType] = useState<FileType | "all">("all");
  const [access, setAccess] = useState<SourceItem["access"] | "all">("all");

  const items = SOURCES.filter(
    (s) =>
      s.origin === origin &&
      (matkul === "all" || s.matkul === matkul) &&
      (type === "all" || s.type === type) &&
      (access === "all" || s.access === access),
  );

  return (
    <>
      <div className="sp-row">
        <ChipTabs
          label="Asal file"
          options={[...ORIGINS]}
          value={origin}
          onChange={setOrigin}
          activeColor={COLOR.hot}
          idleColor={COLOR.paper}
        />
        <div className="sp-spacer" />
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-tangerine"
          title="Segera hadir"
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
        <p className="sp-empty">Belum ada file yang cocok dengan filter ini.</p>
      ) : (
        <div className="sp-grid">
          {items.map((s) => (
            <article key={s.id} className="sp-card">
              <span
                className="sp-chip sp-fs14"
                style={{ background: FILE_COLOR[s.type] }}
              >
                {s.type}
              </span>
              <h2 className="sp-card-title">{s.title}</h2>
              <p className="sp-card-sub">{s.sub}</p>
              <div className="sp-chips">
                <span className="sp-chip sp-fs14">{s.access}</span>
                <span className="sp-chip sp-fs14">{s.tag}</span>
              </div>
            </article>
          ))}
        </div>
      )}
    </>
  );
}
