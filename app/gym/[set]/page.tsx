import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { GYM_SETS } from "../../data";
import { QUESTION_BANK } from "../questions";
import GymRunner from "./GymRunner";

// Set bawaan dibuat statis saat build. Set buatan AI (slug "ai-...")
// tersimpan di browser, jadi disusun di browser.
export function generateStaticParams() {
  return GYM_SETS.map((g) => ({ set: g.slug }));
}

const findSet = (slug: string) => GYM_SETS.find((g) => g.slug === slug);

export async function generateMetadata({
  params,
}: PageProps<"/gym/[set]">): Promise<Metadata> {
  const { set } = await params;
  return { title: `${findSet(set)?.title ?? "Latihan"} · STucil` };
}

// Isi halaman bergantung pada alamat (params), jadi dibaca di dalam
// <Suspense> supaya kerangka halaman tetap bisa tampil seketika.
async function GymSetContent({ params }: { params: Promise<{ set: string }> }) {
  const { set } = await params;
  const gym = findSet(set);
  const questions = QUESTION_BANK[set];
  if (gym && questions) {
    return (
      <GymRunner
        slug={set}
        preset={{ title: gym.title, matkul: gym.matkul, questions }}
      />
    );
  }
  if (/^ai-u?[a-z0-9]+$/.test(set)) return <GymRunner slug={set} />;
  notFound();
}

export default function GymSetPage({ params }: PageProps<"/gym/[set]">) {
  return (
    <Suspense fallback={<Waiting />}>
      <GymSetContent params={params} />
    </Suspense>
  );
}

function Waiting() {
  return (
    <main className="sp-page">
      <p className="sp-content sp-empty" role="status">
        Menyiapkan soal...
      </p>
      <div className="sp-grass" />
    </main>
  );
}
