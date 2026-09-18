import { afterEach, describe, expect, it, vi } from "vitest";

import { base64ToInt16 } from "./pcmUtils";

// Warm the module cache before any test stubs `URL`: Vite's SSR module
// runner resolves a module's URL via the real `URL` constructor on its
// first-ever dynamic import in this worker, so importing it once here
// (before any global stub is in place) avoids a spurious
// "URL is not a constructor" failure on the first `it` block below.
await import("./micRecorder");

class FakePort {
  onmessage: ((event: { data: Float32Array }) => void) | null = null;
  postMessage = vi.fn();
}

class FakeAudioWorkletNode {
  port = new FakePort();
  connect = vi.fn();
  disconnect = vi.fn();
}

class FakeGainNode {
  gain = { value: 1 };
  connect = vi.fn();
}

class FakeAudioContext {
  sampleRate = 48000;
  destination = {};
  audioWorklet = { addModule: vi.fn().mockResolvedValue(undefined) };
  createMediaStreamSource = vi.fn(() => ({ connect: vi.fn() }));
  createGain = vi.fn(() => new FakeGainNode());
  close = vi.fn();
}

describe("MicRecorder", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("captures worklet frames and returns them as base64 PCM16 on stop", async () => {
    vi.stubGlobal("AudioContext", FakeAudioContext);
    vi.stubGlobal("AudioWorkletNode", FakeAudioWorkletNode);
    vi.stubGlobal("URL", { ...URL, createObjectURL: vi.fn(() => "blob:fake") });

    const fakeTrack = { stop: vi.fn() };
    const fakeStream = { getTracks: () => [fakeTrack] } as unknown as MediaStream;
    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: { getUserMedia: vi.fn().mockResolvedValue(fakeStream) },
    });

    const { MicRecorder } = await import("./micRecorder");
    const recorder = new MicRecorder();
    await recorder.start();

    const node = (recorder as unknown as { node: FakeAudioWorkletNode }).node;
    node.port.onmessage?.({ data: new Float32Array([0, 0.5, -0.5]) });
    node.port.onmessage?.({ data: new Float32Array([1, -1]) });

    const base64 = recorder.stop();
    const int16 = base64ToInt16(base64);

    expect(int16.length).toBeGreaterThan(0);
    expect(fakeTrack.stop).toHaveBeenCalledTimes(1);
  });

  it("surfaces getUserMedia rejection to the caller", async () => {
    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new Error("denied")) },
    });

    const { MicRecorder } = await import("./micRecorder");
    const recorder = new MicRecorder();
    await expect(recorder.start()).rejects.toThrow("denied");
  });
});
