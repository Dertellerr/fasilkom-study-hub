// Rangkum hasil latihan Gym: apa yang sudah dikuasai dan apa yang perlu dipelajari.
import {
  AiError,
  PLAIN_TEXT_RULE,
  aiRoute,
  askOpenRouter,
  clip,
  readBody,
} from "../../../lib/ai";

type Item = {
  topic?: string;
  text?: string;
  status?: string;
  mine?: string;
  correct?: string;
};

type Body = { title?: string; matkul?: string; items?: Item[] };

const SCHEMA = {
  type: "object",
  properties: {
    summary: {
      type: "string",
      description:
        "Rangkuman 2-4 kalimat: yang sudah dikuasai, kesalahan utama, dan saran belajar",
    },
    weakTopics: {
      type: "array",
      items: { type: "string" },
      description:
        "Paling banyak 3 sub-topik yang perlu dipelajari ulang, persis seperti nama topik di daftar",
    },
  },
  required: ["summary", "weakTopics"],
  additionalProperties: false,
};

export async function POST(request: Request) {
  return aiRoute(async () => {
    const body = await readBody<Body>(request);
    const items = (body.items ?? []).slice(0, 60);
    if (items.length === 0)
      throw new AiError("Belum ada soal untuk dirangkum.", 400);

    const lines = items.map(
      (it, i) =>
        `${i + 1}. [${clip(it.topic, 60)}] ${clip(it.status, 10).toUpperCase()} | ${clip(it.text, 300).replace(/\s+/g, " ")} | jawaban kamu: ${clip(it.mine, 200) || "-"} | jawaban benar: ${clip(it.correct, 200)}`,
    );

    const text = await askOpenRouter({
      system: [
        "Kamu adalah pelatih belajar yang ramah untuk mahasiswa Fasilkom semester 1.",
        "Bahasa Indonesia, menyemangati, langsung ke inti. Sapa mahasiswa dengan 'kamu'.",
        PLAIN_TEXT_RULE,
      ].join("\n"),
      messages: [
        {
          role: "user",
          content: `Rangkum hasil latihan "${clip(body.title, 200)}" (${clip(body.matkul, 80)}).\n${lines.join("\n")}`,
        },
      ],
      schema: SCHEMA,
      effort: "low",
      maxTokens: 8000,
    });

    try {
      const out = JSON.parse(text) as { summary: string; weakTopics: string[] };
      return {
        summary: clip(out.summary, 2000),
        weakTopics: (out.weakTopics ?? []).slice(0, 3).map((t) => clip(t, 60)),
      };
    } catch {
      throw new AiError("Format rangkuman dari AI rusak. Coba lagi.", 502);
    }
  });
}
