// Buat soal Gym pilihan ganda dari satu Source.
// Butuh OPENROUTER_API_KEY (atau ANTHROPIC_API_KEY) di .env.local. Petunjuk: app/lib/ai.ts.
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
};

type RawQuestion = {
  topic: string;
  level: string;
  text: string;
  options: string[];
  answer: number;
  hint: string;
  explanation: string;
};

const COUNT = 10;
const LEVELS = ["MUDAH", "MEDIUM", "SULIT"];

const SCHEMA = {
  type: "object",
  properties: {
    questions: {
      type: "array",
      items: {
        type: "object",
        properties: {
          topic: { type: "string", description: "Sub-topik singkat, 1-3 kata" },
          level: { type: "string", enum: LEVELS },
          text: { type: "string", description: "Teks soal" },
          options: {
            type: "array",
            items: { type: "string" },
            description:
              "Tepat 4 pilihan jawaban, tanpa huruf A/B/C/D di depannya",
          },
          answer: {
            type: "integer",
            description: "Indeks jawaban benar, 0 sampai 3",
          },
          hint: {
            type: "string",
            description: "Petunjuk satu kalimat tanpa membocorkan jawaban",
          },
          explanation: {
            type: "string",
            description: "Pembahasan 1-3 kalimat",
          },
        },
        required: [
          "topic",
          "level",
          "text",
          "options",
          "answer",
          "hint",
          "explanation",
        ],
        additionalProperties: false,
      },
    },
  },
  required: ["questions"],
  additionalProperties: false,
};

export async function POST(request: Request) {
  return aiRoute(async () => {
    const { source: src = {} } = await readBody<Body>(request);
    const title = clip(src.title, 200).trim();
    if (!title) throw new AiError("Judul source kosong.", 400);
    const outline = (src.outline ?? []).map((o) => clip(o, 200)).join(", ");
    const content = clip(src.content, 30000).trim();

    const system = [
      "Kamu membuat soal latihan pilihan ganda untuk mahasiswa Fasilkom semester 1.",
      "Bahasa Indonesia. Soal harus relevan dengan source yang diberikan, bervariasi, dan jawabannya pasti benar.",
      PLAIN_TEXT_RULE,
      "Sebarkan posisi jawaban benar di indeks 0-3. Campur level MUDAH, MEDIUM, dan SULIT.",
    ].join("\n");

    const prompt = [
      `Buat tepat ${COUNT} soal dari source berikut.`,
      `Judul: ${title}`,
      `Mata kuliah: ${clip(src.matkul, 80)}`,
      outline ? `Daftar isi: ${outline}` : "",
      content
        ? `Isi source:\n<source>\n${content}\n</source>`
        : "Isi lengkap belum ada; buat soal dari judul dan daftar isi sesuai materi standar mata kuliah itu.",
    ]
      .filter(Boolean)
      .join("\n");

    const text = await askOpenRouter({
      system,
      messages: [{ role: "user", content: prompt }],
      schema: SCHEMA,
    });

    let raw: RawQuestion[] = [];
    try {
      raw = (JSON.parse(text) as { questions: RawQuestion[] }).questions ?? [];
    } catch {
      throw new AiError("Format soal dari AI rusak. Coba lagi.", 502);
    }

    const questions = raw
      .filter(
        (q) =>
          q.text?.trim() &&
          Array.isArray(q.options) &&
          q.options.length === 4 &&
          q.options.every((o) => typeof o === "string" && o.trim()) &&
          Number.isInteger(q.answer) &&
          q.answer >= 0 &&
          q.answer <= 3,
      )
      .slice(0, COUNT)
      .map((q) => ({
        topic: clip(q.topic, 60) || "Umum",
        level: LEVELS.includes(q.level) ? q.level : "MEDIUM",
        text: clip(q.text, 1000),
        options: q.options.map((o) => clip(o, 300)),
        answer: q.answer,
        hint: clip(q.hint, 400),
        explanation: clip(q.explanation, 1000),
      }));

    if (questions.length === 0)
      throw new AiError("AI belum berhasil membuat soal. Coba lagi.", 502);
    return { questions };
  });
}
