import { base64ToInt16, int16ToFloat32 } from "./pcmUtils";

/** Queues TTS chunks (one per orchestrator TTS_CHUNK event, roughly one per
 * sentence) on a single AudioContext so they play back-to-back without
 * overlapping or cutting each other off. */
export class PcmPlayer {
  private audioContext: AudioContext | null = null;
  private queue: AudioBufferSourceNode[] = [];
  private nextStartTime = 0;

  private getContext(): AudioContext {
    if (!this.audioContext) {
      this.audioContext = new AudioContext();
      this.nextStartTime = this.audioContext.currentTime;
    }
    return this.audioContext;
  }

  enqueue(base64Pcm16: string, sampleRate: number): void {
    const ctx = this.getContext();
    const float32 = int16ToFloat32(base64ToInt16(base64Pcm16));

    const buffer = ctx.createBuffer(1, float32.length, sampleRate);
    // int16ToFloat32 always allocates a plain ArrayBuffer-backed Float32Array
    // (`new Float32Array(length)`), but its signature returns the bare
    // `Float32Array` type, which TS 6's DOM lib widens to
    // `Float32Array<ArrayBufferLike>` — narrower than what
    // AudioBuffer.copyToChannel's `Float32Array<ArrayBuffer>` parameter
    // accepts. The cast reflects the actual runtime type.
    buffer.copyToChannel(float32 as Float32Array<ArrayBuffer>, 0);

    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);

    const startAt = Math.max(this.nextStartTime, ctx.currentTime);
    source.start(startAt);
    this.nextStartTime = startAt + buffer.duration;
    this.queue.push(source);
  }

  /** Stops everything still queued/playing — called on barge-in. */
  stop(): void {
    for (const source of this.queue) {
      try {
        source.stop();
      } catch {
        // already finished playing on its own
      }
    }
    this.queue = [];
    if (this.audioContext) {
      this.nextStartTime = this.audioContext.currentTime;
    }
  }
}
