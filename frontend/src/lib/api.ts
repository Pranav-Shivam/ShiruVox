import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY } from "../llm/LlmSessionContext";

export const TOKEN_KEY = "shiruvox_token";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type ApiResponse<T> = {
  success: boolean;
  message: string;
  data: T;
};

type HealthResponse = ApiResponse<{ status: string }>;

export async function checkHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/health`);
  return res.json();
}

function authHeaders(): Record<string, string> {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};

  const sessionProvider = sessionStorage.getItem(LLM_PROVIDER_KEY);
  const sessionApiKey = sessionStorage.getItem(LLM_API_KEY_KEY);
  if (sessionProvider) headers["X-LLM-Provider"] = sessionProvider;
  if (sessionApiKey) headers["X-LLM-Api-Key"] = sessionApiKey;

  return headers;
}

export const UNAUTHORIZED_EVENT = "shiruvox:unauthorized";

function notifyIfUnauthorized(res: Response): void {
  if (res.status === 401) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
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
    notifyIfUnauthorized(res);
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as T;
}

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

export type UserInfo = { id: string; email: string };
export type TokenInfo = { access_token: string; token_type: string };

export function registerUser(email: string, password: string) {
  return apiFetch<ApiResponse<UserInfo>>("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function loginUser(email: string, password: string) {
  return apiFetch<ApiResponse<TokenInfo>>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

// ---------------------------------------------------------------------------
// Documents
// ---------------------------------------------------------------------------

export type DocumentItem = {
  id: string;
  title: string;
  filename: string;
  page_count: number | null;
  status: string;
};

export function listDocuments() {
  return apiFetch<ApiResponse<DocumentItem[]>>("/documents");
}

export function getDocument(documentId: string) {
  return apiFetch<ApiResponse<DocumentItem>>(`/documents/${documentId}`);
}

export function uploadDocument(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<ApiResponse<DocumentItem>>("/documents/upload", {
    method: "POST",
    body: formData,
  });
}

export function deleteDocument(documentId: string) {
  return apiFetch<ApiResponse<null>>(`/documents/${documentId}`, {
    method: "DELETE",
  });
}

export function refreshDocument(documentId: string) {
  return apiFetch<ApiResponse<DocumentItem>>(`/documents/${documentId}/refresh`, {
    method: "POST",
  });
}

export type DocumentTagsItem = { document_id: string; tags: string[] };

export function listDocumentTags(documentId: string) {
  return apiFetch<ApiResponse<DocumentTagsItem>>(`/documents/${documentId}/tags`);
}

export function assignDocumentTag(documentId: string, name: string) {
  return apiFetch<ApiResponse<DocumentTagsItem>>(`/documents/${documentId}/tags`, {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

// ---------------------------------------------------------------------------
// YouTube
// ---------------------------------------------------------------------------

export type VideoItem = {
  id: string;
  url: string;
  video_id: string;
  title: string | null;
  status: string;
};

export function listVideos() {
  return apiFetch<ApiResponse<VideoItem[]>>("/youtube");
}

export function getVideo(videoRowId: string) {
  return apiFetch<ApiResponse<VideoItem>>(`/youtube/${videoRowId}`);
}

export function submitVideo(url: string) {
  return apiFetch<ApiResponse<VideoItem>>("/youtube", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
}

export function deleteVideo(videoId: string) {
  return apiFetch<ApiResponse<null>>(`/youtube/${videoId}`, {
    method: "DELETE",
  });
}

export function refreshVideo(videoId: string) {
  return apiFetch<ApiResponse<VideoItem>>(`/youtube/${videoId}/refresh`, {
    method: "POST",
  });
}

export type TranscriptChunkItem = {
  position: number;
  timestamp_seconds: number | null;
  text: string;
};

export type VideoTranscriptItem = {
  video_id: string;
  chunks: TranscriptChunkItem[];
};

export function getVideoTranscript(videoId: string) {
  return apiFetch<ApiResponse<VideoTranscriptItem>>(`/youtube/${videoId}/transcript`);
}

// ---------------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------------

export type ConversationItem = { id: string; source_type: string; source_id: string };

export type Citation = {
  chunk_id: string;
  page_number: number | null;
  timestamp_seconds: number | null;
};

export type MessageItem = {
  id: string;
  role: string;
  persona_id: string | null;
  content: string;
  citations: Citation[];
  status: string;
};

export type MessageListResult = {
  items: MessageItem[];
  total: number;
  page: number;
  page_size: number;
};

export function listConversations() {
  return apiFetch<ApiResponse<ConversationItem[]>>("/chat/conversations");
}

export function getMessages(conversationId: string, page = 1, pageSize = 50) {
  return apiFetch<ApiResponse<MessageListResult>>(
    `/chat/conversations/${conversationId}/messages?page=${page}&page_size=${pageSize}`
  );
}

export async function exportConversation(conversationId: string): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/chat/conversations/${conversationId}/export`, {
    headers: authHeaders(),
  });
  if (!res.ok) {
    notifyIfUnauthorized(res);
    throw new Error(await parseErrorMessage(res));
  }
  return res.text();
}

export type SendMessagePayload = {
  content: string;
  persona_id?: string | null;
  page_number?: number | null;
  page_window?: number | null;
  provider?: string | null;
};

/**
 * POST /chat/{source_type}/{source_id}/messages returns a raw text/event-stream
 * body that is just plain text chunks (no "data:"/JSON framing) — this streams
 * them to `onChunk` as they arrive.
 */
export async function streamChatMessage(
  sourceType: string,
  sourceId: string,
  payload: SendMessagePayload,
  onChunk: (text: string) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/chat/${sourceType}/${sourceId}/messages`, {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  if (!res.ok || !res.body) {
    notifyIfUnauthorized(res);
    throw new Error(await parseErrorMessage(res));
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    onChunk(decoder.decode(value, { stream: true }));
  }
}

export type DualLearnerPayload = {
  user_message?: string | null;
  page_number?: number | null;
  page_window?: number | null;
  provider?: string | null;
};

export type DualLearnerFrame = { persona: string; delta: string };

/**
 * POST /chat/{source_type}/{source_id}/dual-learner returns SSE frames shaped
 * `data: {"persona": ..., "delta": ...}\n\n` — this parses and forwards each
 * frame to `onFrame` as it arrives.
 */
export async function streamDualLearner(
  sourceType: string,
  sourceId: string,
  payload: DualLearnerPayload,
  onFrame: (frame: DualLearnerFrame) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/chat/${sourceType}/${sourceId}/dual-learner`, {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  if (!res.ok || !res.body) {
    notifyIfUnauthorized(res);
    throw new Error(await parseErrorMessage(res));
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let sepIndex: number;
    while ((sepIndex = buffer.indexOf("\n\n")) !== -1) {
      const rawFrame = buffer.slice(0, sepIndex).trim();
      buffer = buffer.slice(sepIndex + 2);
      if (!rawFrame.startsWith("data:")) continue;
      const jsonStr = rawFrame.slice(5).trim();
      try {
        onFrame(JSON.parse(jsonStr) as DualLearnerFrame);
      } catch {
        // ignore malformed frame
      }
    }
  }
}

// ---------------------------------------------------------------------------
// Study
// ---------------------------------------------------------------------------

export type PageSummary = {
  document_id: string;
  page_number: number;
  extracted_info: string;
  explained_simple: string;
  key_terms: string;
};

export function getPageSummary(documentId: string, pageNumber: number) {
  return apiFetch<ApiResponse<PageSummary>>(`/study/${documentId}/pages/${pageNumber}`);
}

/**
 * The page-image endpoint requires the same Bearer auth as every other API
 * call, which an <img src="..."> can't send -- fetch it as a blob and hand
 * back an object URL for the caller to revoke when done.
 */
export async function getPageImageUrl(documentId: string, pageNumber: number): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/documents/${documentId}/pages/${pageNumber}/image`, {
    headers: authHeaders(),
  });
  if (!res.ok) {
    notifyIfUnauthorized(res);
    throw new Error(await parseErrorMessage(res));
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

// ---------------------------------------------------------------------------
// Video explanation (block by block)
// ---------------------------------------------------------------------------

export type VideoBlock = {
  block_number: number;
  start_seconds: number | null;
  end_seconds: number | null;
  explanation: string;
  key_terms: string;
};

export type VideoBlocks = {
  video_id: string;
  blocks: VideoBlock[];
};

export function getVideoBlocks(videoId: string) {
  return apiFetch<ApiResponse<VideoBlocks>>(`/youtube/${videoId}/blocks`);
}

// ---------------------------------------------------------------------------
// Notes
// ---------------------------------------------------------------------------

export type NoteItem = { source_type: string; source_id: string; content: string };

export function getNote(sourceType: string, sourceId: string) {
  return apiFetch<ApiResponse<NoteItem>>(`/notes/${sourceType}/${sourceId}`);
}

export function updateNote(sourceType: string, sourceId: string, content: string) {
  return apiFetch<ApiResponse<NoteItem>>(`/notes/${sourceType}/${sourceId}`, {
    method: "PUT",
    body: JSON.stringify({ content }),
  });
}

// ---------------------------------------------------------------------------
// Search
// ---------------------------------------------------------------------------

export type SearchHit = {
  chunk_id: string;
  text: string;
  page_number: number | null;
  timestamp_seconds: number | null;
};

export function globalSearch(query: string, nResults = 10) {
  return apiFetch<ApiResponse<{ hits: SearchHit[] }>>("/search", {
    method: "POST",
    body: JSON.stringify({ query, n_results: nResults }),
  });
}

// ---------------------------------------------------------------------------
// System
// ---------------------------------------------------------------------------

export type OllamaRecommendation = { model: string; vram_mb: number | null };

export function getOllamaRecommendation() {
  return apiFetch<ApiResponse<OllamaRecommendation>>("/system/ollama-recommendation");
}
