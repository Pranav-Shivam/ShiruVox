import { useEffect, useState } from "react";

import { getPageImageUrl, getPageSummary, type PageSummary } from "../lib/api";
import { exportMarkdownAsPdf } from "../lib/exportPdf";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { CopyButton } from "./ui/CopyButton";
import { Input } from "./ui/Input";
import { MarkdownMessage } from "./ui/MarkdownMessage";
import { MarkdownWithDiagrams } from "./ui/MarkdownWithDiagrams";

export function StudyPanel({ documentId, pageCount }: { documentId: string; pageCount: number | null }) {
  const [pageNumber, setPageNumber] = useState(1);
  const [cache, setCache] = useState<Record<number, PageSummary>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [imageError, setImageError] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);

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

  useEffect(() => {
    let cancelled = false;
    let objectUrl: string | null = null;
    setImageUrl(null);
    setImageError(false);
    getPageImageUrl(documentId, pageNumber)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        objectUrl = url;
        setImageUrl(url);
      })
      .catch(() => {
        if (!cancelled) setImageError(true);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentId, pageNumber]);

  function goToPage(next: number) {
    if (next < 1) return;
    if (maxPage && next > maxPage) return;
    setPageNumber(next);
  }

  async function handleExportPdf() {
    if (!summary) return;
    setPdfError(null);
    const parts: string[] = [];
    if (summary.explained_simple) parts.push(`## Explained Simply\n\n${summary.explained_simple}`);
    if (summary.extracted_info) parts.push(`## Extracted Info\n\n${summary.extracted_info}`);
    try {
      await exportMarkdownAsPdf(parts.join("\n\n"), `Study - Page ${pageNumber}`);
    } catch (err) {
      setPdfError(err instanceof Error ? err.message : "PDF export failed.");
    }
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
        <h3 className="text-sm font-semibold text-fg">Study</h3>
        <div className="flex items-center gap-2">
          <Button size="sm" onClick={() => goToPage(pageNumber - 1)} disabled={pageNumber <= 1}>
            Prev
          </Button>
          <div className="flex items-center gap-1 text-xs text-fg-muted">
            <span>Page</span>
            <Input
              type="number"
              min={1}
              max={maxPage ?? undefined}
              value={pageNumber}
              onChange={(e) => {
                const value = Number(e.target.value);
                if (Number.isFinite(value)) goToPage(Math.floor(value));
              }}
              className="w-14 px-1.5 py-1 text-center text-xs"
            />
            {maxPage && <span>of {maxPage}</span>}
          </div>
          <Button size="sm" onClick={() => goToPage(pageNumber + 1)} disabled={maxPage != null && pageNumber >= maxPage}>
            Next
          </Button>
          <Button
            size="sm"
            onClick={handleExportPdf}
            disabled={!summary || (!summary.explained_simple && !summary.extracted_info)}
          >
            Export as PDF
          </Button>
        </div>
      </div>
      {pdfError && <p className="mb-2 text-xs text-danger-fg">{pdfError}</p>}

      <div className="flex flex-1 gap-4 overflow-hidden">
        <div className="w-1/2 overflow-y-auto">
          {loading && !summary && <p className="text-sm text-fg-muted">Loading study notes...</p>}
          {error && <p className="text-sm text-danger-fg">{error}</p>}
          {!loading && !error && summary && (
            <div className="space-y-4">
              {summary.explained_simple && (
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">Explained Simply</h4>
                    <CopyButton text={summary.explained_simple} />
                  </div>
                  <MarkdownMessage content={summary.explained_simple} />
                </div>
              )}
              {summary.extracted_info && (
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">Extracted Info</h4>
                    <CopyButton text={summary.extracted_info} />
                  </div>
                  <MarkdownWithDiagrams content={summary.extracted_info} />
                </div>
              )}
              {keyTerms.length > 0 && (
                <div>
                  <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">Key Terms</h4>
                  <div className="flex flex-wrap gap-1.5">
                    {keyTerms.map((term) => (
                      <Badge key={term}>{term}</Badge>
                    ))}
                  </div>
                </div>
              )}
              {!summary.explained_simple && !summary.extracted_info && (
                <p className="text-sm text-fg-muted">No study notes available for this page yet.</p>
              )}
            </div>
          )}
          {!loading && !error && !summary && <p className="text-sm text-fg-muted">No summary available for this page.</p>}
        </div>
        <div className="flex w-1/2 items-start justify-center overflow-y-auto">
          {imageError && <p className="text-sm text-fg-muted">Page image unavailable.</p>}
          {!imageError && imageUrl && (
            <img src={imageUrl} alt={`Page ${pageNumber}`} className="max-w-full rounded border border-border" />
          )}
          {!imageError && !imageUrl && <p className="text-sm text-fg-muted">Loading page image...</p>}
        </div>
      </div>
    </div>
  );
}
