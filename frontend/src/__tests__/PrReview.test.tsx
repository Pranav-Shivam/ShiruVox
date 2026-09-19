import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/ToastContext";
import { LlmSessionProvider } from "../llm/LlmSessionContext";
import { PrReview } from "../pages/PrReview";
import { ThemeProvider } from "../theme/ThemeContext";

function renderPrReview() {
  return render(
    <MemoryRouter>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <LlmSessionProvider>
              <PrReview />
            </LlmSessionProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

const AI_REVIEW_RESULT = {
  classification: "Yellow",
  summary: "Small bugfix PR that looks mostly safe.",
  risk: "Safe refactor",
  llm_effort: "Low",
  walkthrough: "Fixes a divide-by-zero bug.",
  must_fix: [{ file: "app/math_utils.py", line: 7, issue: "No zero check before dividing.", suggestion: "Raise on b == 0." }],
  should_fix: [],
  minor: [],
  security: [],
  checklist: {
    has_tests: false,
    has_migration: false,
    breaking_change: false,
    doc_updated: false,
    naming_consistent: true,
    conventions_followed: true,
  },
  blast_radius: { affected_areas: ["app/math_utils.py"], risk_note: "Low risk, isolated function." },
  post_comment: "## AI Review Summary\n...",
  health_score: 88,
  effort_estimate: { label: "Low", minutes_range: "5-15 min" },
  provider: "ollama",
  model: "phi4-mini:3.8b",
};

function jsonResponse(body: unknown) {
  return Promise.resolve({
    ok: true,
    json: async () => body,
    text: async () => (typeof body === "string" ? body : JSON.stringify(body)),
  } as Response);
}

function mockAdoAndBackend() {
  return vi.fn().mockImplementation((url: string) => {
    const u = String(url);
    if (u.includes("/pullrequests/") && u.includes("/iterations/") && u.includes("/changes")) {
      return jsonResponse({
        changeEntries: [{ item: { path: "/app/math_utils.py", isFolder: false }, changeType: 4 }],
      });
    }
    if (u.includes("/iterations?api-version")) {
      return jsonResponse({ value: [{ id: 1 }] });
    }
    if (u.includes("/items?path=")) {
      return jsonResponse("def divide(a, b):\n    return a / b\n");
    }
    if (u.includes("/pullrequests/") ) {
      return jsonResponse({
        pullRequestId: 42,
        title: "Fix divide-by-zero",
        description: "Small bugfix PR.",
        sourceRefName: "refs/heads/fix/divide",
        targetRefName: "refs/heads/main",
        lastMergeSourceCommit: { commitId: "sourcecommit" },
        lastMergeTargetCommit: { commitId: "targetcommit" },
      });
    }
    if (u.includes("/api/v1/pr_review/analyze")) {
      return jsonResponse({ success: true, message: "PR review generated.", data: AI_REVIEW_RESULT });
    }
    throw new Error(`Unexpected fetch: ${u}`);
  });
}

describe("PrReview", () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    // vitest doesn't run in RTL's "globals" mode, so @testing-library/react's
    // auto-cleanup-after-each never registers - without this, this file's
    // second test would see both tests' rendered DOM at once.
    cleanup();
  });

  it("loads a PR's diff from Azure DevOps and renders the AI review after running it", async () => {
    vi.stubGlobal("fetch", mockAdoAndBackend());

    renderPrReview();

    fireEvent.change(screen.getByPlaceholderText("Organization"), { target: { value: "my-org" } });
    fireEvent.change(screen.getByPlaceholderText("Project"), { target: { value: "my-project" } });
    fireEvent.change(screen.getByPlaceholderText("Repository"), { target: { value: "my-repo" } });
    fireEvent.change(screen.getByPlaceholderText("Personal Access Token"), { target: { value: "fake-pat" } });
    fireEvent.change(screen.getByPlaceholderText("PR number"), { target: { value: "42" } });

    fireEvent.click(screen.getByRole("button", { name: "Load PR" }));

    await waitFor(() => expect(screen.getByText(/Fix divide-by-zero/)).toBeInTheDocument());
    expect(screen.getByText(/1 file\(s\)/)).toBeInTheDocument();

    // The PAT must never be sent to our own backend.
    fireEvent.click(screen.getByRole("button", { name: "Run AI Review" }));

    await waitFor(() => expect(screen.getByText("Yellow")).toBeInTheDocument());
    expect(screen.getByText(/Health score: 88\/100/)).toBeInTheDocument();
    expect(screen.getByText(/No zero check before dividing\./)).toBeInTheDocument();

    const fetchMock = vi.mocked(fetch);
    const backendCall = fetchMock.mock.calls.find(([url]) => String(url).includes("/api/v1/pr_review/analyze"));
    expect(backendCall).toBeDefined();
    const backendBody = JSON.parse((backendCall![1] as RequestInit).body as string);
    expect(backendBody.diff).not.toContain("fake-pat");
    expect(JSON.stringify(backendBody)).not.toContain("fake-pat");
  });

  it("saves team conventions to localStorage", () => {
    vi.stubGlobal("fetch", mockAdoAndBackend());

    renderPrReview();

    fireEvent.change(screen.getByPlaceholderText(/Always add a test/), {
      target: { value: "Always add a test for bug fixes." },
    });

    expect(localStorage.getItem("pr_review_team_conventions")).toBe("Always add a test for bug fixes.");
  });
});
