import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/ToastContext";
import { getEvalRun, listEvalRuns, type EvalRun, type EvalSample, type Scores } from "../lib/evalApi";
import { LlmSessionProvider } from "../llm/LlmSessionContext";
import { Eval } from "../pages/Eval";
import { ThemeProvider } from "../theme/ThemeContext";

const scores = (f: number | null, p: number | null, r: number | null, a: number | null): Scores => ({
  faithfulness: f,
  context_precision: p,
  context_recall: r,
  answer_relevancy: a,
});

const sample = (id: string, surface: string, difficulty: string, s: Scores): EvalSample => ({
  id,
  surface,
  source_type: "document",
  source_id: "doc-1",
  difficulty,
  question: `Question ${id}`,
  ground_truth: `Truth ${id}`,
  contexts: [`Context A ${id}`, `Context B ${id}`],
  answer: `Answer ${id}`,
  scores: s,
  latency_ms: 100,
});

function makeRun(run_id: string, created_at: string, name: string, agg: Scores, samples: EvalSample[] = []): EvalRun {
  return {
    run_id,
    created_at,
    config: { name },
    judge: { model: "judge-x" },
    dataset: { n_items: samples.length || 3 },
    metrics: { aggregate: agg, by_surface: {} },
    latency: { mean_ms: 120, p50_ms: 110, p95_ms: 300 },
    samples,
  };
}

const BASE = makeRun("run-a", "2026-01-01T00:00:00Z", "baseline", scores(0.5, 0.6, null, 0.8));
const CAND = makeRun("run-b", "2026-02-01T00:00:00Z", "hyde-on", scores(0.7, 0.55, 0.9, null), [
  sample("s1", "document_chat", "easy", scores(0.9, 0.5, 0.5, 0.5)),
  sample("s2", "youtube_chat", "hard", scores(0.1, 0.5, 0.5, 0.5)),
  sample("s3", "document_chat", "hard", scores(0.4, 0.5, 0.5, 0.5)),
  sample("s4", "study", "easy", scores(null, 0.5, null, null)),
]);

function jsonOk(data: unknown) {
  return Promise.resolve({ ok: true, status: 200, json: async () => ({ success: true, message: "ok", data }) } as Response);
}

function mockApi(runs: EvalRun[]) {
  return vi.fn().mockImplementation((url: string) => {
    const u = String(url);
    const m = u.match(/\/eval\/runs\/([^/?]+)$/);
    if (m) return jsonOk(runs.find((r) => r.run_id === m[1]));
    if (u.endsWith("/eval/runs")) return jsonOk(runs.map((r) => ({ ...r, samples: undefined })));
    throw new Error(`Unexpected fetch: ${u}`);
  });
}

function renderEval() {
  return render(
    <MemoryRouter>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <LlmSessionProvider>
              <Eval />
            </LlmSessionProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  // Recharts needs ResizeObserver, which jsdom lacks.
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("evalApi", () => {
  it("sends bearer token and unwraps the envelope", async () => {
    localStorage.setItem("shiruvox_token", "tok");
    const fetchMock = mockApi([BASE, CAND]);
    vi.stubGlobal("fetch", fetchMock);

    const runs = await listEvalRuns();
    expect(runs.map((r) => r.run_id)).toEqual(["run-a", "run-b"]);
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/v1\/eval\/runs$/);
    expect(init.headers.Authorization).toBe("Bearer tok");

    const run = await getEvalRun("run-b");
    expect(run.samples).toHaveLength(4);
  });

  it("throws the backend detail on error and signals 401", async () => {
    const onUnauthorized = vi.fn();
    window.addEventListener("shiruvox:unauthorized", onUnauthorized);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: "Not authenticated" }) }));
    await expect(getEvalRun("x")).rejects.toThrow("Not authenticated");
    expect(onUnauthorized).toHaveBeenCalled();
    window.removeEventListener("shiruvox:unauthorized", onUnauthorized);
  });
});

describe("Eval page", () => {
  it("shows loading then the overview with n/a for null scores", async () => {
    vi.stubGlobal("fetch", mockApi([BASE, CAND]));
    renderEval();
    expect(screen.getByText(/Loading eval runs/)).toBeInTheDocument();

    const table = await screen.findByRole("table");
    const rowA = within(table).getByText("baseline").closest("tr")!;
    expect(within(rowA).getByText("0.500")).toBeInTheDocument();
    expect(within(rowA).getByText("n/a")).toBeInTheDocument(); // context_recall null
    const rowB = within(table).getByText("hyde-on").closest("tr")!;
    expect(within(rowB).getByText("0.900")).toBeInTheDocument();
  });

  it("sorts the overview by a metric, nulls last", async () => {
    vi.stubGlobal("fetch", mockApi([BASE, CAND]));
    renderEval();
    const table = await screen.findByRole("table");
    const order = () => within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[1].textContent);
    expect(order()).toEqual(["hyde-on", "baseline"]); // newest first by default

    fireEvent.click(within(table).getByRole("button", { name: "Context recall" })); // desc
    expect(order()).toEqual(["hyde-on", "baseline"]); // baseline null -> last
    fireEvent.click(within(table).getByRole("button", { name: /Context recall/ })); // asc
    expect(order()).toEqual(["hyde-on", "baseline"]); // null still last

    fireEvent.click(within(table).getByRole("button", { name: "Faithfulness" })); // desc
    expect(order()).toEqual(["hyde-on", "baseline"]);
    fireEvent.click(within(table).getByRole("button", { name: /Faithfulness/ })); // asc
    expect(order()).toEqual(["baseline", "hyde-on"]);
  });

  it("shows an empty state", async () => {
    vi.stubGlobal("fetch", mockApi([]));
    renderEval();
    expect(await screen.findByText(/No eval runs yet/)).toBeInTheDocument();
  });

  it("shows an error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({ detail: "boom" }) }));
    renderEval();
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
  });

  it("compare computes deltas (candidate minus baseline) with colors and n/a", async () => {
    vi.stubGlobal("fetch", mockApi([BASE, CAND]));
    renderEval();
    await screen.findByRole("table");
    fireEvent.click(screen.getByRole("tab", { name: "Compare" }));

    // defaults: candidate = newest (run-b), baseline = run-a
    expect(screen.getByTestId("delta-faithfulness")).toHaveTextContent("+0.200");
    expect(screen.getByTestId("delta-faithfulness")).toHaveClass("text-success-fg");
    expect(screen.getByTestId("delta-context_precision")).toHaveTextContent("-0.050");
    expect(screen.getByTestId("delta-context_precision")).toHaveClass("text-danger-fg");
    expect(screen.getByTestId("delta-context_recall")).toHaveTextContent("n/a");
    expect(screen.getByTestId("delta-answer_relevancy")).toHaveTextContent("n/a");
  });

  it("drill-down lists worst samples first, excludes null scores, filters, and expands", async () => {
    vi.stubGlobal("fetch", mockApi([BASE, CAND]));
    renderEval();
    await screen.findByRole("table");
    fireEvent.click(screen.getByRole("tab", { name: "Drill-down" }));

    await screen.findByText("Question s2");
    const questions = () => screen.getAllByRole("listitem").map((li) => li.textContent?.match(/Question s\d/)?.[0]);
    expect(questions()).toEqual(["Question s2", "Question s3", "Question s1"]); // s4 has null faithfulness
    expect(screen.getByText(/1 without a score excluded/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Difficulty"), { target: { value: "hard" } });
    expect(questions()).toEqual(["Question s2", "Question s3"]);
    fireEvent.change(screen.getByLabelText("Surface"), { target: { value: "document_chat" } });
    expect(questions()).toEqual(["Question s3"]);

    const toggle = screen.getByRole("button", { name: /Question s3/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Answer s3")).toBeInTheDocument();
    expect(screen.getByText("Truth s3")).toBeInTheDocument();
    expect(screen.getByText("Context A s3")).toBeInTheDocument();
  });

  it("drill-down surfaces run load errors", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) =>
      String(url).endsWith("/eval/runs")
        ? jsonOk([BASE, CAND])
        : Promise.resolve({ ok: false, status: 404, json: async () => ({ detail: "Eval run not found." }) }),
    );
    vi.stubGlobal("fetch", fetchMock);
    renderEval();
    await screen.findByRole("table");
    fireEvent.click(screen.getByRole("tab", { name: "Drill-down" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Eval run not found."));
  });
});
