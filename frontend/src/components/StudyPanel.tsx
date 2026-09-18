import { useEffect, useState } from "react";

import { getPageSummary, type PageSummary } from "../lib/api";

export function StudyPanel({ documentId, pageCount }: { documentId: string; pageCount: number | null }) {
  const [pageNumber, setPageNumber] = useState(1);
  const [cache, setCache] = useState<Record<number, PageSummary>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const summary = cache[pageNumber];
  const maxPage = pageCount && pageCount > 0 ? pageCount : null;

  useEffect(() => {
    if (cache[pageNumber]) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    getPageSummary(documentId, pageNumber)
      .then((res) => {
        if (cancelled) return;
        setCache((prev) => ({ ...prev, [pageNumber]: res.data }));
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load page summary.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [documentId, pageNumber]);

  function goToPage(next: number) {
    if (next < 1) return;
    if (maxPage && next > maxPage) return;
    setPageNumber(next);
  }

  const keyTerms = summary?.key_terms
    ? summary.key_terms
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean)
    : [];

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-ink">Study</h3>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => goToPage(pageNumber - 1)}
            disabled={pageNumber <= 1}
            className="rounded-md border border-line px-2 py-1 text-xs font-medium text-ink-dim hover:bg-surface-2 disabled:opacity-40"
          >
            Prev
          </button>
          <div className="flex items-center gap-1 text-xs text-ink-faint">
            <span>Page</span>
            <input
              type="number"
              min={1}
              max={maxPage ?? undefined}
              value={pageNumber}
              onChange={(e) => {
                const value = Number(e.target.value);
                if (Number.isFinite(value)) goToPage(Math.floor(value));
              }}
              className="w-14 rounded-md border border-line px-1.5 py-1 text-center text-xs focus:border-accent focus:outline-none"
            />
            {maxPage && <span>of {maxPage}</span>}
          </div>
          <button
            type="button"
            onClick={() => goToPage(pageNumber + 1)}
            disabled={maxPage != null && pageNumber >= maxPage}
            className="rounded-md border border-line px-2 py-1 text-xs font-medium text-ink-dim hover:bg-surface-2 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto">
        {loading && !summary && <p className="text-sm text-ink-faint">Generating explanation... this can take a few seconds on first view.</p>}
        {error && <p className="text-sm text-danger">{error}</p>}
        {!loading && !error && summary && (
          <div className="space-y-4">
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-faint">Explanation</h4>
              <p className="whitespace-pre-wrap text-sm text-ink">{summary.explanation}</p>
            </div>
            {keyTerms.length > 0 && (
              <div>
                <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-faint">Key Terms</h4>
                <div className="flex flex-wrap gap-1.5">
                  {keyTerms.map((term) => (
                    <span key={term} className="rounded-full bg-surface-2 px-2 py-0.5 text-xs text-ink-dim">
                      {term}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {!loading && !error && !summary && <p className="text-sm text-ink-faint">No summary available for this page.</p>}
      </div>
    </div>
  );
}
