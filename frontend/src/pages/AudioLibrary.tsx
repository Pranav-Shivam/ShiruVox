import { useCallback, useEffect, useRef, useState } from "react";

import { AudioPlayer } from "../components/AudioPlayer";
import { Layout } from "../components/Layout";
import { deleteAudio, fetchAudioStreamUrl, listAudio, uploadAudio, type AudioItem } from "../lib/audioApi";

// Ports the drag-drop upload zone from github.com/Pranav-Shivam/AudioPlayer's
// App.js, re-skinned with Tailwind. Keeps its own fixed-dark aesthetic
// (like AudioPlayer.tsx) rather than the neutral light/dark token system.

export function AudioLibrary() {
  const [tracks, setTracks] = useState<AudioItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [isDragOver, setIsDragOver] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [streamUrl, setStreamUrl] = useState<string | null>(null);
  const [streamError, setStreamError] = useState<string | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listAudio();
      setTracks(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audio tracks.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    return () => {
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    };
  }, []);

  const handleFiles = useCallback(
    async (fileList: FileList | null) => {
      if (!fileList || fileList.length === 0) return;
      const audioFiles = Array.from(fileList).filter((f) => f.type.startsWith("audio/"));
      if (audioFiles.length === 0) {
        setError("Please choose an audio file (MP3, WAV, FLAC, and similar are supported).");
        return;
      }
      setUploading(true);
      setError(null);
      try {
        for (const file of audioFiles) {
          await uploadAudio(file);
        }
        await refresh();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Upload failed.");
      } finally {
        setUploading(false);
      }
    },
    [refresh]
  );

  function handleDragOver(e: React.DragEvent) {
    e.preventDefault();
    setIsDragOver(true);
  }

  function handleDragLeave(e: React.DragEvent) {
    e.preventDefault();
    setIsDragOver(false);
  }

  function handleDrop(e: React.DragEvent) {
    e.preventDefault();
    setIsDragOver(false);
    handleFiles(e.dataTransfer.files);
  }

  const selectTrack = useCallback(async (track: AudioItem) => {
    setSelectedId(track.id);
    setStreamError(null);
    setStreamUrl(null);
    try {
      const url = await fetchAudioStreamUrl(track.id);
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = url;
      setStreamUrl(url);
    } catch (err) {
      setStreamError(err instanceof Error ? err.message : "Failed to load audio stream.");
    }
  }, []);

  async function handleDelete(track: AudioItem) {
    if (!window.confirm(`Delete "${track.filename}"? This cannot be undone.`)) return;
    setDeletingId(track.id);
    setError(null);
    try {
      await deleteAudio(track.id);
      if (selectedId === track.id) {
        setSelectedId(null);
        setStreamUrl(null);
        if (objectUrlRef.current) {
          URL.revokeObjectURL(objectUrlRef.current);
          objectUrlRef.current = null;
        }
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete track.");
    } finally {
      setDeletingId(null);
    }
  }

  const selectedTrack = tracks.find((t) => t.id === selectedId) ?? null;

  return (
    <Layout>
    <div className="h-full overflow-y-auto bg-gradient-to-br from-slate-950 to-slate-900 text-slate-100">
      <div className="mx-auto max-w-4xl px-4 py-10">
        <header className="text-center">
          <h1 className="bg-gradient-to-r from-indigo-400 to-purple-400 bg-clip-text text-4xl font-bold text-transparent">
            Audio Library
          </h1>
          <p className="mt-2 text-slate-400">Upload and play your audio files.</p>
        </header>

        {error && (
          <p className="mt-6 rounded-md border border-red-500/50 bg-red-500/10 px-3 py-2 text-sm text-red-400">
            {error}
          </p>
        )}

        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          data-testid="audio-dropzone"
          className={`mt-8 rounded-2xl border-2 border-dashed p-10 text-center transition ${
            isDragOver ? "border-indigo-400 bg-indigo-500/5" : "border-slate-700 bg-slate-800/60"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept="audio/*"
            multiple
            onChange={(e) => handleFiles(e.target.files)}
            id="audio-file-input"
            className="hidden"
          />
          <label htmlFor="audio-file-input" className="flex cursor-pointer flex-col items-center gap-3">
            <svg width="40" height="40" viewBox="0 0 24 24" fill="currentColor" className="text-indigo-400" aria-hidden="true">
              <path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z" />
            </svg>
            <span className="text-lg font-semibold text-slate-100">
              {uploading ? "Uploading..." : "Drop your audio files here"}
            </span>
            <span className="text-sm text-slate-400">or click to browse</span>
            <span className="mt-2 rounded-md bg-slate-700 px-3 py-1 text-xs text-slate-300">
              Supports MP3, WAV, FLAC, and more
            </span>
          </label>
        </div>

        <div className="mt-10">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
            Your tracks {tracks.length > 0 ? `(${tracks.length})` : ""}
          </h2>

          {loading ? (
            <p className="mt-3 text-sm text-slate-500">Loading...</p>
          ) : tracks.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">No tracks yet. Upload one to get started.</p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-800 overflow-hidden rounded-xl border border-slate-800">
              {tracks.map((track) => (
                <li
                  key={track.id}
                  className={`flex items-center justify-between px-4 py-3 ${
                    selectedId === track.id ? "bg-indigo-500/10" : "bg-slate-800/40"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => selectTrack(track)}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left"
                  >
                    <span className="truncate text-sm font-medium text-slate-100">{track.filename}</span>
                    <span
                      className={`flex-shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
                        track.status === "ready"
                          ? "bg-emerald-500/20 text-emerald-400"
                          : track.status === "failed"
                            ? "bg-red-500/20 text-red-400"
                            : "bg-amber-500/20 text-amber-400"
                      }`}
                    >
                      {track.status}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(track)}
                    disabled={deletingId === track.id}
                    className="ml-3 flex-shrink-0 rounded-md px-2 py-1.5 text-sm font-medium text-red-400 hover:bg-red-500/10 disabled:opacity-50"
                  >
                    {deletingId === track.id ? "Deleting..." : "Delete"}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {selectedTrack && (
          <div className="mt-8">
            {streamError ? (
              <p className="rounded-md border border-red-500/50 bg-red-500/10 px-3 py-2 text-sm text-red-400">
                {streamError}
              </p>
            ) : (
              <AudioPlayer trackUrl={streamUrl} trackTitle={selectedTrack.filename} />
            )}
          </div>
        )}
      </div>
    </div>
    </Layout>
  );
}
