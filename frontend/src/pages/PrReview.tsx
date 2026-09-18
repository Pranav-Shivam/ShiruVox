import { useEffect, useState, type FormEvent } from "react";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";
import { analyzePrReview, type PrFinding, type PrReviewResult } from "../lib/prReviewApi";

// ---------------------------------------------------------------------------
// Session-only Azure DevOps credentials (org/project/repo/PAT). Matches
// PR_Review_Agent (version_3)'s own privacy model: the PAT never touches
// ShiruVox's backend and never persists past the browser tab/session -
// sessionStorage (not localStorage) is exactly that: cleared when the tab
// closes, never sent anywhere but straight to dev.azure.com from here.
// ---------------------------------------------------------------------------
const SESSION_KEY = "pr_review_ado_session";
const CONVENTIONS_KEY = "pr_review_team_conventions";

type AdoCredentials = {
  org: string;
  project: string;
  repo: string;
  pat: string;
};

type AdoPullRequest = {
  pullRequestId: number;
  title: string;
  description?: string;
  sourceRefName: string;
  targetRefName: string;
  lastMergeSourceCommit?: { commitId: string };
  lastMergeTargetCommit?: { commitId: string };
};

type ChangedFile = { path: string; changeType: number };

type DiffOp = {
  type: "equal" | "add" | "remove";
  text: string;
  oldLine: number | null;
  newLine: number | null;
};

type FileDiff = { path: string; ops: DiffOp[]; unifiedText: string };

const ADO_ADD = 1;
const ADO_DELETE = 2;

function loadSessionCredentials(): AdoCredentials {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (!raw) return { org: "", project: "", repo: "", pat: "" };
    return JSON.parse(raw) as AdoCredentials;
  } catch {
    return { org: "", project: "", repo: "", pat: "" };
  }
}

function saveSessionCredentials(creds: AdoCredentials) {
  try {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(creds));
  } catch {
    // sessionStorage unavailable (private mode, etc.) - credentials just won't persist across reloads
  }
}

function loadConventions(): string {
  try {
    return localStorage.getItem(CONVENTIONS_KEY) ?? "";
  } catch {
    return "";
  }
}

function basicAuthHeader(pat: string): string {
  return `Basic ${btoa(":" + pat)}`;
}

async function adoGet(url: string, pat: string, accept: string): Promise<Response> {
  const res = await fetch(url, { headers: { Authorization: basicAuthHeader(pat), Accept: accept } });
  if (!res.ok) throw new Error(`Azure DevOps request failed (${res.status}): ${url}`);
  return res;
}

function adoBase(creds: AdoCredentials): string {
  return `https://dev.azure.com/${encodeURIComponent(creds.org)}/${encodeURIComponent(creds.project)}/_apis/git`;
}

async function fetchPullRequest(creds: AdoCredentials, prId: string): Promise<AdoPullRequest> {
  const res = await adoGet(
    `${adoBase(creds)}/repositories/${encodeURIComponent(creds.repo)}/pullrequests/${prId}?api-version=7.1`,
    creds.pat,
    "application/json"
  );
  return res.json();
}

async function fetchLatestIterationId(creds: AdoCredentials, prId: string): Promise<number> {
  const res = await adoGet(
    `${adoBase(creds)}/repositories/${encodeURIComponent(creds.repo)}/pullrequests/${prId}/iterations?api-version=7.1`,
    creds.pat,
    "application/json"
  );
  const body = await res.json();
  const iterations: Array<{ id: number }> = body.value ?? [];
  if (iterations.length === 0) throw new Error("This pull request has no iterations yet.");
  return iterations[iterations.length - 1].id;
}

async function fetchChangedFiles(creds: AdoCredentials, prId: string, iterationId: number): Promise<ChangedFile[]> {
  const res = await adoGet(
    `${adoBase(creds)}/repositories/${encodeURIComponent(creds.repo)}/pullrequests/${prId}/iterations/${iterationId}/changes?api-version=7.1`,
    creds.pat,
    "application/json"
  );
  const body = await res.json();
  type ChangeEntry = { item?: { path?: string; isFolder?: boolean }; changeType?: number };
  const entries: ChangeEntry[] = body.changeEntries ?? [];
  return entries
    .filter((e) => e.item?.path && !e.item.isFolder)
    .map((e) => ({ path: e.item!.path as string, changeType: e.changeType ?? 0 }));
}

async function fetchFileContent(creds: AdoCredentials, path: string, commitId: string): Promise<string | null> {
  try {
    const url =
      `${adoBase(creds)}/repositories/${encodeURIComponent(creds.repo)}/items` +
      `?path=${encodeURIComponent(path)}&versionDescriptor.version=${encodeURIComponent(commitId)}` +
      `&versionDescriptor.versionType=commit&api-version=7.1`;
    const res = await fetch(url, { headers: { Authorization: basicAuthHeader(creds.pat), Accept: "text/plain" } });
    if (!res.ok) return null;
    return await res.text();
  } catch {
    return null;
  }
}

/** Simple LCS-based line diff. Good enough for typical PR-sized files; for
 * very large files (guard below) it falls back to a coarse "whole file
 * replaced" view instead of hanging the browser on an O(n*m) table. */
function diffLines(oldLines: string[], newLines: string[]): DiffOp[] {
  const n = oldLines.length;
  const m = newLines.length;
  if (n * m > 400_000) {
    const ops: DiffOp[] = [];
    oldLines.forEach((text, i) => ops.push({ type: "remove", text, oldLine: i + 1, newLine: null }));
    newLines.forEach((text, i) => ops.push({ type: "add", text, oldLine: null, newLine: i + 1 }));
    return ops;
  }

  const dp: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = oldLines[i] === newLines[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
  }

  const ops: DiffOp[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (oldLines[i] === newLines[j]) {
      ops.push({ type: "equal", text: oldLines[i], oldLine: i + 1, newLine: j + 1 });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      ops.push({ type: "remove", text: oldLines[i], oldLine: i + 1, newLine: null });
      i++;
    } else {
      ops.push({ type: "add", text: newLines[j], oldLine: null, newLine: j + 1 });
      j++;
    }
  }
  while (i < n) {
    ops.push({ type: "remove", text: oldLines[i], oldLine: i + 1, newLine: null });
    i++;
  }
  while (j < m) {
    ops.push({ type: "add", text: newLines[j], oldLine: null, newLine: j + 1 });
    j++;
  }
  return ops;
}

function toUnifiedDiffText(path: string, ops: DiffOp[], oldCount: number, newCount: number): string {
  const header = `diff --git a/${path} b/${path}\n--- a/${path}\n+++ b/${path}\n@@ -1,${oldCount} +1,${newCount} @@\n`;
  const body = ops.map((op) => (op.type === "equal" ? " " : op.type === "add" ? "+" : "-") + op.text).join("\n");
  return `${header}${body}\n`;
}

const MAX_FILES = 15;

async function loadPrDiff(creds: AdoCredentials, prId: string): Promise<{ pr: AdoPullRequest; files: FileDiff[] }> {
  const pr = await fetchPullRequest(creds, prId);
  const iterationId = await fetchLatestIterationId(creds, prId);
  const changedFiles = (await fetchChangedFiles(creds, prId, iterationId)).slice(0, MAX_FILES);
  const baseCommit = pr.lastMergeTargetCommit?.commitId;
  const targetCommit = pr.lastMergeSourceCommit?.commitId;
  if (!baseCommit || !targetCommit) {
    throw new Error("This pull request is missing merge commit info (has it finished merging its source?).");
  }

  const files: FileDiff[] = [];
  for (const file of changedFiles) {
    const [oldText, newText] = await Promise.all([
      file.changeType === ADO_ADD ? Promise.resolve(null) : fetchFileContent(creds, file.path, baseCommit),
      file.changeType === ADO_DELETE ? Promise.resolve(null) : fetchFileContent(creds, file.path, targetCommit),
    ]);
    const oldLines = oldText != null ? oldText.split("\n") : [];
    const newLines = newText != null ? newText.split("\n") : [];
    const ops = diffLines(oldLines, newLines);
    files.push({ path: file.path, ops, unifiedText: toUnifiedDiffText(file.path, ops, oldLines.length, newLines.length) });
  }
  return { pr, files };
}

function opRowClass(type: DiffOp["type"]): string {
  if (type === "add") return "bg-green-50 dark:bg-green-950/40";
  if (type === "remove") return "bg-red-50 dark:bg-red-950/40";
  return "";
}

function FileDiffView({ file }: { file: FileDiff }) {
  const [open, setOpen] = useState(true);
  return (
    <div className="rounded-lg border border-border bg-surface">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-sm font-mono text-fg"
      >
        <span className="truncate">{file.path}</span>
        <span className="ml-2 flex-shrink-0 text-xs text-fg-muted">{open ? "Hide" : "Show"}</span>
      </button>
      {open && (
        <div className="max-h-96 overflow-auto border-t border-border">
          <table className="w-full border-collapse text-xs font-mono">
            <tbody>
              {file.ops.map((op, idx) => (
                <tr key={idx} className={opRowClass(op.type)}>
                  <td className="w-10 select-none border-r border-border px-2 text-right text-fg-muted">
                    {op.oldLine ?? ""}
                  </td>
                  <td className="w-10 select-none border-r border-border px-2 text-right text-fg-muted">
                    {op.newLine ?? ""}
                  </td>
                  <td className="whitespace-pre px-2 py-0.5">
                    {op.type === "add" ? "+" : op.type === "remove" ? "-" : " "}
                    {op.text}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function classificationClass(classification: string): string {
  const c = classification.toLowerCase();
  if (c === "red") return "bg-red-100 text-red-700 dark:bg-red-950/50 dark:text-red-300";
  if (c === "green") return "bg-green-100 text-green-700 dark:bg-green-950/50 dark:text-green-300";
  return "bg-yellow-100 text-yellow-700 dark:bg-yellow-950/50 dark:text-yellow-300";
}

function FindingList({ title, findings }: { title: string; findings: PrFinding[] }) {
  if (findings.length === 0) return null;
  return (
    <div className="mt-3">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">{title}</h4>
      <ul className="mt-1 space-y-2">
        {findings.map((finding, idx) => (
          <li key={idx} className="rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg">
            <p className="font-mono text-xs text-fg-muted">
              {finding.file}
              {finding.line != null ? `:${finding.line}` : ""}
            </p>
            <p className="text-fg">{finding.issue}</p>
            {finding.suggestion && <p className="mt-1 text-fg-muted">Suggestion: {finding.suggestion}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function PrReview() {
  const [creds, setCreds] = useState<AdoCredentials>(() => loadSessionCredentials());
  const [prId, setPrId] = useState("");
  const [conventionsText, setConventionsText] = useState(() => loadConventions());
  const [reviewerNotes, setReviewerNotes] = useState("");

  const [loadingPr, setLoadingPr] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [pr, setPr] = useState<AdoPullRequest | null>(null);
  const [fileDiffs, setFileDiffs] = useState<FileDiff[]>([]);

  const [runningReview, setRunningReview] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [review, setReview] = useState<PrReviewResult | null>(null);

  useEffect(() => {
    saveSessionCredentials(creds);
  }, [creds]);

  useEffect(() => {
    try {
      localStorage.setItem(CONVENTIONS_KEY, conventionsText);
    } catch {
      // localStorage unavailable - conventions just won't persist across reloads
    }
  }, [conventionsText]);

  async function handleLoadPr(e: FormEvent) {
    e.preventDefault();
    if (!creds.org || !creds.project || !creds.repo || !creds.pat || !prId.trim()) return;
    setLoadingPr(true);
    setLoadError(null);
    setReview(null);
    setReviewError(null);
    try {
      const { pr: loadedPr, files } = await loadPrDiff(creds, prId.trim());
      setPr(loadedPr);
      setFileDiffs(files);
    } catch (err) {
      setPr(null);
      setFileDiffs([]);
      setLoadError(err instanceof Error ? err.message : "Failed to load pull request from Azure DevOps.");
    } finally {
      setLoadingPr(false);
    }
  }

  async function handleRunReview() {
    if (!pr) return;
    setRunningReview(true);
    setReviewError(null);
    try {
      const teamConventions = conventionsText
        .split("\n")
        .map((line) => line.trim())
        .filter((line) => line.length > 0);
      const combinedDiff = fileDiffs.map((f) => f.unifiedText).join("\n");
      const res = await analyzePrReview({
        pr_title: pr.title,
        diff: combinedDiff,
        pr_id: String(pr.pullRequestId),
        pr_description: pr.description ?? null,
        source_branch: pr.sourceRefName,
        target_branch: pr.targetRefName,
        team_conventions: teamConventions.length > 0 ? teamConventions : null,
        reviewer_notes: reviewerNotes.trim() || null,
      });
      setReview(res.data);
    } catch (err) {
      setReviewError(err instanceof Error ? err.message : "AI review failed.");
    } finally {
      setRunningReview(false);
    }
  }

  return (
    <Layout>
      <div className="mx-auto max-w-5xl p-8">
        <h1 className="text-2xl font-semibold text-fg">PR Review</h1>
        <p className="mt-1 text-sm text-fg-muted">
          AI-assisted Azure DevOps pull request review. Your PAT is used only in this browser tab to talk directly
          to Azure DevOps and is never sent to ShiruVox&apos;s backend.
        </p>

        <div className="mt-6 rounded-lg border border-border bg-surface p-4">
          <h2 className="text-sm font-semibold text-fg">Azure DevOps connection</h2>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <input
              value={creds.org}
              onChange={(e) => setCreds({ ...creds, org: e.target.value })}
              placeholder="Organization"
              className="rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
            />
            <input
              value={creds.project}
              onChange={(e) => setCreds({ ...creds, project: e.target.value })}
              placeholder="Project"
              className="rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
            />
            <input
              value={creds.repo}
              onChange={(e) => setCreds({ ...creds, repo: e.target.value })}
              placeholder="Repository"
              className="rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
            />
            <input
              value={creds.pat}
              onChange={(e) => setCreds({ ...creds, pat: e.target.value })}
              placeholder="Personal Access Token"
              type="password"
              className="rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
            />
          </div>

          <form onSubmit={handleLoadPr} className="mt-3 flex gap-2">
            <input
              value={prId}
              onChange={(e) => setPrId(e.target.value)}
              placeholder="PR number"
              className="flex-1 rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
            />
            <Button
              type="submit"
              variant="primary"
              disabled={loadingPr || !creds.org || !creds.project || !creds.repo || !creds.pat || !prId.trim()}
            >
              {loadingPr ? "Loading..." : "Load PR"}
            </Button>
          </form>
          {loadError && <p className="mt-3 rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg">{loadError}</p>}
        </div>

        <div className="mt-6 rounded-lg border border-border bg-surface p-4">
          <h2 className="text-sm font-semibold text-fg">Team conventions</h2>
          <p className="mt-1 text-xs text-fg-muted">One convention per line. Saved locally in this browser.</p>
          <textarea
            value={conventionsText}
            onChange={(e) => setConventionsText(e.target.value)}
            rows={3}
            className="mt-2 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
            placeholder="e.g. Always add a test for bug fixes."
          />
        </div>

        {pr && (
          <div className="mt-6">
            <div className="rounded-lg border border-border bg-surface p-4">
              <h2 className="text-lg font-semibold text-fg">
                #{pr.pullRequestId}: {pr.title}
              </h2>
              {pr.description && <p className="mt-1 text-sm text-fg-muted">{pr.description}</p>}
              <p className="mt-1 text-xs text-fg-muted">
                {pr.sourceRefName} &rarr; {pr.targetRefName}
              </p>

              <textarea
                value={reviewerNotes}
                onChange={(e) => setReviewerNotes(e.target.value)}
                rows={2}
                placeholder="Optional reviewer notes for the AI (not saved)"
                className="mt-3 w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
              />

              <Button
                variant="primary"
                onClick={handleRunReview}
                disabled={runningReview || fileDiffs.length === 0}
                className="mt-3"
              >
                {runningReview ? "Running AI review..." : "Run AI Review"}
              </Button>
              {/* TODO: posting the review (postComment) back to Azure DevOps as a PR
                  thread, and voting on the PR, are out of scope for this pass - see
                  revamp_shiruvox.md Phase 5. review.post_comment already contains a
                  ready-to-post markdown comment for whenever that's built. */}
              {reviewError && <p className="mt-3 rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg">{reviewError}</p>}
            </div>

            <div className="mt-4 space-y-3">
              <h3 className="text-sm font-semibold text-fg">Diff ({fileDiffs.length} file(s))</h3>
              {fileDiffs.map((file) => (
                <FileDiffView key={file.path} file={file} />
              ))}
            </div>
          </div>
        )}

        {review && (
          <div className="mt-6 rounded-lg border border-border bg-surface p-4">
            <div className="flex flex-wrap items-center gap-3">
              <span className={`rounded-full px-3 py-1 text-sm font-medium ${classificationClass(review.classification)}`}>
                {review.classification}
              </span>
              <span className="text-sm text-fg">Health score: {review.health_score}/100</span>
              <span className="text-sm text-fg">
                Effort: {review.effort_estimate.label} ({review.effort_estimate.minutes_range})
              </span>
              <span className="text-xs text-fg-muted">
                {review.provider}/{review.model}
                {/* TODO: cost tracking (token usage/budget), like the source app's
                    localStorage-persisted running total, is out of scope for this
                    pass - see revamp_shiruvox.md Phase 5. */}
              </span>
            </div>

            <p className="mt-3 text-sm text-fg">{review.summary}</p>
            {review.walkthrough && <p className="mt-2 text-sm text-fg-muted">{review.walkthrough}</p>}

            <FindingList title="Must fix" findings={review.must_fix} />
            <FindingList title="Should fix" findings={review.should_fix} />
            <FindingList title="Minor" findings={review.minor} />
            <FindingList title="Security" findings={review.security} />

            {review.blast_radius.affected_areas.length > 0 && (
              <div className="mt-3">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">Blast radius</h4>
                <p className="mt-1 text-sm text-fg">{review.blast_radius.affected_areas.join(", ")}</p>
                {review.blast_radius.risk_note && (
                  <p className="mt-1 text-sm text-fg-muted">{review.blast_radius.risk_note}</p>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </Layout>
  );
}
