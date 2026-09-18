import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DictationButton } from "../components/DictationButton";

type ResultEntry = { transcript: string; isFinal: boolean };
type MockResult = { 0: { transcript: string }; isFinal: boolean; length: number };
type MockResultEvent = { resultIndex: number; results: MockResult[] };

function makeResultEvent(entries: ResultEntry[], resultIndex = 0): MockResultEvent {
  const results = entries.map((entry) => {
    const result = [{ transcript: entry.transcript }] as unknown as MockResult;
    result.isFinal = entry.isFinal;
    return result;
  });
  return { resultIndex, results };
}

class MockSpeechRecognition {
  continuous = false;
  interimResults = false;
  lang = "";
  onresult: ((event: MockResultEvent) => void) | null = null;
  onerror: ((event: { error: string }) => void) | null = null;
  onend: (() => void) | null = null;
  start = vi.fn();
  stop = vi.fn(() => {
    this.onend?.();
  });
}

let lastInstance: MockSpeechRecognition | null = null;

describe("DictationButton", () => {
  const originalSpeechRecognition = window.SpeechRecognition;

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    window.SpeechRecognition = originalSpeechRecognition;
    lastInstance = null;
  });

  it("shows a disabled button when the Web Speech API isn't supported", () => {
    window.SpeechRecognition = undefined;

    render(<DictationButton onInsertText={vi.fn()} />);

    expect(screen.getByText(/mic unavailable/i)).toBeDisabled();
  });

  it("starts listening, sends the final transcript for cleanup, and inserts the result", async () => {
    window.SpeechRecognition = vi.fn(function (this: unknown) {
      lastInstance = new MockSpeechRecognition();
      return lastInstance;
    }) as unknown as typeof window.SpeechRecognition;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          success: true,
          message: "Transcript cleaned.",
          data: { cleaned_text: "Hello world." },
        }),
      })
    );

    const onInsertText = vi.fn();
    render(<DictationButton onInsertText={onInsertText} />);

    fireEvent.click(screen.getByRole("button", { name: /^dictate$/i }));

    expect(lastInstance).not.toBeNull();
    expect(lastInstance!.start).toHaveBeenCalledTimes(1);

    lastInstance!.onresult?.(makeResultEvent([{ transcript: "um hello world", isFinal: true }]));

    fireEvent.click(screen.getByRole("button", { name: /stop dictating/i }));

    await waitFor(() => expect(onInsertText).toHaveBeenCalledWith("Hello world."));
  });

  it("surfaces an error message when the cleanup request fails", async () => {
    window.SpeechRecognition = vi.fn(function (this: unknown) {
      lastInstance = new MockSpeechRecognition();
      return lastInstance;
    }) as unknown as typeof window.SpeechRecognition;

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 400,
        json: async () => ({ detail: "Unknown LLM provider: bogus" }),
      })
    );

    render(<DictationButton onInsertText={vi.fn()} />);

    fireEvent.click(screen.getByRole("button", { name: /^dictate$/i }));
    lastInstance!.onresult?.(makeResultEvent([{ transcript: "test", isFinal: true }]));
    fireEvent.click(screen.getByRole("button", { name: /stop dictating/i }));

    await waitFor(() => expect(screen.getByText(/unknown llm provider/i)).toBeInTheDocument());
  });
});
