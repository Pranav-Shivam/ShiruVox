import { useEffect, useState } from "react";

import { getVideoBlocks, type VideoBlock } from "../lib/api";
import { exportMarkdownAsPdf } from "../lib/exportPdf";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { CopyButton } from "./ui/CopyButton";
import { Input } from "./ui/Input";
import { MarkdownMessage } from "./ui/MarkdownMessage";

function formatTimestamp(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hrs = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hrs > 0) {
    return `${hrs}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

export function ExplanationPanel({ videoId }: { videoId: string }) {
  const [blocks, setBlocks] = useState<VideoBlock[]>([]);
  const [blockIndex, setBlockIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pdfError, setPdfError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setBlockIndex(0);
    getVideoBlocks(videoId)
      .then((res) => {
        if (!cancelled) setBlocks(res.data.blocks);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load explanation.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [videoId]);

  const block = blocks[blockIndex];
  const blockCount = blocks.length;

  function goToBlock(next: number) {
    if (next < 0 || next >= blockCount) return;
    setBlockIndex(next);
  }

  async function handleExportPdf() {
    if (!block) return;
    setPdfError(null);
    try {
      await exportMarkdownAsPdf(block.explanation, `Explanation - Block ${blockIndex + 1}`);
    } catch (err) {
      setPdfError(err instanceof Error ? err.message : "PDF export failed.");
    }
  }

  const keyTerms = block?.key_terms
    ? block.key_terms
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean)
    : [];

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-fg">Explanation</h3>
        {blockCount > 0 && (
          <div className="flex items-center gap-2">
            <Button size="sm" onClick={() => goToBlock(blockIndex - 1)} disabled={blockIndex <= 0}>
              Prev
            </Button>
            <div className="flex items-center gap-1 text-xs text-fg-muted">
              <span>Block</span>
              <Input
                type="number"
                min={1}
                max={blockCount}
                value={blockIndex + 1}
                onChange={(e) => {
                  const value = Number(e.target.value);
                  if (Number.isFinite(value)) goToBlock(Math.floor(value) - 1);
                }}
                className="w-14 px-1.5 py-1 text-center text-xs"
              />
              <span>of {blockCount}</span>
            </div>
            <Button size="sm" onClick={() => goToBlock(blockIndex + 1)} disabled={blockIndex >= blockCount - 1}>
              Next
            </Button>
            <Button size="sm" onClick={handleExportPdf} disabled={!block}>
              Export as PDF
            </Button>
          </div>
        )}
      </div>
      {pdfError && <p className="mb-2 text-xs text-danger-fg">{pdfError}</p>}

      <div className="flex-1 overflow-y-auto">
        {loading && (
          <p className="text-sm text-fg-muted">
            Generating explanation... on first view this covers the entire video, split into blocks, and
            may take anywhere from a few seconds to a couple of minutes for longer videos since it can
            require several AI calls over the full transcript.
          </p>
        )}
        {error && <p className="text-sm text-danger-fg">{error}</p>}
        {!loading && !error && block && (
          <div className="space-y-4">
            {block.start_seconds !== null && (
              <p className="text-xs text-fg-muted">
                {formatTimestamp(block.start_seconds)}
                {block.end_seconds !== null ? ` - ${formatTimestamp(block.end_seconds)}` : ""}
              </p>
            )}
            <div>
              <div className="mb-1 flex items-center justify-between">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-fg-muted">Explanation</h4>
                <CopyButton text={block.explanation} />
              </div>
              <MarkdownMessage content={block.explanation} />
            </div>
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
          </div>
        )}
        {!loading && !error && !block && <p className="text-sm text-fg-muted">No explanation available for this video yet.</p>}
      </div>
    </div>
  );
}
