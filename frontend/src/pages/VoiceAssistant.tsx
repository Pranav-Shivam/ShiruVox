import { useEffect, useRef, useState } from "react";
import { Mic, Square } from "lucide-react";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";
import { CopyButton } from "../components/ui/CopyButton";
import { MarkdownMessage } from "../components/ui/MarkdownMessage";
import { TOKEN_KEY } from "../lib/api";
import { MicRecorder } from "../lib/audio/micRecorder";
import { PcmPlayer } from "../lib/audio/pcmPlayer";
import { buildVoiceSocketUrl, VoiceSocket, type VoiceServerMessage } from "../lib/voiceSocket";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

type Turn = { id: string; role: "user" | "assistant"; content: string };
type MicState = "idle" | "recording" | "speaking";

export function VoiceAssistant() {
  const [micState, setMicState] = useState<MicState>("idle");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [disconnected, setDisconnected] = useState(false);

  const socketRef = useRef<VoiceSocket | null>(null);
  const recorderRef = useRef(new MicRecorder());
  const playerRef = useRef(new PcmPlayer());
  const assistantTurnIdRef = useRef<string | null>(null);

  useEffect(() => {
    function handleServerMessage(msg: VoiceServerMessage) {
      if (msg.type === "transcript") {
        setTurns((prev) => [...prev, { id: `user-${Date.now()}`, role: "user", content: msg.text }]);
      } else if (msg.type === "thinking") {
        const id = `assistant-${Date.now()}`;
        assistantTurnIdRef.current = id;
        setTurns((prev) => [...prev, { id, role: "assistant", content: "" }]);
        setMicState("speaking");
      } else if (msg.type === "token") {
        const id = assistantTurnIdRef.current;
        if (!id) return;
        setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, content: t.content + msg.token } : t)));
      } else if (msg.type === "audio") {
        playerRef.current.enqueue(msg.pcm16, msg.sample_rate);
      } else if (msg.type === "tts_finished") {
        assistantTurnIdRef.current = null;
        setMicState("idle");
      }
    }

    const token = localStorage.getItem(TOKEN_KEY) ?? "";
    const socket = new VoiceSocket(buildVoiceSocketUrl(API_BASE_URL, token));
    socket.onMessage(handleServerMessage);
    socket.onClose(() => setDisconnected(true));
    socket.connect();
    socketRef.current = socket;

    return () => socket.close();
  }, []);

  async function handleMicClick() {
    setError(null);

    if (micState === "speaking") {
      playerRef.current.stop();
      socketRef.current?.send({ type: "barge_in" });
    }

    if (micState === "recording") {
      const pcm16 = recorderRef.current.stop();
      socketRef.current?.send({ type: "audio", pcm16 });
      setMicState("idle");
      return;
    }

    try {
      await recorderRef.current.start();
      setMicState("recording");
    } catch {
      setError("Microphone access was denied.");
    }
  }

  const micLabel =
    micState === "recording" ? "Stop recording" : micState === "speaking" ? "Interrupt and talk" : "Start talking";

  return (
    <Layout>
      <div className="flex h-full flex-col items-center gap-4 overflow-y-auto p-6">
        <h1 className="text-lg font-semibold text-fg">Voice Assistant</h1>

        <Button
          variant={micState === "recording" ? "danger" : "primary"}
          onClick={handleMicClick}
          aria-pressed={micState === "recording"}
        >
          <span className="flex items-center gap-1.5">
            {micState === "recording" ? <Square size={14} aria-hidden="true" /> : <Mic size={14} aria-hidden="true" />}
            {micLabel}
          </span>
        </Button>

        {error && <p className="text-sm text-danger-fg">{error}</p>}
        {disconnected && <p className="text-sm text-danger-fg">Disconnected from the voice assistant.</p>}

        <div className="w-full max-w-2xl flex-1 space-y-3 overflow-y-auto">
          {turns.map((turn) => (
            <div key={turn.id} className={`flex ${turn.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[80%] rounded-lg border px-3 py-2 text-sm ${
                  turn.role === "user" ? "border-accent bg-accent text-accent-fg" : "border-border bg-surface text-fg"
                }`}
              >
                {turn.role === "assistant" ? (
                  <MarkdownMessage content={turn.content || "..."} />
                ) : (
                  <p className="whitespace-pre-wrap">{turn.content}</p>
                )}
                {turn.content && <CopyButton text={turn.content} className="mt-1" />}
              </div>
            </div>
          ))}
        </div>
      </div>
    </Layout>
  );
}
