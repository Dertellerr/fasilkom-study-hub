// Chat Panda tentang satu Source (panel kanan di halaman baca Source).
// `notes` = catatan baca dari MULAI CHAT PANDA (app/api/ai/baca), jadi landasan jawaban.
import {
  AiError,
  PLAIN_TEXT_RULE,
  aiRoute,
  askOpenRouter,
  clip,
  readBody,
} from "../../../lib/ai";

type Body = {
  source?: {
    title?: string;
    matkul?: string;
    outline?: string[];
    content?: string;
  };
  notes?: string;
  messages?: { role?: string; content?: string }[];
};

export async function POST(request: Request) {
  return aiRoute(async () => {
    const body = await readBody<Body>(request);
    const src = body.source ?? {};
    const messages = (body.messages ?? [])
      .slice(-12)
      .filter(
        (m) =>
          (m.role === "user" || m.role === "assistant") && m.content?.trim(),
      )
      .map((m) => ({
        role: m.role as "user" | "assistant",
        content: clip(m.content, 4000),
      }));
    // Sapaan pembuka Panda tidak dikirim: percakapan harus diawali pengguna.
    while (messages[0]?.role === "assistant") messages.shift();
    if (
      messages.length === 0 ||
      messages[0].role !== "user" ||
      messages.at(-1)?.role !== "user"
    ) {
      throw new AiError("Tulis pertanyaan dulu.", 400);
    }

    const outline = (src.outline ?? []).map((o) => clip(o, 200)).join(", ");
    const content = clip(src.content, 30000).trim();
    const notes = clip(body.notes, 40000).trim();

    const system = [
      "Kamu adalah Panda, teman belajar untuk mahasiswa Fasilkom semester 1 di aplikasi STucil.",
      "Jawab dalam Bahasa Indonesia yang santai tapi jelas, singkat (paling banyak 3 paragraf pendek atau 6 poin).",
      PLAIN_TEXT_RULE,
      "Untuk daftar, awali tiap baris dengan '- '.",
      `Mahasiswa sedang membaca source berjudul "${clip(src.title, 200)}" untuk mata kuliah ${clip(src.matkul, 80)}.`,
      outline ? `Daftar isi source: ${outline}.` : "",
      notes
        ? `Kamu sudah membaca berkas asli source ini (termasuk gambar dan diagramnya) dan menulis catatan baca berikut. Jadikan catatan ini landasan utama pembahasan:\n<catatan>\n${notes}\n</catatan>`
        : "",
      content
        ? `Isi source:\n<source>\n${content}\n</source>\nUtamakan isi source ini saat menjawab.`
        : "Isi source belum diunggah (baru kerangka), jadi jawab berdasarkan pengetahuan umum tentang topik itu dan sebutkan bahwa isi lengkapnya belum tersedia bila relevan.",
    ]
      .filter(Boolean)
      .join("\n");

    const reply = await askOpenRouter({
      system,
      messages,
      effort: "low",
      maxTokens: 8000,
    });
    return { reply };
  });
}
