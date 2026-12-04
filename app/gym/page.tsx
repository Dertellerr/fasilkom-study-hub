import type { Metadata } from "next";
import SubPage from "../components/SubPage";
import { COLOR, GYM_SETS, GYM_STATS, matkulLabel } from "../data";

export const metadata: Metadata = { title: "Soal / Gym · STucil" };

export default function GymPage() {
  return (
    <SubPage title="SOAL / GYM" color={COLOR.peach}>
      <div className="sp-grid">
        {GYM_STATS.map((s) => (
          <section key={s.label} className="sp-card sp-card-paper">
            <span className="sp-chip sp-fs14">{s.label}</span>
            <p className="sp-card-title">{s.value}</p>
            <p className="sp-card-sub">{s.sub}</p>
          </section>
        ))}
      </div>

      <div className="sp-grid">
        {GYM_SETS.map((g) => (
          <article key={g.title} className="sp-card">
            <span
              className="sp-chip sp-fs14"
              style={{ background: COLOR.apricot }}
            >
              {matkulLabel(g.matkul)}
            </span>
            <h2 className="sp-card-title">{g.title}</h2>
            <p className="sp-card-sub">{g.sub}</p>
            <span className="sp-chip sp-fs14">{g.level}</span>
            <button
              type="button"
              className="sp-btn sp-tangerine"
              title="Segera hadir"
            >
              MULAI &gt;
            </button>
          </article>
        ))}
      </div>
    </SubPage>
  );
}
