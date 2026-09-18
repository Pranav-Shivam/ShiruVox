import { TOKEN_KEY, type ApiResponse } from "./api";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type CleanedTextResult = { cleaned_text: string };

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (typeof body?.message === "string") return body.message;
  } catch {
    // response wasn't JSON — fall through to generic message
  }
  return `Request failed (${res.status})`;
}

/**
 * Sends a raw dictation transcript (captured client-side via the browser's
 * Web Speech API) to the backend for grammar/punctuation cleanup via the
 * configured LLM provider. Stateless — nothing is persisted server-side.
 */
export async function cleanDictationText(
  text: string,
  options?: { provider?: string; model?: string }
): Promise<ApiResponse<CleanedTextResult>> {
  const token = localStorage.getItem(TOKEN_KEY);
  const res = await fetch(`${API_BASE_URL}/dictation/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ text, provider: options?.provider, model: options?.model }),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as ApiResponse<CleanedTextResult>;
}
