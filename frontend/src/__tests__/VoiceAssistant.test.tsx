import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/ToastContext";
import { LlmSessionProvider } from "../llm/LlmSessionContext";
import { ThemeProvider } from "../theme/ThemeContext";

const mockStart = vi.fn().mockResolvedValue(undefined);
const mockStop = vi.fn().mockReturnValue("ZmFrZQ==");
const mockEnqueue = vi.fn();
const mockPlayerStop = vi.fn();
const mockSend = vi.fn();
const mockConnect = vi.fn();
const mockClose = vi.fn();
let capturedOnMessage: ((msg: unknown) => void) | null = null;

// vitest 5's mock functions require the implementation to use `function` or
// `class` (not an arrow function) to be constructible with `new` — the
// component below does `new MicRecorder()` / `new PcmPlayer()` / `new
// VoiceSocket()`, so each mock implementation here uses `function` instead
// of an arrow, keeping the exact same shape/return value the brief specifies.
vi.mock("../lib/audio/micRecorder", () => ({
  MicRecorder: vi.fn().mockImplementation(function () {
    return { start: mockStart, stop: mockStop };
  }),
}));

vi.mock("../lib/audio/pcmPlayer", () => ({
  PcmPlayer: vi.fn().mockImplementation(function () {
    return { enqueue: mockEnqueue, stop: mockPlayerStop };
  }),
}));

let capturedOnClose: (() => void) | null = null;

vi.mock("../lib/voiceSocket", () => ({
  buildVoiceSocketUrl: vi.fn(() => "ws://fake/stream"),
  VoiceSocket: vi.fn().mockImplementation(function () {
    return {
      onMessage: (handler: (msg: unknown) => void) => {
        capturedOnMessage = handler;
      },
      onClose: (handler: () => void) => {
        capturedOnClose = handler;
      },
      connect: mockConnect,
      send: mockSend,
      close: mockClose,
    };
  }),
}));

import { VoiceAssistant } from "../pages/VoiceAssistant";

function renderPage() {
  return render(
    <MemoryRouter>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <LlmSessionProvider>
              <VoiceAssistant />
            </LlmSessionProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

describe("VoiceAssistant", () => {
  beforeEach(() => {
    localStorage.setItem("shiruvox_token", "fake-jwt");
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
    capturedOnMessage = null;
    capturedOnClose = null;
    localStorage.clear();
  });

  it("connects the voice socket on mount", () => {
    renderPage();
    expect(mockConnect).toHaveBeenCalledTimes(1);
  });

  it("starts recording on mic click, then sends the captured audio on the next click", async () => {
    renderPage();

    fireEvent.click(screen.getByRole("button", { name: /start talking/i }));
    await waitFor(() => expect(mockStart).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: /stop recording/i }));
    await waitFor(() => expect(mockSend).toHaveBeenCalledWith({ type: "audio", pcm16: "ZmFrZQ==" }));
  });

  it("renders a user bubble on transcript and streams tokens into an assistant bubble", () => {
    renderPage();

    // Each call updates React state outside of a fireEvent/user-event flow,
    // so it must be wrapped in act() for React 19 to flush the DOM update
    // synchronously before the following assertion runs.
    act(() => capturedOnMessage?.({ type: "transcript", text: "hello there" }));
    expect(screen.getByText("hello there")).toBeInTheDocument();

    act(() => {
      capturedOnMessage?.({ type: "thinking" });
      capturedOnMessage?.({ type: "token", token: "Hi" });
      capturedOnMessage?.({ type: "token", token: " back" });
    });

    expect(screen.getByText("Hi back")).toBeInTheDocument();
  });

  it("enqueues incoming audio chunks to the pcm player", () => {
    renderPage();
    act(() => capturedOnMessage?.({ type: "audio", sample_rate: 24000, pcm16: "ZmFrZQ==" }));
    expect(mockEnqueue).toHaveBeenCalledWith("ZmFrZQ==", 24000);
  });

  it("shows a disconnected notice if the socket closes unexpectedly", () => {
    renderPage();
    act(() => capturedOnClose?.());
    expect(screen.getByText(/disconnected/i)).toBeInTheDocument();
  });
});
