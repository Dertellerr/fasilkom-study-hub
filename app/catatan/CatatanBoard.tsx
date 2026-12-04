"use client";

import { useState } from "react";
import { ChipSelect } from "../components/Controls";
import { MATKUL, NOTE_COLUMNS, NOTES, PERTEMUAN, type MatkulId } from "../data";

const MATKUL_OPTIONS = MATKUL.map((m) => ({
  value: m.id,
  label: `MATKUL: ${m.label}`,
}));

const PERTEMUAN_OPTIONS = PERTEMUAN.map((p) => ({
  value: String(p),
  label: `PERTEMUAN ${p}`,
}));

export default function CatatanBoard() {
  const [matkul, setMatkul] = useState<MatkulId>("kalkulus1");
  const [pertemuan, setPertemuan] = useState("7");

  const notes = NOTES.filter(
    (n) => n.matkul === matkul && String(n.pertemuan) === pertemuan,
  );

  return (
    <>
      <div className="sp-row">
        <ChipSelect
          label="Mata kuliah"
          size={20}
          options={MATKUL_OPTIONS}
          value={matkul}
          onChange={setMatkul}
        />
        <ChipSelect
          label="Pertemuan"
          size={20}
          options={PERTEMUAN_OPTIONS}
          value={pertemuan}
          onChange={setPertemuan}
        />
        <div className="sp-spacer" />
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-hot"
          title="Segera hadir"
        >
          + CATATAN BARU
        </button>
      </div>

      <div className="sp-grid sp-cols4">
        {NOTE_COLUMNS.map((col) => {
          const list = notes.filter((n) => n.kind === col.id);
          return (
            <section
              key={col.id}
              className="sp-card sp-board"
              style={{ background: col.color }}
            >
              <h2 className="sp-panel-title">{col.label}</h2>
              {list.length === 0 && (
                <p className="sp-note">Belum ada catatan.</p>
              )}
              {list.map((n) => (
                <p key={n.text} className="sp-note">
                  {n.text}
                </p>
              ))}
              <button
                type="button"
                className="sp-btn sp-btn-sm sp-paper"
                title="Segera hadir"
              >
                + TAMBAH
              </button>
            </section>
          );
        })}
      </div>
    </>
  );
}
