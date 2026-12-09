import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { AuthProvider } from "./components/AuthProvider";

// Pixelify Sans disimpan di proyek (lisensi OFL, lihat app/fonts/OFL.txt)
// supaya tidak bergantung pada koneksi ke Google Fonts.
const pixel = localFont({
  src: "./fonts/PixelifySans-Variable.ttf",
  weight: "400 700",
  variable: "--font-pixel",
});

export const metadata: Metadata = {
  title: "STucil — Fasilkom Study Hub",
  description: "Platform belajar terintegrasi untuk mahasiswa Fasilkom UI",
  openGraph: {
    title: "STucil — Fasilkom Study Hub",
    description: "Platform belajar terintegrasi untuk mahasiswa Fasilkom UI",
    type: "website",
  },
};
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="id" className={pixel.variable}>
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
