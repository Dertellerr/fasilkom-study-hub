// Pemanggil Claude di sisi server (hanya dipakai oleh route di app/api/ai).
//
// Yang perlu diisi di .env.local (lalu simpan file; server dev memuat ulang otomatis):
//   ANTHROPIC_API_KEY=sk-ant-...      kunci dari Claude Console
//   AI_MODEL=claude-opus-5-5          opsional, model Claude yang dipakai
// Atau jalankan `ant auth login` sekali di terminal sebagai ganti API key.

import Anthropic from "@anthropic-ai/sdk";

export const AI_MODEL = process.env.AI_MODEL || "claude-opus-5-5";

let client: Anthropic | null = null;
const getClient = () => (client ??= new Anthropic());

export class AiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

// Isi pesan boleh teks biasa atau blok (mis. dokumen PDF + teks).
type Msg = Anthropic.Beta.BetaMessageParam;

// Satu permintaan ke Claude. Kalau `schema` diisi, jawabannya dijamin JSON
// sesuai skema itu (structured outputs).
export async function askClaude({
  system,
  messages,
  schema,
  effort,
  maxTokens = 16000,
}: {
  system: string;
  messages: Msg[];
  schema?: Record<string, unknown>;
  effort?: "low" | "medium" | "high";
  maxTokens?: number;
}): Promise<string> {
  const outputConfig = {
    ...(effort ? { effort } : {}),
    ...(schema ? { format: { type: "json_schema" as const, schema } } : {}),
  };
  try {
    const res = await getClient().beta.messages.create({
      model: AI_MODEL,
      max_tokens: maxTokens,
      // Kalau model utama sedang penuh, server Anthropic otomatis memakai
      // model cadangan supaya permintaan tetap terjawab.
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default",
      system,
      messages,
      ...(effort || schema ? { output_config: outputConfig } : {}),
    });

    if (res.stop_reason === "refusal") {
      throw new AiError("AI tidak bisa membantu permintaan ini.", 422);
    }
    const text = res.content
      .map((b) => (b.type === "text" ? b.text : ""))
      .join("")
      .trim();
    if (!text) throw new AiError("AI tidak memberi jawaban. Coba lagi.", 502);
    return text;
  } catch (err) {
    throw toAiError(err);
  }
}

function toAiError(err: unknown): AiError {
  if (err instanceof AiError) return err;
  if (
    err instanceof Anthropic.CredentialsError ||
    err instanceof Anthropic.AuthenticationError ||
    err instanceof Anthropic.PermissionDeniedError
  ) {
    return new AiError(
      "AI belum diatur. Isi ANTHROPIC_API_KEY di file .env.local (atau jalankan `ant auth login`), lalu coba lagi.",
      503,
    );
  }
  if (err instanceof Anthropic.NotFoundError) {
    return new AiError(
      `Model "${AI_MODEL}" tidak ditemukan. Periksa AI_MODEL di .env.local.`,
      503,
    );
  }
  if (err instanceof Anthropic.RateLimitError) {
    return new AiError("AI sedang sibuk. Tunggu sebentar lalu coba lagi.", 429);
  }
  if (err instanceof Anthropic.APIError) {
    console.error("[ai]", err.status, err.message);
    return new AiError("AI sedang bermasalah. Coba lagi nanti.", 502);
  }
  console.error("[ai]", err);
  return new AiError("Tidak bisa menghubungi AI. Periksa koneksi internet.", 502);
}

// Bungkus handler route: ubah AiError jadi respons JSON { error }.
export async function aiRoute(run: () => Promise<unknown>): Promise<Response> {
  try {
    return Response.json(await run());
  } catch (err) {
    const e = toAiError(err);
    return Response.json({ error: e.message }, { status: e.status });
  }
}

// Ambil body JSON dengan aman; body rusak dianggap permintaan salah.
export async function readBody<T>(request: Request): Promise<T> {
  try {
    return (await request.json()) as T;
  } catch {
    throw new AiError("Permintaan tidak valid.", 400);
  }
}

export const clip = (s: unknown, max: number) =>
  typeof s === "string" ? s.slice(0, max) : "";

// Font piksel di aplikasi tidak punya simbol matematika khusus.
export const PLAIN_TEXT_RULE =
  "Tulis hanya dengan huruf, angka, dan tanda baca biasa. Jangan pakai simbol khusus seperti akar, integral, panah, atau simbol logika; tulis dengan kata (mis. 'akar dari', 'integral', 'jika ... maka', 'dan', 'atau', 'bukan'). Pangkat boleh ditulis dengan ^ atau ² ³. Jangan pakai Markdown, LaTeX, atau tabel.";
