import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import SourceReader from "./SourceReader";

export const metadata: Metadata = { title: "Baca Source · STucil" };

// Source tersimpan per akun di backend, jadi isinya dimuat di browser
// setelah sesi login diketahui. Alamat dibaca di dalam <Suspense>.
async function SourceContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d{1,9}$/.test(id)) notFound();
  return <SourceReader sourceId={Number(id)} />;
}

export default function SourceReadPage({ params }: PageProps<"/source/[id]">) {
  return (
    <Suspense
      fallback={
        <main className="sp-page">
          <p className="sp-content sp-empty" role="status">
            Membuka source...
          </p>
          <div className="sp-grass" />
        </main>
      }
    >
      <SourceContent params={params} />
    </Suspense>
  );
}
