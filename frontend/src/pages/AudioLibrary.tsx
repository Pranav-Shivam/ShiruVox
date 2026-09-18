import { useCallback, useEffect, useRef, useState } from "react";

import { AudioPlayer } from "../components/AudioPlayer";
import { Layout } from "../components/Layout";
import { deleteAudio, fetchAudioStreamUrl, listAudio, uploadAudio, type AudioItem } from "../lib/audioApi";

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
      <div className="mx-auto max-w-4xl p-8">
        <h1 className="text-2xl font-semibold text-ink">Audio Library</h1>
        <p className="mt-1 text-sm text-ink-faint">Upload and play your audio files.</p>

        {error && <p className="mt-4 rounded-md bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}

        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          data-testid="audio-dropzone"
          className={`mt-6 rounded-lg border-2 border-dashed p-10 text-center transition-colors ${
            isDragOver ? "border-accent bg-accent-soft" : "border-line bg-surface"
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
            <svg width="32" height="32" viewBox="0 0 24 24" fill="currentColor" className="text-accent" aria-hidden="true">
              <path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z" />
            </svg>
            <span className="text-sm font-semibold text-ink">
              {uploading ? "Uploading..." : "Drop your audio files here"}
            </span>
            <span className="text-sm text-ink-faint">or click to browse</span>
            <span className="mt-1 rounded-md bg-surface-2 px-3 py-1 text-xs text-ink-dim">
              Supports MP3, WAV, FLAC, and more
            </span>
          </label>
        </div>

        <div className="mt-8">
          <h2 className="text-sm font-semibold text-ink-dim">
            Your tracks {tracks.length > 0 ? `(${tracks.length})` : ""}
          </h2>

          {loading ? (
            <p className="mt-2 text-sm text-ink-faint">Loading...</p>
          ) : tracks.length === 0 ? (
            <p className="mt-2 text-sm text-ink-faint">No tracks yet. Upload one to get started.</p>
          ) : (
            <ul className="mt-3 divide-y divide-line rounded-lg border border-line bg-surface">
              {tracks.map((track) => (
                <li
                  key={track.id}
                  className={`flex items-center px-4 py-3 transition-colors ${
                    selectedId === track.id ? "bg-accent-soft" : "hover:bg-surface-2"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => selectTrack(track)}
                    className="flex min-w-0 flex-1 items-center justify-between text-left"
                  >
                    <p className="truncate text-sm font-medium text-ink">{track.filename}</p>
                    <span
                      className={`ml-3 flex-shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${
                        track.status === "ready"
                          ? "bg-success-soft text-success"
                          : track.status === "failed"
                            ? "bg-danger-soft text-danger"
                            : "bg-warn-soft text-warn"
                      }`}
                    >
                      {track.status}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(track)}
                    disabled={deletingId === track.id}
                    className="ml-3 flex-shrink-0 rounded-md px-2 py-1.5 text-sm font-medium text-danger transition-colors hover:bg-danger-soft disabled:opacity-50"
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
              <p className="rounded-md bg-danger-soft px-3 py-2 text-sm text-danger">{streamError}</p>
            ) : (
              <AudioPlayer trackUrl={streamUrl} trackTitle={selectedTrack.filename} />
            )}
          </div>
        )}
      </div>
    </Layout>
  );
}
