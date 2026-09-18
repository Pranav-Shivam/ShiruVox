import { afterEach, describe, expect, it, vi } from "vitest";

import { buildVoiceSocketUrl, VoiceSocket } from "./voiceSocket";

describe("buildVoiceSocketUrl", () => {
  it("converts http(s) to ws(s), appends the stream path and token", () => {
    expect(buildVoiceSocketUrl("http://localhost:8000/api/v1", "abc123")).toBe(
      "ws://localhost:8000/api/v1/voice/stream?token=abc123"
    );
    expect(buildVoiceSocketUrl("https://api.example.com/api/v1", "a b")).toBe(
      "wss://api.example.com/api/v1/voice/stream?token=a%20b"
    );
  });
});

class FakeWebSocket {
  static instances: FakeWebSocket[] = [];
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  send = vi.fn();
  close = vi.fn();
  url: string;
  // Not a parameter-property (`constructor(public url: string)`) because
  // this repo's tsconfig sets `erasableSyntaxOnly: true`, which TypeScript
  // 6's `tsc -b` rejects that shorthand under.
  constructor(url: string) {
    this.url = url;
    FakeWebSocket.instances.push(this);
  }
}

describe("VoiceSocket", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    FakeWebSocket.instances = [];
  });

  it("opens a WebSocket to the given URL on connect()", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    socket.connect();
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(FakeWebSocket.instances[0].url).toBe("ws://fake/stream");
  });

  it("parses incoming JSON frames and forwards them to the message handler", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    const handler = vi.fn();
    socket.onMessage(handler);
    socket.connect();

    FakeWebSocket.instances[0].onmessage?.({ data: JSON.stringify({ type: "transcript", text: "hi" }) });

    expect(handler).toHaveBeenCalledWith({ type: "transcript", text: "hi" });
  });

  it("send() JSON-encodes the message onto the underlying socket", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    socket.connect();
    socket.send({ type: "barge_in" });
    expect(FakeWebSocket.instances[0].send).toHaveBeenCalledWith(JSON.stringify({ type: "barge_in" }));
  });

  it("close() closes the underlying socket", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    socket.connect();
    socket.close();
    expect(FakeWebSocket.instances[0].close).toHaveBeenCalledTimes(1);
  });

  it("forwards the underlying socket's close event to the close handler", () => {
    vi.stubGlobal("WebSocket", FakeWebSocket);
    const socket = new VoiceSocket("ws://fake/stream");
    const onClose = vi.fn();
    socket.onClose(onClose);
    socket.connect();

    FakeWebSocket.instances[0].onclose?.();

    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
