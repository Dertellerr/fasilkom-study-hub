import type { Metadata } from "next";
import { Pixelify_Sans } from "next/font/google";
import "./globals.css";

const pixel = Pixelify_Sans({
  variable: "--font-pixel",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "BELAJAR.PANDA",
  description: "Website belajar untuk mahasiswa Fasilkom UI",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="id" className={pixel.variable}>
      <body>{children}</body>
    </html>
  );
}
