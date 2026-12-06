import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { GYM_SETS, matkulLabel } from "../../data";
import { QUESTION_BANK } from "../questions";
import GymSession from "./GymSession";

// Semua set latihan dibuat statis saat build.
export function generateStaticParams() {
  return GYM_SETS.map((g) => ({ set: g.slug }));
}

const findSet = (slug: string) => GYM_SETS.find((g) => g.slug === slug);

export async function generateMetadata({
  params,
}: PageProps<"/gym/[set]">): Promise<Metadata> {
  const { set } = await params;
  const gym = findSet(set);
  return { title: `${gym?.title ?? "Latihan"} · STucil` };
}

// Isi halaman bergantung pada alamat (params), jadi dibaca di dalam
// <Suspense> supaya kerangka halaman tetap bisa tampil seketika.
async function GymSetContent({ params }: { params: Promise<{ set: string }> }) {
  const { set } = await params;
  const gym = findSet(set);
  const questions = QUESTION_BANK[set];
  if (!gym || !questions) notFound();

  return (
    <GymSession
      slug={gym.slug}
      title={gym.title}
      matkul={matkulLabel(gym.matkul)}
      questions={questions}
    />
  );
}

export default function GymSetPage({ params }: PageProps<"/gym/[set]">) {
  return (
    <Suspense
      fallback={
        <main className="sp-page">
          <p className="sp-content sp-empty" role="status">
            Menyiapkan soal...
          </p>
          <div className="sp-grass" />
        </main>
      }
    >
      <GymSetContent params={params} />
    </Suspense>
  );
}
