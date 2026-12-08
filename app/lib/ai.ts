export const AI_MODEL = process.env.AI_MODEL || "openai/gpt-4o-mini";

export class AiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

export type ContentPart =
  | { type: "text"; text: string }
  | { type: "file"; file: { filename: string; file_data: string } };

type Msg = {
  role: "user" | "assistant";
  content: string | ContentPart[];
};

const FALLBACK_MODELS = [
  "openai/gpt-4o-mini",
  "anthropic/claude-3.5-haiku",
  "google/gemini-2.5-flash",
];

function extractText(content: unknown): string {
  if (typeof content === "string") return content.trim();
  if (Array.isArray(content)) {
    return content
      .map((part) =>
        part && typeof part === "object" && "text" in part
          ? String((part as { text?: unknown }).text ?? "")
          : "",
      )
      .join("")
      .trim();
  }
  return "";
}

export async function askOpenRouter({
  system,
  messages,
  schema,
  maxTokens = 8000,
}: {
  system: string;
  messages: Msg[];
  schema?: Record<string, unknown>;
  effort?: "low" | "medium" | "high";
  maxTokens?: number;
}): Promise<string> {
  const apiKey = process.env.OPENROUTER_API_KEY?.trim();
  if (!apiKey) {
    throw new AiError(
      "AI belum diatur. Isi OPENROUTER_API_KEY di file .env.local, lalu coba lagi.",
      503,
    );
  }

  const isFree = AI_MODEL === "openrouter/free" || AI_MODEL.endsWith(":free");
  const models = isFree
    ? [AI_MODEL]
    : [AI_MODEL, ...FALLBACK_MODELS.filter((m) => m !== AI_MODEL)];

  let res: Response;
  try {
    res = await fetch("https://openrouter.ai/api/v1/chat/completions", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
        "HTTP-Referer": process.env.PUBLIC_APP_URL || "http://localhost:3000",
        "X-Title": "STucil",
      },
      body: JSON.stringify({
        model: AI_MODEL,
        ...(models.length > 1 ? { models } : {}),
        ...(isFree
          ? { plugins: [{ id: "file-parser", pdf: { engine: "pdf-text" } }] }
          : {}),
        max_tokens: maxTokens,
        messages: [{ role: "system", content: system }, ...messages],
        ...(schema
          ? {
              response_format: {
                type: "json_schema",
                json_schema: {
                  name: "stucil_output",
                  strict: true,
                  schema,
                },
              },
            }
          : {}),
      }),
    });
  } catch (err) {
    console.error("[ai] network error:", err);
    throw new AiError(
      "Tidak bisa menghubungi OpenRouter. Periksa koneksi internet.",
      502,
    );
  }

  const rawText = await res.text();
  if (!res.ok) {
    console.error("[ai]", res.status, rawText);
    if (res.status === 401 || res.status === 403) {
      throw new AiError(
        "API key OpenRouter tidak valid. Periksa OPENROUTER_API_KEY di .env.local.",
        503,
      );
    }
    if (res.status === 402) {
      throw new AiError(
        "Saldo / kredit OpenRouter habis. Isi kredit di openrouter.ai atau pakai AI_MODEL=openrouter/free.",
        503,
      );
    }
    if (res.status === 404) {
      throw new AiError(
        `Model "${AI_MODEL}" tidak ditemukan di OpenRouter. Periksa AI_MODEL di .env.local.`,
        503,
      );
    }
    if (res.status === 429) {
      throw new AiError(
        "AI sedang sibuk / rate limit tercapai. Tunggu sebentar lalu coba lagi.",
        429,
      );
    }
    throw new AiError("AI sedang bermasalah. Coba lagi nanti.", 502);
  }

  let data: { choices?: Array<{ message?: { content?: unknown } }> };
  try {
    data = JSON.parse(rawText) as typeof data;
  } catch {
    throw new AiError("Respons AI tidak valid. Coba lagi.", 502);
  }

  let text = extractText(data.choices?.[0]?.message?.content);
  if (schema && text.startsWith("```")) {
    text = text
      .replace(/^```(?:json)?\s*/i, "")
      .replace(/\s*```$/, "")
      .trim();
  }
  if (!text) throw new AiError("AI tidak memberi jawaban. Coba lagi.", 502);
  return text;
}

// Alias agar chat/rangkum/soal tetap kompatibel tanpa edit.
export const askClaude = askOpenRouter;

export async function aiRoute(run: () => Promise<unknown>): Promise<Response> {
  try {
    return Response.json(await run());
  } catch (err) {
    if (err instanceof AiError) {
      return Response.json({ error: err.message }, { status: err.status });
    }
    console.error("[ai]", err);
    return Response.json(
      { error: "AI sedang bermasalah. Coba lagi nanti." },
      { status: 502 },
    );
  }
}

export async function readBody<T>(request: Request): Promise<T> {
  try {
    return (await request.json()) as T;
  } catch {
    throw new AiError("Permintaan tidak valid.", 400);
  }
}

export const clip = (s: unknown, max: number) =>
  typeof s === "string" ? s.slice(0, max) : "";

export const PLAIN_TEXT_RULE =
  "Tulis hanya dengan huruf, angka, dan tanda baca biasa. Jangan pakai simbol khusus seperti akar, integral, panah, atau simbol logika; tulis dengan kata (mis. 'akar dari', 'integral', 'jika ... maka', 'dan', 'atau', 'bukan'). Pangkat boleh ditulis dengan ^ atau ² ³. Jangan pakai Markdown, LaTeX, atau tabel.";
