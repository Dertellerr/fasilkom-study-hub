import {
  GoogleGenAI,
  ThinkingLevel,
  type Content,
  type Part,
} from "@google/genai";

export const AI_MODEL = process.env.AI_MODEL || "gemini-4-hydrogen";
const FALLBACK_MODEL = "gemini-3.1-flash-lite";

let client: GoogleGenAI | null = null;
function getClient(): GoogleGenAI {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey) {
    throw new AiError(
      "AI belum diatur. Isi GEMINI_API_KEY di file .env.local, lalu coba lagi.",
      503,
    );
  }
  return (client ??= new GoogleGenAI({
    apiKey,
    httpOptions: { headers: { "User-Agent": "aistudio-build" } },
  }));
}

export class AiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

type Msg = {
  role: "user" | "assistant";
  content: string | Part[];
};

const THINKING_MAP = {
  low: ThinkingLevel.LOW,
  medium: ThinkingLevel.MEDIUM,
  high: ThinkingLevel.HIGH,
} as const;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function isUnavailable(err: unknown): boolean {
  const status = (err as { status?: number })?.status;
  const msg = String((err as { message?: string })?.message ?? "");
  return status === 503 || msg.includes("UNAVAILABLE");
}

function toGeminiSchema(
  node: Record<string, unknown>,
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(node)) {
    if (k === "additionalProperties") continue;
    if (k === "type" && typeof v === "string") {
      out.type = v.toUpperCase();
    } else if (k === "properties" && v && typeof v === "object") {
      const props: Record<string, unknown> = {};
      for (const [pk, pv] of Object.entries(
        v as Record<string, Record<string, unknown>>,
      )) {
        props[pk] = toGeminiSchema(pv);
      }
      out.properties = props;
    } else if (k === "items" && v && typeof v === "object") {
      out.items = toGeminiSchema(v as Record<string, unknown>);
    } else {
      out[k] = v;
    }
  }
  return out;
}

export async function askGemini({
  system,
  messages,
  schema,
  effort,
}: {
  system: string;
  messages: Msg[];
  schema?: Record<string, unknown>;
  effort?: "low" | "medium" | "high";
  maxTokens?: number;
}): Promise<string> {
  const contents: Content[] = messages.map((m) => ({
    role: m.role === "assistant" ? "model" : "user",
    parts: typeof m.content === "string" ? [{ text: m.content }] : m.content,
  }));

  const callModel = async (model: string) => {
    const res = await getClient().models.generateContent({
      model,
      contents,
      config: {
        systemInstruction: system,
        ...(effort && model === AI_MODEL
          ? { thinkingConfig: { thinkingLevel: THINKING_MAP[effort] } }
          : {}),
        ...(schema
          ? {
              responseMimeType: "application/json",
              responseSchema: toGeminiSchema(schema),
            }
          : {}),
      },
    });
    const text = (res.text ?? "").trim();
    if (!text) throw new AiError("AI tidak memberi jawaban. Coba lagi.", 502);
    return text;
  };

  try {
    try {
      return await callModel(AI_MODEL);
    } catch (err) {
      if (!isUnavailable(err)) throw err;
      await sleep(1200);
      try {
        return await callModel(AI_MODEL);
      } catch (err2) {
        if (!isUnavailable(err2) || AI_MODEL === FALLBACK_MODEL) throw err2;
        return await callModel(FALLBACK_MODEL);
      }
    }
  } catch (err) {
    throw toAiError(err);
  }
}

// Alias agar route chat/rangkum/soal tetap kompatibel tanpa edit.
export const askClaude = askGemini;

function toAiError(err: unknown): AiError {
  if (err instanceof AiError) return err;
  const status = (err as { status?: number })?.status;
  const msg = String((err as { message?: string })?.message ?? "");

  if (
    status === 401 ||
    status === 403 ||
    msg.includes("API_KEY_INVALID") ||
    msg.includes("PERMISSION_DENIED")
  ) {
    return new AiError(
      "API key Gemini tidak valid atau belum diatur. Periksa GEMINI_API_KEY di .env.local.",
      503,
    );
  }
  if (status === 404 || msg.includes("NOT_FOUND")) {
    return new AiError(
      `Model "${AI_MODEL}" tidak ditemukan. Periksa AI_MODEL di .env.local.`,
      503,
    );
  }
  if (status === 429 || msg.includes("RESOURCE_EXHAUSTED")) {
    return new AiError(
      "AI sedang sibuk / limit tercapai. Tunggu sebentar lalu coba lagi.",
      429,
    );
  }
  if (status === 503 || msg.includes("UNAVAILABLE")) {
    return new AiError(
      "Server AI sedang penuh sementara. Tunggu beberapa detik lalu coba lagi.",
      503,
    );
  }
  console.error("[ai]", status, msg);
  return new AiError("AI sedang bermasalah. Coba lagi nanti.", 502);
}

export async function aiRoute(run: () => Promise<unknown>): Promise<Response> {
  try {
    return Response.json(await run());
  } catch (err) {
    const e = toAiError(err);
    return Response.json({ error: e.message }, { status: e.status });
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
