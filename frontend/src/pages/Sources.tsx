import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { Layout } from "../components/Layout";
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

export function Sources() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [videos, setVideos] = useState<VideoItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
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
        <h1 className="text-2xl font-semibold text-gray-900">Sources</h1>
        <p className="mt-1 text-sm text-gray-500">Upload a PDF or submit a YouTube URL to start chatting with it.</p>

        {error && <p className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <form onSubmit={handleUpload} className="rounded-lg border border-gray-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-gray-800">Upload a PDF</h2>
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="mt-3 w-full text-sm"
            />
            <button
              type="submit"
              disabled={!file || uploading}
              className="mt-3 rounded-md bg-gray-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
            >
              {uploading ? "Uploading..." : "Upload"}
            </button>
          </form>

          <form onSubmit={handleSubmitVideo} className="rounded-lg border border-gray-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-gray-800">Submit a YouTube URL</h2>
            <input
              type="url"
              placeholder="https://www.youtube.com/watch?v=..."
              value={videoUrl}
              onChange={(e) => setVideoUrl(e.target.value)}
              className="mt-3 w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-gray-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={!videoUrl.trim() || submittingVideo}
              className="mt-3 rounded-md bg-gray-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-gray-700 disabled:opacity-50"
            >
              {submittingVideo ? "Submitting..." : "Submit"}
            </button>
          </form>
        </div>

        <div className="mt-8">
          <h2 className="text-sm font-semibold text-gray-800">Your sources</h2>
          {loading ? (
            <p className="mt-2 text-sm text-gray-500">Loading...</p>
          ) : rows.length === 0 ? (
            <p className="mt-2 text-sm text-gray-500">No sources yet.</p>
          ) : (
            <ul className="mt-3 divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
              {rows.map((row) => (
                <li key={`${row.type}-${row.id}`} className="flex items-center px-4 py-3 hover:bg-gray-50">
                  <Link to={`/sources/${row.type}/${row.id}`} className="flex min-w-0 flex-1 items-center justify-between">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-gray-900">{row.title}</p>
                      <p className="text-xs uppercase tracking-wide text-gray-400">{row.type}</p>
                    </div>
                    <span
                      className={`ml-3 flex-shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
                        row.status === "ready"
                          ? "bg-green-100 text-green-700"
                          : row.status === "failed"
                            ? "bg-red-100 text-red-700"
                            : "bg-yellow-100 text-yellow-700"
                      }`}
                    >
                      {row.status}
                    </span>
                  </Link>
                  <button
                    type="button"
                    onClick={() => handleRefresh(row)}
                    disabled={refreshingId === row.id || deletingId === row.id}
                    className="ml-3 flex-shrink-0 rounded-md px-2 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-50"
                  >
                    {refreshingId === row.id ? "Refreshing..." : "Refresh"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(row)}
                    disabled={deletingId === row.id || refreshingId === row.id}
                    className="ml-3 flex-shrink-0 rounded-md px-2 py-1.5 text-sm font-medium text-red-600 hover:bg-red-50 disabled:opacity-50"
                  >
                    {deletingId === row.id ? "Deleting..." : "Delete"}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Layout>
  );
}
