// Client for the RAG eval results routes (contract: eval/results/run.schema.json).
import { TOKEN_KEY, UNAUTHORIZED_EVENT, type ApiResponse } from "./api";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export const METRIC_KEYS = ["faithfulness", "context_precision", "context_recall", "answer_relevancy"] as const;
export type MetricKey = (typeof METRIC_KEYS)[number];
export type Scores = Record<MetricKey, number | null>;

export type EvalLatency = { mean_ms: number; p50_ms: number; p95_ms: number };

export type EvalRunSummary = {
  run_id: string;
  created_at: string;
  config: { name: string; [key: string]: unknown };
  judge: { model: string; [key: string]: unknown };
  dataset: { n_items: number; [key: string]: unknown };
  metrics: { aggregate: Scores; by_surface: Record<string, Scores> };
  latency: EvalLatency;
};

export type EvalSample = {
  id: string;
  surface: string;
  source_type: string;
  source_id: string;
  difficulty: string;
  question: string;
  ground_truth: string;
  contexts: string[];
  answer: string;
  scores: Scores;
  latency_ms: number;
};

export type EvalRun = EvalRunSummary & { samples: EvalSample[] };

async function evalFetch<T>(path: string): Promise<T> {
  const token = localStorage.getItem(TOKEN_KEY);
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") message = body.detail;
      else if (typeof body?.message === "string") message = body.message;
    } catch {
      // non-JSON error body - keep generic message
    }
    throw new Error(message);
  }
  const body = (await res.json()) as ApiResponse<T>;
  return body.data;
}

export function listEvalRuns(): Promise<EvalRunSummary[]> {
  return evalFetch<EvalRunSummary[]>("/eval/runs");
}

export function getEvalRun(runId: string): Promise<EvalRun> {
  return evalFetch<EvalRun>(`/eval/runs/${encodeURIComponent(runId)}`);
}
