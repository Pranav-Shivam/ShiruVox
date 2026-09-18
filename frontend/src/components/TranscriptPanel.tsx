import { useEffect, useState } from "react";

import { getVideoTranscript, type TranscriptChunkItem } from "../lib/api";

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

export function TranscriptPanel({ videoId }: { videoId: string }) {
  const [chunks, setChunks] = useState<TranscriptChunkItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(false);
    getVideoTranscript(videoId)
      .then((res) => {
        if (!cancelled) setChunks(res.data.chunks);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [videoId]);

  if (loading) {
    return <p className="p-4 text-sm text-ink-faint">Loading transcript...</p>;
  }

  if (error) {
    return <p className="p-4 text-sm text-ink-faint">Couldn't load the transcript.</p>;
  }

  if (chunks.length === 0) {
    return <p className="p-4 text-sm text-ink-faint">No transcript is available for this video yet.</p>;
  }

  return (
    <div className="h-full overflow-y-auto p-4">
      <h3 className="mb-2 text-sm font-semibold text-ink">Transcript</h3>
      <div className="space-y-3">
        {chunks.map((chunk) => (
          <div key={chunk.position} className="flex gap-3 text-sm">
            <span className="w-14 shrink-0 font-mono text-xs text-ink-faint">
              {chunk.timestamp_seconds !== null ? formatTimestamp(chunk.timestamp_seconds) : "--:--"}
            </span>
            <p className="text-ink-dim">{chunk.text}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
