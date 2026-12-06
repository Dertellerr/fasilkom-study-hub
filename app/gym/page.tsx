import type { Metadata } from "next";
import Link from "next/link";
import SubPage from "../components/SubPage";
import { COLOR, GYM_SETS, matkulLabel } from "../data";
import GymSummary from "./GymSummary";

export const metadata: Metadata = { title: "Soal / Gym · STucil" };

export default function GymPage() {
  return (
    <SubPage title="SOAL / GYM" color={COLOR.peach}>
      <GymSummary />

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
            <Link
              href={`/gym/${g.slug}`}
              className="sp-btn sp-tangerine"
              aria-label={`Mulai ${g.title}`}
            >
              MULAI &gt;
            </Link>
          </article>
        ))}
      </div>
    </SubPage>
  );
}
