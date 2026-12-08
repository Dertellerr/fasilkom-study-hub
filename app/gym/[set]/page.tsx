import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { sourceIdFromSlug } from "../../lib/sources";
import GymRunner from "./GymRunner";

export const metadata: Metadata = { title: "Latihan · STucil" };

// Set soal tersimpan per akun di backend (slug "source-<id>"), jadi soalnya
// dimuat di browser setelah sesi login diketahui. Alamat dibaca di dalam
// <Suspense> supaya kerangka halaman tetap tampil seketika.
async function GymSetContent({ params }: { params: Promise<{ set: string }> }) {
  const { set } = await params;
  const sourceId = sourceIdFromSlug(set);
  if (sourceId === null) notFound();
  return <GymRunner slug={set} sourceId={sourceId} />;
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
