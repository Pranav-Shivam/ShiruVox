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
        <h3 className="text-sm font-semibold text-gray-800">Study</h3>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => goToPage(pageNumber - 1)}
            disabled={pageNumber <= 1}
            className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-40"
          >
            Prev
          </button>
          <div className="flex items-center gap-1 text-xs text-gray-500">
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
              className="w-14 rounded-md border border-gray-300 px-1.5 py-1 text-center text-xs focus:border-gray-500 focus:outline-none"
            />
            {maxPage && <span>of {maxPage}</span>}
          </div>
          <button
            type="button"
            onClick={() => goToPage(pageNumber + 1)}
            disabled={maxPage != null && pageNumber >= maxPage}
            className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto">
        {loading && !summary && <p className="text-sm text-gray-500">Generating explanation... this can take a few seconds on first view.</p>}
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!loading && !error && summary && (
          <div className="space-y-4">
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-gray-400">Explanation</h4>
              <p className="whitespace-pre-wrap text-sm text-gray-800">{summary.explanation}</p>
            </div>
            {keyTerms.length > 0 && (
              <div>
                <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-gray-400">Key Terms</h4>
                <div className="flex flex-wrap gap-1.5">
                  {keyTerms.map((term) => (
                    <span key={term} className="rounded-full bg-gray-100 px-2 py-0.5 text-xs text-gray-600">
                      {term}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {!loading && !error && !summary && <p className="text-sm text-gray-500">No summary available for this page.</p>}
      </div>
    </div>
  );
}
