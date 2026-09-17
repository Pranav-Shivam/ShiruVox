import { useEffect, useState } from "react";

import { getVideoBlocks, type VideoBlock } from "../lib/api";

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

  const keyTerms = block?.key_terms
    ? block.key_terms
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean)
    : [];

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-800">Explanation</h3>
        {blockCount > 0 && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => goToBlock(blockIndex - 1)}
              disabled={blockIndex <= 0}
              className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-40"
            >
              Prev
            </button>
            <div className="flex items-center gap-1 text-xs text-gray-500">
              <span>Block</span>
              <input
                type="number"
                min={1}
                max={blockCount}
                value={blockIndex + 1}
                onChange={(e) => {
                  const value = Number(e.target.value);
                  if (Number.isFinite(value)) goToBlock(Math.floor(value) - 1);
                }}
                className="w-14 rounded-md border border-gray-300 px-1.5 py-1 text-center text-xs focus:border-gray-500 focus:outline-none"
              />
              <span>of {blockCount}</span>
            </div>
            <button
              type="button"
              onClick={() => goToBlock(blockIndex + 1)}
              disabled={blockIndex >= blockCount - 1}
              className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto">
        {loading && (
          <p className="text-sm text-gray-500">
            Generating explanation... on first view this covers the entire video, split into blocks, and
            may take anywhere from a few seconds to a couple of minutes for longer videos since it can
            require several AI calls over the full transcript.
          </p>
        )}
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!loading && !error && block && (
          <div className="space-y-4">
            {block.start_seconds !== null && (
              <p className="text-xs text-gray-400">
                {formatTimestamp(block.start_seconds)}
                {block.end_seconds !== null ? ` - ${formatTimestamp(block.end_seconds)}` : ""}
              </p>
            )}
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-gray-400">Explanation</h4>
              <p className="whitespace-pre-wrap text-sm text-gray-800">{block.explanation}</p>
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
        {!loading && !error && !block && (
          <p className="text-sm text-gray-500">No explanation available for this video yet.</p>
        )}
      </div>
    </div>
  );
}
