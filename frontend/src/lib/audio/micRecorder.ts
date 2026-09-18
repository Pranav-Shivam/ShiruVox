import { downsampleTo16kMono, floatTo16BitPCM, int16ToBase64 } from "./pcmUtils";

/** Runs in the AudioWorkletGlobalScope, not this module's scope — loaded
 * into the AudioContext via a Blob URL so no separate static asset/public
 * file is needed. Posts each raw render-quantum (input is whatever the mic's
 * native sample rate is; downsampling to 16kHz happens on the main thread in
 * stop(), after all frames are collected). */
const WORKLET_SOURCE = `
class PCMCaptureProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) this.port.postMessage(channel.slice());
    return true;
  }
}
registerProcessor("pcm-capture-processor", PCMCaptureProcessor);
`;

export class MicRecorder {
  private audioContext: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private chunks: Float32Array[] = [];

  async start(): Promise<void> {
    this.chunks = [];
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });

    this.audioContext = new AudioContext();
    const blobUrl = URL.createObjectURL(new Blob([WORKLET_SOURCE], { type: "application/javascript" }));
    await this.audioContext.audioWorklet.addModule(blobUrl);

    const source = this.audioContext.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.audioContext, "pcm-capture-processor");
    this.node.port.onmessage = (event: MessageEvent<Float32Array>) => {
      this.chunks.push(event.data);
    };

    // Route through a silent gain rather than leaving the node unconnected —
    // some browsers won't call process() on a node with no path to destination.
    const silentGain = this.audioContext.createGain();
    silentGain.gain.value = 0;
    source.connect(this.node);
    this.node.connect(silentGain);
    silentGain.connect(this.audioContext.destination);
  }

  /** Downsamples, encodes, and tears down capture. Returns base64 PCM16
   * ready to send as `{type: "audio", pcm16}`. */
  stop(): string {
    const sampleRate = this.audioContext?.sampleRate ?? 48000;
    const totalLength = this.chunks.reduce((sum, chunk) => sum + chunk.length, 0);
    const merged = new Float32Array(totalLength);
    let offset = 0;
    for (const chunk of this.chunks) {
      merged.set(chunk, offset);
      offset += chunk.length;
    }
    this.chunks = [];

    this.node?.disconnect();
    this.stream?.getTracks().forEach((track) => track.stop());
    this.audioContext?.close();
    this.audioContext = null;
    this.node = null;
    this.stream = null;

    const downsampled = downsampleTo16kMono(merged, sampleRate);
    return int16ToBase64(floatTo16BitPCM(downsampled));
  }
}
