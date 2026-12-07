import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SOURCES } from "../../data";
import { sourceInfo } from "../../lib/sources";
import SourceReader from "./SourceReader";

// Source bawaan dibuat statis; source unggahan (id diawali "u") tersimpan
// di browser, jadi halamannya disusun di browser.
export function generateStaticParams() {
  return SOURCES.map((s) => ({ id: String(s.id) }));
}

const findSource = (id: string) => SOURCES.find((s) => String(s.id) === id);

export async function generateMetadata({
  params,
}: PageProps<"/source/[id]">): Promise<Metadata> {
  const { id } = await params;
  return { title: `${findSource(id)?.title ?? "Baca Source"} · STucil` };
}

async function SourceContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const src = findSource(id);
  if (src) return <SourceReader source={sourceInfo(src)} />;
  if (/^u[a-z0-9]+$/.test(id)) return <SourceReader userId={id} />;
  notFound();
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
