import { describe, expect, it } from "vitest";

import { base64ToInt16, downsampleTo16kMono, floatTo16BitPCM, int16ToBase64, int16ToFloat32 } from "./pcmUtils";

describe("floatTo16BitPCM", () => {
  it("clamps to [-1, 1] and scales to the Int16 range", () => {
    const result = floatTo16BitPCM(new Float32Array([1, -1, 0, 0.5, -2, 2]));
    expect(Array.from(result)).toEqual([32767, -32768, 0, 16383, -32768, 32767]);
  });
});

describe("int16ToBase64 / base64ToInt16", () => {
  it("round-trips exactly", () => {
    const original = new Int16Array([0, 32767, -32768, 1234, -1234]);
    const base64 = int16ToBase64(original);
    expect(base64ToInt16(base64)).toEqual(original);
  });
});

describe("int16ToFloat32", () => {
  it("scales back into roughly [-1, 1]", () => {
    const result = int16ToFloat32(new Int16Array([32767, -32768, 0]));
    expect(result[0]).toBeCloseTo(1, 3);
    expect(result[1]).toBeCloseTo(-1, 3);
    expect(result[2]).toBeCloseTo(0, 3);
  });
});

describe("downsampleTo16kMono", () => {
  it("averages groups of samples down to the target rate", () => {
    const input = new Float32Array([0, 1, 2, 3, 4, 5]); // 48kHz -> 16kHz, ratio 3
    const result = downsampleTo16kMono(input, 48000);
    expect(Array.from(result)).toEqual([1, 4]);
  });

  it("returns the input unchanged when already at 16kHz", () => {
    const input = new Float32Array([0.1, 0.2, 0.3]);
    expect(downsampleTo16kMono(input, 16000)).toBe(input);
  });

  it("throws if the input rate is below the 16kHz target", () => {
    expect(() => downsampleTo16kMono(new Float32Array([0]), 8000)).toThrow();
  });
});
