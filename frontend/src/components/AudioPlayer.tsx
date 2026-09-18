import { memo, useCallback, useEffect, useRef, useState } from "react";

// Dark purple/indigo playback-only audio player, ported from
// github.com/Pranav-Shivam/AudioPlayer (WorldClassAudioPlayer + its
// PlayPauseButton / ProgressBar / VolumeControl / PlaybackSpeedControl),
// collapsed into one file and re-skinned with Tailwind utility classes to
// match this project's styling convention (no separate CSS file).

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2] as const;

function formatTime(seconds: number): string {
  if (Number.isNaN(seconds) || !Number.isFinite(seconds) || seconds < 0) return "--:--";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);
  if (hours > 0) {
    return `${hours}:${minutes.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}`;
  }
  return `${minutes}:${secs.toString().padStart(2, "0")}`;
}

type AudioPlayerProps = {
  trackUrl: string | null;
  trackTitle?: string;
};

export const AudioPlayer = memo(function AudioPlayer({ trackUrl, trackTitle = "Unknown Track" }: AudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.75);
  const [previousVolume, setPreviousVolume] = useState(0.75);
  const [speed, setSpeed] = useState(1);
  const [speedMenuOpen, setSpeedMenuOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [hasError, setHasError] = useState(false);
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;

    const handleLoadStart = () => {
      setIsLoading(true);
      setHasError(false);
      setIsReady(false);
    };
    const handleCanPlay = () => {
      setIsLoading(false);
      setIsReady(true);
      setHasError(false);
    };
    const handlePlay = () => setIsPlaying(true);
    const handlePause = () => setIsPlaying(false);
    const handleTimeUpdate = () => setCurrentTime(audio.currentTime);
    const handleLoadedMetadata = () => {
      setDuration(audio.duration);
      setIsReady(true);
    };
    const handleError = () => {
      setIsPlaying(false);
      setIsLoading(false);
      setHasError(true);
      setIsReady(false);
    };
    const handleEnded = () => {
      setIsPlaying(false);
      setCurrentTime(0);
    };

    audio.addEventListener("loadstart", handleLoadStart);
    audio.addEventListener("canplay", handleCanPlay);
    audio.addEventListener("play", handlePlay);
    audio.addEventListener("pause", handlePause);
    audio.addEventListener("timeupdate", handleTimeUpdate);
    audio.addEventListener("loadedmetadata", handleLoadedMetadata);
    audio.addEventListener("error", handleError);
    audio.addEventListener("ended", handleEnded);

    return () => {
      audio.removeEventListener("loadstart", handleLoadStart);
      audio.removeEventListener("canplay", handleCanPlay);
      audio.removeEventListener("play", handlePlay);
      audio.removeEventListener("pause", handlePause);
      audio.removeEventListener("timeupdate", handleTimeUpdate);
      audio.removeEventListener("loadedmetadata", handleLoadedMetadata);
      audio.removeEventListener("error", handleError);
      audio.removeEventListener("ended", handleEnded);
    };
  }, []);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !trackUrl) return;
    audio.src = trackUrl;
    audio.load();
    setIsPlaying(false);
    setCurrentTime(0);
    setDuration(0);
    setIsLoading(true);
    setHasError(false);
    setIsReady(false);
  }, [trackUrl]);

  const togglePlayPause = useCallback(() => {
    const audio = audioRef.current;
    if (!audio || !isReady || hasError) return;
    if (isPlaying) {
      audio.pause();
    } else {
      audio.play().catch(() => setHasError(true));
    }
  }, [isPlaying, isReady, hasError]);

  const seek = useCallback(
    (time: number) => {
      const audio = audioRef.current;
      if (audio && !Number.isNaN(time) && time >= 0 && time <= duration && isReady) {
        audio.currentTime = time;
        setCurrentTime(time);
      }
    },
    [duration, isReady]
  );

  const changeVolume = useCallback((newVolume: number) => {
    const audio = audioRef.current;
    if (audio && newVolume >= 0 && newVolume <= 1) {
      audio.volume = newVolume;
      setVolume(newVolume);
    }
  }, []);

  const toggleMute = useCallback(() => {
    if (volume > 0) {
      setPreviousVolume(volume);
      changeVolume(0);
    } else {
      changeVolume(previousVolume || 0.75);
    }
  }, [volume, previousVolume, changeVolume]);

  const changeSpeed = useCallback(
    (newSpeed: number) => {
      const audio = audioRef.current;
      if (audio && newSpeed > 0 && isReady) {
        audio.playbackRate = newSpeed;
      }
      setSpeed(newSpeed);
      setSpeedMenuOpen(false);
    },
    [isReady]
  );

  const disabled = !isReady || hasError;
  const progressPct = duration > 0 ? (currentTime / duration) * 100 : 0;

  return (
    <div
      className="relative overflow-hidden rounded-2xl border border-slate-700 bg-slate-800 p-6 shadow-lg"
      role="region"
      aria-label="Audio Player"
      aria-live="polite"
    >
      <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-indigo-500 to-purple-500" />

      <div className="flex items-center gap-4 border-b border-slate-700 pb-4">
        <div className="flex h-16 w-16 flex-shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-purple-500 text-2xl text-white">
          <span aria-hidden="true">&#9835;</span>
        </div>
        <h3 className="truncate text-lg font-semibold text-slate-50" title={trackTitle}>
          {trackTitle}
        </h3>
      </div>

      {/* Progress bar */}
      <div className="mt-5 flex items-center gap-3 text-sm font-medium text-slate-300">
        <span className="min-w-[3rem] text-center font-mono" aria-label="Current time">
          {formatTime(currentTime)}
        </span>
        <div className="relative flex-1">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-700">
            <div
              className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-purple-500"
              style={{ width: `${progressPct}%` }}
            />
          </div>
          <input
            type="range"
            min={0}
            max={duration || 0}
            step={0.1}
            value={currentTime}
            onChange={(e) => seek(parseFloat(e.target.value))}
            disabled={disabled}
            aria-label="Audio progress"
            aria-valuemin={0}
            aria-valuemax={duration || 0}
            aria-valuenow={currentTime}
            aria-valuetext={`${formatTime(currentTime)} of ${formatTime(duration)}`}
            className="absolute inset-0 w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
          />
        </div>
        <span className="min-w-[3rem] text-center font-mono" aria-label="Total duration">
          {formatTime(duration)}
        </span>
      </div>

      <div className="mt-5 flex items-center justify-between gap-4 border-t border-slate-700 pt-4">
        {/* Volume */}
        <div className="flex min-w-[9rem] items-center gap-2">
          <button
            type="button"
            onClick={toggleMute}
            disabled={disabled}
            aria-label={volume === 0 ? "Unmute audio" : "Mute audio"}
            className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full text-slate-300 transition hover:bg-slate-700 hover:text-indigo-400 disabled:opacity-50"
          >
            {volume === 0 ? "\u{1F507}" : volume < 0.5 ? "\u{1F509}" : "\u{1F50A}"}
          </button>
          <input
            type="range"
            min={0}
            max={1}
            step={0.01}
            value={volume}
            onChange={(e) => changeVolume(parseFloat(e.target.value))}
            disabled={disabled}
            aria-label={`Volume: ${Math.round(volume * 100)}%`}
            className="h-1.5 flex-1 cursor-pointer accent-indigo-500 disabled:cursor-not-allowed"
          />
          <span className="w-9 text-right text-xs font-semibold text-slate-400">{Math.round(volume * 100)}%</span>
        </div>

        {/* Play/pause */}
        <button
          type="button"
          onClick={togglePlayPause}
          disabled={disabled || isLoading}
          aria-label={isPlaying ? "Pause audio" : "Play audio"}
          className="flex h-14 w-14 flex-shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-purple-500 text-white shadow-md transition hover:scale-105 disabled:opacity-50"
        >
          {isLoading ? (
            <span className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent" />
          ) : isPlaying ? (
            <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z" />
            </svg>
          ) : (
            <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M8 5v14l11-7z" />
            </svg>
          )}
        </button>

        {/* Speed */}
        <div className="relative min-w-[5rem]">
          <button
            type="button"
            onClick={() => !disabled && setSpeedMenuOpen((v) => !v)}
            disabled={disabled}
            aria-haspopup="listbox"
            aria-expanded={speedMenuOpen}
            aria-label={`Playback speed: ${speed}x`}
            className="flex w-full items-center justify-between gap-1 rounded-md border border-slate-600 bg-slate-700 px-3 py-1.5 text-sm font-medium text-slate-100 transition hover:border-indigo-400 disabled:opacity-50"
          >
            <span>{speed}x</span>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M7 10l5 5 5-5z" />
            </svg>
          </button>
          {speedMenuOpen && (
            <div
              role="listbox"
              aria-label="Playback speed options"
              className="absolute bottom-full right-0 z-10 mb-1 w-24 overflow-hidden rounded-md border border-slate-600 bg-slate-800 shadow-lg"
            >
              {SPEEDS.map((s) => (
                <button
                  key={s}
                  type="button"
                  role="option"
                  aria-selected={s === speed}
                  onClick={() => changeSpeed(s)}
                  className={`block w-full px-3 py-1.5 text-left text-sm ${
                    s === speed ? "bg-indigo-500 text-white" : "text-slate-200 hover:bg-slate-700"
                  }`}
                >
                  {s}x
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {hasError && (
        <p role="alert" className="mt-4 rounded-md border border-red-500/50 bg-red-500/10 px-3 py-2 text-sm text-red-400">
          Unable to play audio file. Please try another file.
        </p>
      )}

      <audio ref={audioRef} preload="auto" className="hidden" />
    </div>
  );
});
