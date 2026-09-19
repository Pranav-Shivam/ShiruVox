import { useEffect, useRef, useState, type FormEvent } from "react";
import { Send } from "lucide-react";

import {
  exportConversation,
  getMessages,
  listConversations,
  streamChatMessage,
  streamDualLearner,
  type Citation,
  type MessageItem,
} from "../lib/api";
import { exportMarkdownAsPdf } from "../lib/exportPdf";
import { useLlmSession } from "../llm/LlmSessionContext";
import { PERSONAS, personaById } from "../lib/personas";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";
import { MarkdownMessage } from "./ui/MarkdownMessage";
import { Select } from "./ui/Select";

function CitationChips({ citations }: { citations: Citation[] }) {
  if (!citations || citations.length === 0) return null;
  return (
    <div className="mt-1 flex flex-wrap gap-1">
      {citations.map((c) => (
        <Badge key={c.chunk_id}>
          {c.page_number != null
            ? `p. ${c.page_number}`
            : c.timestamp_seconds != null
              ? `${Math.floor(c.timestamp_seconds / 60)}:${String(Math.floor(c.timestamp_seconds % 60)).padStart(2, "0")}`
              : "source"}
        </Badge>
      ))}
    </div>
  );
}

function MessageBubble({ message }: { message: MessageItem }) {
  const persona = personaById(message.persona_id);
  const isUser = message.role === "user";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[80%] rounded-lg border px-3 py-2 text-sm ${
          isUser ? "border-accent bg-accent text-accent-fg" : persona ? persona.colorClass : "border-border bg-surface text-fg"
        }`}
      >
        {!isUser && (
          <p className="mb-0.5 text-[11px] font-semibold uppercase tracking-wide opacity-70">
            {persona ? persona.name : "Assistant"}
          </p>
        )}
        <MarkdownMessage content={message.content} className={isUser ? "prose-invert" : ""} />
        {message.status === "failed" && <p className="mt-1 text-[11px] text-danger-fg">Failed to generate.</p>}
        <CitationChips citations={message.citations} />
      </div>
    </div>
  );
}

export function ChatPanel({ sourceType, sourceId }: { sourceType: string; sourceId: string }) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const { provider: sessionProvider } = useLlmSession();

  const [dualMode, setDualMode] = useState(false);
  const [personaId, setPersonaId] = useState<string>("");
  // NOTE: the session's X-LLM-Provider header (set via the sidebar switcher)
  // always wins server-side regardless of what this dropdown is changed to
  // (see api/v1/chat/routes.py's _resolve_provider precedence) -- this local
  // state only controls what the dropdown displays and what's sent as the
  // per-message fallback when no session provider is set.
  const [provider, setProvider] = useState<string>(sessionProvider ?? "openai");
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  const [streamingSingle, setStreamingSingle] = useState<string | null>(null);
  const [streamingDual, setStreamingDual] = useState<Record<string, string>>({});

  const scrollRef = useRef<HTMLDivElement | null>(null);

  async function loadConversation() {
    setLoadingHistory(true);
    try {
      const convRes = await listConversations();
      const match = convRes.data.find((c) => c.source_type === sourceType && c.source_id === sourceId);
      if (match) {
        setConversationId(match.id);
        const msgsRes = await getMessages(match.id, 1, 100);
        setMessages(msgsRes.data.items);
      } else {
        setConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation.");
    } finally {
      setLoadingHistory(false);
    }
  }

  useEffect(() => {
    loadConversation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceType, sourceId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages, streamingSingle, streamingDual]);

  async function handleSendSingle(e: FormEvent) {
    e.preventDefault();
    const content = input.trim();
    if (!content || sending) return;

    setError(null);
    setSending(true);
    setInput("");
    setStreamingSingle("");
    setMessages((prev) => [
      ...prev,
      { id: `local-${Date.now()}`, role: "user", persona_id: null, content, citations: [], status: "ready" },
    ]);

    try {
      await streamChatMessage(sourceType, sourceId, { content, persona_id: personaId || null, provider }, (chunk) => {
        setStreamingSingle((prev) => (prev ?? "") + chunk);
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Message failed to send.");
    } finally {
      setStreamingSingle(null);
      setSending(false);
      await loadConversation();
    }
  }

  async function handleSendDual(e: FormEvent) {
    e.preventDefault();
    if (sending) return;

    setError(null);
    setSending(true);
    const userMessage = input.trim();
    setInput("");
    setStreamingDual({});
    if (userMessage) {
      setMessages((prev) => [
        ...prev,
        { id: `local-${Date.now()}`, role: "user", persona_id: null, content: userMessage, citations: [], status: "ready" },
      ]);
    }

    try {
      await streamDualLearner(sourceType, sourceId, { user_message: userMessage || null, provider }, (frame) => {
        setStreamingDual((prev) => ({ ...prev, [frame.persona]: (prev[frame.persona] ?? "") + frame.delta }));
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dual-learner turn failed.");
    } finally {
      setStreamingDual({});
      setSending(false);
      await loadConversation();
    }
  }

  async function handleExport() {
    if (!conversationId) return;
    try {
      const markdown = await exportConversation(conversationId);
      const blob = new Blob([markdown], { type: "text/markdown" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `conversation-${conversationId}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  }

  async function handleExportPdf() {
    if (!conversationId) return;
    try {
      const markdown = await exportConversation(conversationId);
      await exportMarkdownAsPdf(markdown, `Conversation ${conversationId}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PDF export failed.");
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-border px-4 py-2">
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-sm text-fg-muted">
            <input type="checkbox" checked={dualMode} onChange={(e) => setDualMode(e.target.checked)} />
            Dual-learner mode
          </label>
          {!dualMode && (
            <Select value={personaId} onChange={(e) => setPersonaId(e.target.value)}>
              <option value="">Default tutor</option>
              {PERSONAS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.level})
                </option>
              ))}
            </Select>
          )}
          <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="gemini">Gemini</option>
            <option value="ollama">Ollama</option>
          </Select>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" onClick={handleExport} disabled={!conversationId}>
            Export Markdown
          </Button>
          <Button size="sm" onClick={handleExportPdf} disabled={!conversationId}>
            Export as PDF
          </Button>
        </div>
      </div>

      <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-3">
        {loadingHistory ? (
          <p className="text-sm text-fg-muted">Loading conversation...</p>
        ) : messages.length === 0 && !streamingSingle && Object.keys(streamingDual).length === 0 ? (
          <p className="text-sm text-fg-muted">No messages yet. Say hello.</p>
        ) : null}

        {messages.map((m) => (
          <MessageBubble key={m.id} message={m} />
        ))}

        {streamingSingle !== null && (
          <MessageBubble
            message={{
              id: "streaming-single",
              role: "assistant",
              persona_id: personaId || null,
              content: streamingSingle || "...",
              citations: [],
              status: "ready",
            }}
          />
        )}

        {Object.entries(streamingDual).map(([pid, text]) => (
          <MessageBubble
            key={`streaming-${pid}`}
            message={{ id: `streaming-${pid}`, role: "assistant", persona_id: pid, content: text, citations: [], status: "ready" }}
          />
        ))}
      </div>

      {error && <p className="border-t border-danger-fg/20 bg-danger-bg px-4 py-2 text-sm text-danger-fg">{error}</p>}

      <form onSubmit={dualMode ? handleSendDual : handleSendSingle} className="flex gap-2 border-t border-border p-3">
        <Input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={dualMode ? "Message both personas (optional)..." : "Ask a question..."}
          className="flex-1"
        />
        <Button type="submit" variant="primary" disabled={sending || (!dualMode && !input.trim())}>
          <span className="flex items-center gap-1.5">
            <Send size={14} aria-hidden="true" />
            {sending ? "Sending..." : "Send"}
          </span>
        </Button>
      </form>
    </div>
  );
}
