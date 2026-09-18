// Client for ShiruVox's own backend PR-review endpoint only. This is
// deliberately a separate file from lib/api.ts (per the porting brief) -
// PrReview.tsx also talks directly to the Azure DevOps REST API from the
// browser (see PrReview.tsx), which never touches lib/api.ts or this file.
// The only thing that reaches our backend is the PR title/description/diff
// text - never the Azure DevOps org/PAT.
import { TOKEN_KEY } from "./api";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type PrFinding = {
  file: string;
  line: number | null;
  issue: string;
  suggestion: string | null;
};

export type PrChecklist = {
  has_tests: boolean | null;
  has_migration: boolean | null;
  breaking_change: boolean | null;
  doc_updated: boolean | null;
  naming_consistent: boolean | null;
  conventions_followed: boolean | null;
};

export type PrBlastRadius = {
  affected_areas: string[];
  risk_note: string;
};

export type PrEffortEstimate = {
  label: string;
  minutes_range: string;
};

export type PrReviewResult = {
  classification: string;
  summary: string;
  risk: string;
  llm_effort: string;
  walkthrough: string;
  must_fix: PrFinding[];
  should_fix: PrFinding[];
  minor: PrFinding[];
  security: PrFinding[];
  checklist: PrChecklist;
  blast_radius: PrBlastRadius;
  post_comment: string;
  health_score: number;
  effort_estimate: PrEffortEstimate;
  provider: string;
  model: string;
};

export type AnalyzePrPayload = {
  pr_title: string;
  diff: string;
  pr_id?: string | null;
  pr_description?: string | null;
  source_branch?: string | null;
  target_branch?: string | null;
  team_conventions?: string[] | null;
  reviewer_notes?: string | null;
  open_thread_count?: number;
  reviewer_rejection_count?: number;
  provider?: string | null;
  model?: string | null;
};

export type ApiEnvelope<T> = {
  success: boolean;
  message: string;
  data: T;
};

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg ?? JSON.stringify(d)).join("; ");
    }
    if (typeof body?.message === "string") return body.message;
  } catch {
    // response wasn't JSON - fall through to generic message
  }
  return `Request failed (${res.status})`;
}

export async function analyzePrReview(payload: AnalyzePrPayload): Promise<ApiEnvelope<PrReviewResult>> {
  const token = localStorage.getItem(TOKEN_KEY);
  const res = await fetch(`${API_BASE_URL}/pr_review/analyze`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }
  return (await res.json()) as ApiEnvelope<PrReviewResult>;
}
