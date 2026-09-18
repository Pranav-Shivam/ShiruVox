/** Thin wrapper around the browser WebSocket for /api/v1/voice/stream.
 * No reconnect logic (see spec: a fresh connection means a fresh
 * VoiceSession server-side anyway, so auto-reconnect wouldn't restore
 * anything). */

export type VoiceServerMessage =
  | { type: "transcript"; text: string }
  | { type: "thinking" }
  | { type: "token"; token: string }
  | { type: "audio"; sample_rate: number; pcm16: string }
  | { type: "tts_finished" };

export type VoiceClientMessage = { type: "audio"; pcm16: string } | { type: "text"; text: string } | { type: "barge_in" };

export function buildVoiceSocketUrl(apiBaseUrl: string, token: string): string {
  const wsBase = apiBaseUrl.replace(/^http/, "ws");
  return `${wsBase}/voice/stream?token=${encodeURIComponent(token)}`;
}

export class VoiceSocket {
  private ws: WebSocket | null = null;
  private handler: ((msg: VoiceServerMessage) => void) | null = null;
  private closeHandler: (() => void) | null = null;
  private readonly url: string;

  // Not a parameter-property (`constructor(private readonly url: string)`)
  // because this repo's tsconfig sets `erasableSyntaxOnly: true`, which
  // TypeScript 6's `tsc -b` rejects that shorthand under.
  constructor(url: string) {
    this.url = url;
  }

  connect(): void {
    this.ws = new WebSocket(this.url);
    this.ws.onmessage = (event) => {
      try {
        this.handler?.(JSON.parse(event.data as string) as VoiceServerMessage);
      } catch {
        // ignore malformed frame
      }
    };
    this.ws.onclose = () => this.closeHandler?.();
  }

  onMessage(handler: (msg: VoiceServerMessage) => void): void {
    this.handler = handler;
  }

  /** Fires on any close, expected or not — close() below detaches this
   * handler first so a deliberate close (e.g. page unmount) doesn't also
   * trigger the "disconnected" UI notice. */
  onClose(handler: () => void): void {
    this.closeHandler = handler;
  }

  send(msg: VoiceClientMessage): void {
    this.ws?.send(JSON.stringify(msg));
  }

  close(): void {
    if (this.ws) this.ws.onclose = null;
    this.ws?.close();
    this.ws = null;
  }
}
