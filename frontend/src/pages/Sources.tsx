import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Input } from "../components/ui/Input";
import {
  deleteDocument,
  deleteVideo,
  listDocuments,
  listVideos,
  refreshDocument,
  refreshVideo,
  submitVideo,
  uploadDocument,
  type DocumentItem,
  type VideoItem,
} from "../lib/api";

type SourceRow = {
  type: "document" | "video";
  id: string;
  title: string;
  status: string;
};

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function statusClass(status: string): string {
  if (status === "ready") return "bg-green-100 text-green-700 dark:bg-green-950/50 dark:text-green-300";
  if (status === "failed") return "bg-red-100 text-red-700 dark:bg-red-950/50 dark:text-red-300";
  return "bg-yellow-100 text-yellow-700 dark:bg-yellow-950/50 dark:text-yellow-300";
}

export function Sources() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [videoUrl, setVideoUrl] = useState("");
  const [submittingVideo, setSubmittingVideo] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [refreshingId, setRefreshingId] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      const [docsRes, videosRes] = await Promise.all([listDocuments(), listVideos()]);
      setDocuments(docsRes.data);
      setVideos(videosRes.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sources.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handleUpload(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await uploadDocument(file);
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleSubmitVideo(e: FormEvent) {
    e.preventDefault();
    if (!videoUrl.trim()) return;
    setSubmittingVideo(true);
    setError(null);
    try {
      await submitVideo(videoUrl.trim());
      setVideoUrl("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit video.");
    } finally {
      setSubmittingVideo(false);
    }
  }

  async function handleDelete(row: SourceRow) {
    if (!window.confirm(`Delete "${row.title}"? This cannot be undone.`)) return;
    setDeletingId(row.id);
    setError(null);
    try {
      if (row.type === "document") {
        await deleteDocument(row.id);
      } else {
        await deleteVideo(row.id);
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete source.");
    } finally {
      setDeletingId(null);
    }
  }

  async function handleRefresh(row: SourceRow) {
    setRefreshingId(row.id);
    setError(null);
    try {
      if (row.type === "document") {
        await refreshDocument(row.id);
      } else {
        await refreshVideo(row.id);
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to refresh source.");
    } finally {
      setRefreshingId(null);
    }
  }

  const rows: SourceRow[] = [
    ...documents.map((d) => ({ type: "document" as const, id: d.id, title: d.title, status: d.status })),
    ...videos.map((v) => ({ type: "video" as const, id: v.id, title: v.title ?? v.url, status: v.status })),
  ];

  return (
    <Layout>
      <div className="mx-auto max-w-4xl p-8">
        <h1 className="text-2xl font-semibold text-fg">Sources</h1>
        <p className="mt-1 text-sm text-fg-muted">Upload a PDF or submit a YouTube URL to start chatting with it.</p>

        {error && <p className="mt-4 rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg">{error}</p>}

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Card className="p-4">
            <form onSubmit={handleUpload}>
              <h2 className="text-sm font-semibold text-fg">Upload a PDF</h2>

              <label
                htmlFor="pdf-upload"
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  const dropped = e.dataTransfer.files?.[0];
                  if (dropped) setFile(dropped);
                }}
                className={`mt-3 flex cursor-pointer flex-col items-center gap-1.5 rounded-lg border-2 border-dashed px-4 py-6 text-center transition ${
                  dragActive
                    ? "border-accent bg-accent/5"
                    : "border-border hover:border-accent/50 hover:bg-surface-raised"
                }`}
              >
                <input
                  id="pdf-upload"
                  ref={fileInputRef}
                  type="file"
                  accept="application/pdf"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                  className="sr-only"
                />
                <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6 text-fg-muted">
                  <path
                    d="M12 16V4m0 0L7 9m5-5 5 5M5 16v2a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-2"
                    stroke="currentColor"
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
                <p className="text-sm text-fg">
                  <span className="font-medium text-accent">Browse</span> or drop a PDF here
                </p>
              </label>

              {file && (
                <div className="mt-3 flex items-center gap-3 rounded-md border border-border bg-surface-raised px-3 py-2">
                  <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5 flex-shrink-0 text-fg-muted">
                    <path
                      d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      strokeLinejoin="round"
                    />
                    <path d="M14 3v5h5" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
                  </svg>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-fg">{file.name}</p>
                    <p className="text-xs text-fg-muted">{formatFileSize(file.size)}</p>
                  </div>
                  {!uploading && (
                    <button
                      type="button"
                      aria-label="Remove file"
                      onClick={() => {
                        setFile(null);
                        if (fileInputRef.current) fileInputRef.current.value = "";
                      }}
                      className="flex-shrink-0 rounded p-1 text-fg-muted hover:bg-surface hover:text-fg"
                    >
                      <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4">
                        <path
                          d="M6 6l12 12M18 6 6 18"
                          stroke="currentColor"
                          strokeWidth="1.5"
                          strokeLinecap="round"
                        />
                      </svg>
                    </button>
                  )}
                </div>
              )}

              {uploading && (
                <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-surface-raised">
                  <div className="h-full w-2/5 animate-pulse rounded-full bg-accent" />
                </div>
              )}

              <Button type="submit" variant="primary" size="sm" disabled={!file || uploading} className="mt-3 w-full">
                {uploading ? "Uploading..." : "Upload"}
              </Button>
            </form>
          </Card>

          <Card className="p-4">
            <form onSubmit={handleSubmitVideo}>
              <h2 className="text-sm font-semibold text-fg">Submit a YouTube URL</h2>
              <Input
                type="url"
                placeholder="https://www.youtube.com/watch?v=..."
                value={videoUrl}
                onChange={(e) => setVideoUrl(e.target.value)}
                className="mt-3 w-full"
              />
              <Button type="submit" variant="primary" size="sm" disabled={!videoUrl.trim() || submittingVideo} className="mt-3">
                {submittingVideo ? "Submitting..." : "Submit"}
              </Button>
            </form>
          </Card>
        </div>

        <div className="mt-8">
          <h2 className="text-sm font-semibold text-fg">Your sources</h2>
          {loading ? (
            <p className="mt-2 text-sm text-fg-muted">Loading...</p>
          ) : rows.length === 0 ? (
            <p className="mt-2 text-sm text-fg-muted">No sources yet.</p>
          ) : (
            <Card className="mt-3 overflow-hidden">
              <ul className="divide-y divide-border">
                {rows.map((row) => (
                  <li key={`${row.type}-${row.id}`} className="flex items-center px-4 py-3 hover:bg-surface-raised">
                    <Link to={`/sources/${row.type}/${row.id}`} className="flex min-w-0 flex-1 items-center justify-between">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-fg">{row.title}</p>
                        <p className="text-xs uppercase tracking-wide text-fg-muted">{row.type}</p>
                      </div>
                      <span className={`ml-3 flex-shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${statusClass(row.status)}`}>
                        {row.status}
                      </span>
                    </Link>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleRefresh(row)}
                      disabled={refreshingId === row.id || deletingId === row.id}
                      className="ml-3 flex-shrink-0"
                    >
                      {refreshingId === row.id ? "Refreshing..." : "Refresh"}
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => handleDelete(row)}
                      disabled={deletingId === row.id || refreshingId === row.id}
                      className="ml-3 flex-shrink-0"
                    >
                      {deletingId === row.id ? "Deleting..." : "Delete"}
                    </Button>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </Layout>
  );
}
