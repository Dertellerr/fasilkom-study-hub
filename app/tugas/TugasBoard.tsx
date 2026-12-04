"use client";

import { useState } from "react";
import { ChipSelect } from "../components/Controls";
import {
  MATKUL,
  TASK_COLUMNS,
  TASKS,
  matkulLabel,
  type MatkulId,
} from "../data";

const MATKUL_OPTIONS = [
  { value: "all", label: "SEMUA MATKUL" },
  ...MATKUL.map((m) => ({ value: m.id, label: m.label })),
] as { value: MatkulId | "all"; label: string }[];

export default function TugasBoard() {
  const [matkul, setMatkul] = useState<MatkulId | "all">("all");
  const tasks = TASKS.filter((t) => matkul === "all" || t.matkul === matkul);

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
        <div className="sp-spacer" />
        <button
          type="button"
          className="sp-btn sp-btn-lg sp-tangerine"
          title="Segera hadir"
        >
          + TAMBAH TUGAS
        </button>
      </div>

      <div className="sp-grid">
        {TASK_COLUMNS.map((col) => {
          const list = tasks.filter((t) => t.status === col.id);
          return (
            <section key={col.id} className="sp-col">
              <h2
                className="sp-chip sp-fs22"
                style={{ background: col.color, margin: 0 }}
              >
                {col.label} ({list.length})
              </h2>
              {list.length === 0 && (
                <p className="sp-empty">Tidak ada tugas.</p>
              )}
              {list.map((t) => (
                <article key={t.id} className="sp-card">
                  <span className="sp-chip sp-fs14">
                    {matkulLabel(t.matkul)}
                  </span>
                  <h3 className="sp-card-title">{t.title}</h3>
                  <p className="sp-card-sub">{t.sub}</p>
                  <div className="sp-chips">
                    {t.chips.map((c) => (
                      <span key={c} className="sp-chip sp-fs14">
                        {c}
                      </span>
                    ))}
                  </div>
                </article>
              ))}
            </section>
          );
        })}
      </div>
    </>
  );
}
