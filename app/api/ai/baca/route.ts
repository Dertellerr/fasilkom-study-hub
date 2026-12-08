// MULAI CHAT PANDA: AI membaca satu Source sekali (berkas PDF asli bila ada,
// termasuk gambar/diagramnya, plus teks materinya), lalu menulis catatan baca.
// Catatan itu disimpan di backend dan jadi landasan setiap jawaban Chat Panda.
import type Anthropic from "@anthropic-ai/sdk";
import { AiError, PLAIN_TEXT_RULE, aiRoute, askClaude, clip, readBody } from "../../../lib/ai";
import { backendFetch } from "../../../lib/backend";

type Body = { sourceId?: unknown };

type SourceData = {
  id: number;
  title: string;
  matkul: { name: string };
  content: string;
  file: { name: string; mime: string; size: number } | null;
};

// Batas permintaan Claude 32 MB; base64 membuat berkas ~4/3 kali lebih besar.
const MAX_PDF_BYTES = 20 * 1024 * 1024;

const SCHEMA = {
  type: "object",
  properties: {
    catatan: {
      type: "string",
      description: "Catatan baca lengkap yang jadi landasan menjawab pertanyaan",
    },
    sapaan: {
      type: "string",
      description: "Sapaan pembuka Panda, 1-2 kalimat",
    },
  },
  required: ["catatan", "sapaan"],
  additionalProperties: false,
};

const isPdfFile = (f: SourceData["file"]) =>
  !!f && (f.mime === "application/pdf" || /\.pdf$/i.test(f.name));

async function loadPdf(request: Request, src: SourceData): Promise<string | null> {
  if (!isPdfFile(src.file) || (src.file?.size ?? 0) > MAX_PDF_BYTES) return null;
  const buf = Buffer.from(await (await backendFetch(request, `/sources/${src.id}/file`)).arrayBuffer());
  if (buf.length > MAX_PDF_BYTES || buf.subarray(0, 5).toString("latin1") !== "%PDF-") return null;
  return buf.toString("base64");
}

export async function POST(request: Request) {
  return aiRoute(async () => {
    const { sourceId } = await readBody<Body>(request);
    const id = Number(sourceId);
    if (!Number.isInteger(id) || id < 1) throw new AiError("Source tidak valid.", 400);

    const src = (await (await backendFetch(request, `/sources/${id}`)).json()) as SourceData;
    const content = clip(src.content, 60000).trim();
    const pdf = await loadPdf(request, src);
    if (!pdf && !content) {
      throw new AiError(
        "Materi ini belum punya isi yang bisa dibaca. Klik EDIT untuk menempel teks materinya dulu.",
        422,
      );
    }

    const system = [
      "Kamu adalah Panda, teman belajar mahasiswa Fasilkom semester 1 di aplikasi STucil.",
      "Sekarang kamu membaca satu materi dengan teliti, lalu menulis catatan baca. Nanti saat menjawab pertanyaan mahasiswa, kamu hanya melihat catatan ini dan teks materinya, tidak lagi berkas aslinya.",
      PLAIN_TEXT_RULE,
    ].join("\n");

    const instructions = (withPdf: boolean) =>
      [
        `Judul: ${clip(src.title, 200)}`,
        `Mata kuliah: ${clip(src.matkul?.name, 80)}`,
        withPdf
          ? "Berkas PDF di atas adalah file asli materi ini. Baca semua halamannya, termasuk gambar, diagram, tabel, dan rangkaian."
          : "",
        content
          ? `Teks materi (versi teks yang disimpan pemilik${withPdf ? "; bisa saja sudah dirapikan atau dipangkas dari PDF" : ""}):\n<teks>\n${content}\n</teks>`
          : "",
        "Tulis catatan baca dalam Bahasa Indonesia berisi:",
        "- Pokok bahasan dan susunan materi (bab, bagian, atau nomor soal).",
        "- Konsep, definisi, rumus, langkah, dan contoh penting, lengkap dengan angka atau nilai yang ada di materi.",
        "- Isi setiap gambar, diagram, tabel, dan rangkaian, dijelaskan dengan kata-kata selengkap mungkin (komponen, sambungan, label, nilai), karena teks materi tidak memuat gambar.",
        "- Kalau materinya berisi soal, catat setiap soal beserta data pentingnya. Kalau berkas memuat jawaban, kunci, atau nilai, catat juga.",
        "Sesuaikan panjang catatan dengan materinya, paling banyak sekitar 2500 kata.",
        "Lalu tulis sapaan pembuka 1-2 kalimat dari Panda yang menyebut materi yang baru dibaca dan mengajak mahasiswa bertanya.",
      ]
        .filter(Boolean)
        .join("\n");

    const read = (withPdf: boolean) => {
      const blocks: Anthropic.Beta.BetaContentBlockParam[] = [];
      if (withPdf && pdf) {
        blocks.push({
          type: "document",
          source: { type: "base64", media_type: "application/pdf", data: pdf },
          title: clip(src.file?.name, 200),
        });
      }
      blocks.push({ type: "text", text: instructions(withPdf) });
      return askClaude({
        system,
        messages: [{ role: "user", content: blocks }],
        schema: SCHEMA,
        effort: "medium",
      });
    };

    let usedPdf = !!pdf;
    let text: string;
    try {
      text = await read(usedPdf);
    } catch (err) {
      // PDF ditolak (mis. terlalu banyak halaman): baca teksnya saja.
      if (!usedPdf || !content || !(err instanceof AiError) || err.status !== 502) throw err;
      usedPdf = false;
      text = await read(false);
    }

    let out: { catatan?: string; sapaan?: string };
    try {
      out = JSON.parse(text) as typeof out;
    } catch {
      throw new AiError("Catatan baca dari AI rusak. Coba lagi.", 502);
    }
    const notes = clip(out.catatan, 38000).trim();
    if (!notes) throw new AiError("AI tidak memberi catatan baca. Coba lagi.", 502);
    const greeting =
      clip(out.sapaan, 1000).trim() ||
      `Aku sudah membaca "${clip(src.title, 200)}". Mau tanya apa?`;
    return { notes, greeting, readPdf: usedPdf };
  });
}
