import { afterEach, describe, expect, it, vi } from "vitest";

import { int16ToBase64 } from "./pcmUtils";

class FakeAudioBuffer {
  duration: number;
  copyToChannel = vi.fn();
  constructor(length: number, sampleRate: number) {
    this.duration = length / sampleRate;
  }
}

class FakeBufferSource {
  buffer: FakeAudioBuffer | null = null;
  connect = vi.fn();
  start = vi.fn();
  stop = vi.fn();
}

class FakeAudioContext {
  currentTime = 0;
  destination = {};
  createBuffer = vi.fn((_channels: number, length: number, sampleRate: number) => new FakeAudioBuffer(length, sampleRate));
  createBufferSource = vi.fn(() => new FakeBufferSource());
}

describe("PcmPlayer", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("schedules chunks back-to-back with no overlap", async () => {
    vi.stubGlobal("AudioContext", FakeAudioContext);
    const { PcmPlayer } = await import("./pcmPlayer");
    const player = new PcmPlayer();
    const base64 = int16ToBase64(new Int16Array([0, 16384, -16384]));

    player.enqueue(base64, 16000);
    player.enqueue(base64, 16000);

    const ctx = (player as unknown as { audioContext: FakeAudioContext }).audioContext;
    const sources = ctx.createBufferSource.mock.results.map((r) => r.value as FakeBufferSource);
    expect(sources).toHaveLength(2);
    expect(sources[0].start).toHaveBeenCalledWith(0);
    expect(sources[1].start).toHaveBeenCalledWith(3 / 16000);
  });

  it("stop() stops every scheduled source and clears the queue", async () => {
    vi.stubGlobal("AudioContext", FakeAudioContext);
    const { PcmPlayer } = await import("./pcmPlayer");
    const player = new PcmPlayer();
    const base64 = int16ToBase64(new Int16Array([0, 0]));
    player.enqueue(base64, 16000);

    const ctx = (player as unknown as { audioContext: FakeAudioContext }).audioContext;
    const source = ctx.createBufferSource.mock.results[0].value as FakeBufferSource;

    player.stop();

    expect(source.stop).toHaveBeenCalledTimes(1);
  });
});
