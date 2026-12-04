import Link from "next/link";
import { LOGGED_IN, target } from "./auth";
import Panda from "./components/Panda";
import PixelDigit from "./components/PixelDigit";
import Sky from "./components/Sky";
import { COLOR } from "./data";

type Item = {
  n: number;
  title: string;
  sub: string;
  href: string;
  pos: "tl" | "tr" | "bl" | "br" | "bc";
  color: string;
  locked?: boolean;
};

const MENU: Item[] = [
  {
    n: 1,
    title: "SOURCE TERDAHULU",
    sub: "Perpus · Kating",
    href: "/source",
    pos: "tl",
    color: COLOR.apricot,
  },
  {
    n: 2,
    title: "MATERI DOSEN / ASDOS",
    sub: "Slide · rekaman · latsol",
    href: "/materi",
    pos: "tr",
    color: COLOR.orange,
    locked: true,
  },
  {
    n: 3,
    title: "SOAL / GYM",
    sub: "Latihan & try out",
    href: "/gym",
    pos: "bl",
    color: COLOR.peach,
  },
  {
    n: 4,
    title: "TUGAS",
    sub: "Deadline & progres",
    href: "/tugas",
    pos: "br",
    color: COLOR.hot,
    locked: true,
  },
  {
    n: 5,
    title: "CATATAN KULIAH",
    sub: "Question · Paham · Loss",
    href: "/catatan",
    pos: "bc",
    color: COLOR.tangerine,
  },
];

export default function Home() {
  return (
    <main className="bp-page">
      <Sky />

      <header className="bp-top">
        <h1 className="bp-logo">BELAJAR.PANDA</h1>
        <div className="bp-spacer" />
        <Link href={target("/kalender", true)} className="bp-small">
          KALENDER
        </Link>
        <Link href="/login" className="bp-small bp-hot">
          MASUK
        </Link>
      </header>

      <section className="bp-stage">
        <div className="bp-center">
          <div className="bp-bubble">Halo! Mau belajar apa hari ini?</div>
          <Panda />
          <div className="bp-ground" />
        </div>

        {MENU.map((m) => (
          <Link
            key={m.n}
            href={target(m.href, m.locked)}
            className={`bp-menu bp-${m.pos}`}
            style={{ background: m.color }}
          >
            <span className="bp-badge">
              <PixelDigit n={m.n} />
              <span className="sr-only">{m.n}</span>
            </span>
            <span className="bp-labels">
              <span className="bp-title">{m.title}</span>
              <span className="bp-sub">{m.sub}</span>
            </span>
            {m.locked && !LOGGED_IN && (
              <span className="bp-lock" role="img" aria-label="Perlu login">
                🔒
              </span>
            )}
          </Link>
        ))}
      </section>

      <div className="bp-grass" />
    </main>
  );
}
