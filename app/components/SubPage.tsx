import Link from "next/link";
import type { ReactNode } from "react";
import { target } from "../auth";

// Kerangka halaman fitur: bar atas (kembali, judul, kalender, masuk),
// isi halaman, lalu "rumput" oranye di bagian bawah.
export default function SubPage({
  title,
  color,
  children,
}: {
  title: string;
  color: string;
  children: ReactNode;
}) {
  return (
    <main className="sp-page">
      <header className="sp-top">
        <Link href="/" className="sp-btn sp-paper">
          &lt; BERANDA
        </Link>
        <h1 className="sp-title" style={{ background: color }}>
          {title}
        </h1>
        <div className="sp-spacer" />
        <Link href={target("/kalender", true)} className="sp-btn sp-white">
          KALENDER
        </Link>
        <Link href="/login" className="sp-btn sp-hot">
          MASUK
        </Link>
      </header>

      <div className="sp-content">{children}</div>

      <div className="sp-grass" />
    </main>
  );
}
