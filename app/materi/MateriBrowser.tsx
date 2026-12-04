"use client";

import { useState } from "react";
import { ChipTabs } from "../components/Controls";
import { COLOR, MATERI, type Role } from "../data";

const ROLE_COLOR: Record<Role, string> = {
  DOSEN: COLOR.orange,
  ASDOS: COLOR.apricot,
};

export default function MateriBrowser() {
  const [role, setRole] = useState<Role | "all">("all");

  return (
    <>
      <ChipTabs
        label="Sumber materi"
        options={[
          { value: "all", label: "SEMUA" },
          { value: "DOSEN", label: "DOSEN" },
          { value: "ASDOS", label: "ASDOS" },
        ]}
        value={role}
        onChange={setRole}
        activeColor={COLOR.apricot}
      />

      <div className="sp-grid">
        {MATERI.map((m) => (
          <section key={m.matkul} className="sp-card sp-panel">
            <h2 className="sp-panel-title">{m.matkul}</h2>
            {m.items
              .filter((it) => role === "all" || it.role === role)
              .map((it) => (
                <p key={it.text} className="sp-line">
                  <span
                    className="sp-chip sp-fs13"
                    style={{ background: ROLE_COLOR[it.role] }}
                  >
                    {it.role}
                  </span>
                  {it.text}
                </p>
              ))}
          </section>
        ))}
      </div>
    </>
  );
}
