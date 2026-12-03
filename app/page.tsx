import Link from "next/link";
import Panda from "./components/Panda";

// Nanti diganti dengan status login yang asli.
const LOGGED_IN = false;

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
    color: "#FFD23F",
  },
  {
    n: 2,
    title: "MATERI DOSEN / ASDOS",
    sub: "Slide · rekaman · latsol",
    href: "/materi",
    pos: "tr",
    color: "#5BC0EB",
    locked: true,
  },
  {
    n: 3,
    title: "SOAL / GYM",
    sub: "Latihan & try out",
    href: "/gym",
    pos: "bl",
    color: "#FF8FB1",
  },
  {
    n: 4,
    title: "TUGAS",
    sub: "Deadline & progres",
    href: "/tugas",
    pos: "br",
    color: "#FF6A13",
    locked: true,
  },
  {
    n: 5,
    title: "CATATAN KULIAH",
    sub: "Question · Paham · Loss",
    href: "/catatan",
    pos: "bc",
    color: "#FF9F1C",
  },
];

// Menu terkunci: kalau belum login, arahkan ke halaman login
// dan ingat tujuan awalnya supaya bisa kembali setelah masuk.
function target(href: string, locked?: boolean) {
  return locked && !LOGGED_IN
    ? `/login?returnTo=${encodeURIComponent(href)}`
    : href;
}

export default function Home() {
  return (
<<<<<<< HEAD
    <div className="flex flex-col flex-1 items-center justify-center bg-zinc-50 font-sans dark:bg-black">
      <main className="flex flex-1 w-full max-w-3xl flex-col items-center justify-between py-32 px-16 bg-white dark:bg-black sm:items-start">
        <Image
          className="dark:invert h-5 w-[100px]"
          src="/next.svg"
          alt="Next.js logo"
          width={100}
          height={20}
          priority
        />
        <div className="flex flex-col items-center gap-6 text-center sm:items-start sm:text-left">
          <h1 className="max-w-xs text-3xl font-semibold leading-10 tracking-tight text-black dark:text-zinc-50">
            syamil cantik banget{" "}
            <code className="rounded bg-black/[.06] px-1.5 py-0.5 font-mono text-[0.9em] dark:bg-white/[.08]">
              page.tsx
            </code>{" "}
            file.
          </h1>
          <p className="max-w-md text-lg leading-8 text-zinc-600 dark:text-zinc-400">
            Looking for a starting point or more instructions? Head over to{" "}
            <a
              href="https://vercel.com/templates?framework=next.js&utm_source=create-next-app&utm_medium=appdir-template-tw&utm_campaign=create-next-app"
              className="font-medium text-zinc-950 dark:text-zinc-50"
            >
              Templates
            </a>{" "}
            or the{" "}
            <a
              href="https://nextjs.org/learn?utm_source=create-next-app&utm_medium=appdir-template-tw&utm_campaign=create-next-app"
              className="font-medium text-zinc-950 dark:text-zinc-50"
            >
              Learning
            </a>{" "}
            center.
          </p>
=======
    <main className="bp-page">
      <header className="bp-top">
        <div className="bp-logo">BELAJAR.PANDA</div>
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
>>>>>>> 3581b53ff0b1f5e6aa3a70566eb44d6d7bfe5912
        </div>

        {MENU.map((m) => (
          <Link
            key={m.n}
            href={target(m.href, m.locked)}
            className={`bp-menu bp-${m.pos}`}
            style={{ background: m.color }}
          >
            <span className="bp-badge">{m.n}</span>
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
