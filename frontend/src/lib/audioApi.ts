// Typed API client for the standalone audio playback feature. Deliberately
// self-contained (does not import from "./api") so this feature can compile
// and run without any of the shared files it will eventually be wired into
// (router, layout, App routes) touching it back.

const TOKEN_KEY = "shiruvox_token";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type ApiResponse<T> = {
  success: boolean;
  message: string;
  data: T;
};

export type AudioItem = {
  id: string;
  filename: string;
  duration_seconds: number | null;
  status: string;
};

function authHeaders(): Record<string, string> {
  const token = localStorage.getItem(TOKEN_KEY);
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg ?? JSON.stringify(d)).join("; ");
    }
    if (typeof body?.message === "string") return body.message;
  } catch {
    // response wasn't JSON — fall through to generic message
  }
  return `Request failed (${res.status})`;
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...authHeaders(),
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...((options.headers as Record<string, string>) ?? {}),
  };
  const res = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as T;
}

export function listAudio() {
  return apiFetch<ApiResponse<AudioItem[]>>("/audio");
}

export function getAudio(audioId: string) {
  return apiFetch<ApiResponse<AudioItem>>(`/audio/${audioId}`);
}

export function uploadAudio(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<ApiResponse<AudioItem>>("/audio/", {
    method: "POST",
    body: formData,
  });
}

export function deleteAudio(audioId: string) {
  return apiFetch<ApiResponse<null>>(`/audio/${audioId}`, {
    method: "DELETE",
  });
}

/**
 * The stream endpoint requires the same Bearer auth as every other audio
 * route, which a plain `<audio src="...">` can't attach. This fetches the
 * bytes once and hands back a blob: URL the <audio> element can use as its
 * src. Callers must URL.revokeObjectURL() it when done (on track change /
 * unmount) to avoid leaking memory.
 */
export async function fetchAudioStreamUrl(audioId: string): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/audio/${audioId}/stream`, {
    headers: authHeaders(),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}
