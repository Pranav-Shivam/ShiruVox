import { useEffect, useRef, useState } from "react";

import { cleanDictationText } from "../lib/dictationApi";

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  readonly length: number;
  isFinal: boolean;
  [index: number]: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionResultListLike {
  readonly length: number;
  [index: number]: SpeechRecognitionResultLike;
}

interface SpeechRecognitionResultEventLike extends Event {
  resultIndex: number;
  results: SpeechRecognitionResultListLike;
}

interface SpeechRecognitionErrorEventLike extends Event {
  error: string;
}

interface SpeechRecognitionLike extends EventTarget {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  start: () => void;
  stop: () => void;
  onresult: ((event: SpeechRecognitionResultEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

declare global {
  interface Window {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  }
}

function getSpeechRecognitionConstructor(): SpeechRecognitionConstructor | null {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;
}

export type DictationButtonProps = {
  /** Called with the cleaned-up transcript once dictation stops and the LLM cleanup call resolves. */
  onInsertText: (text: string) => void;
  /** Optional LLM provider/model override — matches the same params the rest of the app exposes. */
  provider?: string;
  model?: string;
};

/**
 * Mic button that dictates directly into a note. All speech-to-text happens
 * in the browser via the Web Speech API — no audio is ever sent to the
 * backend. Only the raw transcript is sent, to be cleaned up (grammar,
 * punctuation, filler words) by the configured LLM provider.
 */
export function DictationButton({ onInsertText, provider, model }: DictationButtonProps) {
  const [supported] = useState(() => getSpeechRecognitionConstructor() !== null);
  const [isListening, setIsListening] = useState(false);
  const [isCleaning, setIsCleaning] = useState(false);
  const [interimText, setInterimText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const finalTranscriptRef = useRef("");

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
    };
  }, []);

  async function submitTranscript(transcript: string) {
    setIsCleaning(true);
    setError(null);
    try {
      const res = await cleanDictationText(transcript, { provider, model });
      onInsertText(res.data.cleaned_text);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clean transcript.");
    } finally {
      setIsCleaning(false);
    }
  }

  function startListening() {
    const RecognitionCtor = getSpeechRecognitionConstructor();
    if (!RecognitionCtor) return;

    setError(null);
    finalTranscriptRef.current = "";
    setInterimText("");

    const recognition = new RecognitionCtor();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = "en-US";

    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        const transcriptPiece = result[0]?.transcript ?? "";
        if (result.isFinal) {
          finalTranscriptRef.current += `${transcriptPiece} `;
        } else {
          interim += transcriptPiece;
        }
      }
      setInterimText(interim);
    };

    recognition.onerror = (event) => {
      setError(event.error || "Speech recognition error.");
      setIsListening(false);
    };

    recognition.onend = () => {
      setIsListening(false);
      setInterimText("");
      const transcript = finalTranscriptRef.current.trim();
      if (transcript) {
        void submitTranscript(transcript);
      }
    };

    recognitionRef.current = recognition;
    recognition.start();
    setIsListening(true);
  }

  function stopListening() {
    recognitionRef.current?.stop();
  }

  if (!supported) {
    return (
      <button
        type="button"
        disabled
        title="Dictation isn't supported in this browser."
        className="cursor-not-allowed rounded-md border border-border px-2 py-1 text-xs font-medium text-fg-muted opacity-50"
      >
        Mic unavailable
      </button>
    );
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        onClick={isListening ? stopListening : startListening}
        disabled={isCleaning}
        aria-pressed={isListening}
        title={isListening ? "Stop dictation" : "Start dictation"}
        className={`rounded-md border px-2 py-1 text-xs font-medium transition ${
          isListening
            ? "border-danger-fg/30 bg-danger-bg text-danger-fg"
            : "border-border text-fg-muted hover:bg-surface-raised hover:text-fg"
        }`}
      >
        {isCleaning ? "Cleaning..." : isListening ? "Stop dictating" : "Dictate"}
      </button>
      {isListening && interimText && (
        <span className="max-w-[220px] truncate text-xs italic text-fg-muted">{interimText}</span>
      )}
      {error && <span className="max-w-[220px] text-xs text-danger-fg">{error}</span>}
    </div>
  );
}
