import { useEffect, useRef, useState } from "react";
import Peer from "peerjs";
import type { DataConnection, MediaConnection, PeerError, PeerErrorType } from "peerjs";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";

/*
 * Ported from https://github.com/Pranav-Shivam/VideoCall-WebRTC (index.html).
 *
 * Peer-to-peer WebRTC video/audio calling with no signaling server. Two modes:
 *  - Room mode: PeerJS's public broker handles signaling (join/create a room code).
 *  - Manual mode: 3-step SDP offer/answer exchange via copy-paste. We wait for
 *    `iceGatheringState === 'complete'` before exposing the SDP so the entire
 *    blob (including every ICE candidate) can be copy-pasted in one shot —
 *    trickle ICE would require forwarding each candidate separately, which is
 *    impractical for manual signaling. This is preserved exactly from upstream.
 *
 * File transfer / chat / live stats / event log from the upstream page are not
 * ported here — this page focuses on the video call setup (media + both
 * signaling modes), matching the scope of this port.
 */

const ICE_CONFIG: RTCConfiguration = {
  iceServers: [
    { urls: "stun:stun.l.google.com:19302" },
    { urls: "stun:stun1.l.google.com:19302" },
    { urls: "stun:stun.cloudflare.com:3478" },
  ],
  iceCandidatePoolSize: 10,
};

type ConnState = "idle" | "connecting" | "connected" | "error";

type StepLock = "unlocked" | "locked";

const GETUSERMEDIA_ERROR_MESSAGES: Record<string, string> = {
  NotAllowedError: "Permission denied — allow camera/mic access in browser settings.",
  NotFoundError: "No camera or microphone found on this device.",
  NotSupportedError: "Screen share requires HTTPS or localhost.",
  NotReadableError: "Camera is in use by another application.",
};

function waitForIceGatheringComplete(pc: RTCPeerConnection): Promise<void> {
  return new Promise((resolve) => {
    if (pc.iceGatheringState === "complete") {
      resolve();
      return;
    }

    const timeout = setTimeout(() => {
      pc.removeEventListener("icegatheringstatechange", check);
      resolve();
    }, 10000);

    function check() {
      if (pc.iceGatheringState === "complete") {
        clearTimeout(timeout);
        pc.removeEventListener("icegatheringstatechange", check);
        resolve();
      }
    }

    pc.addEventListener("icegatheringstatechange", check);
  });
}

function generateRoomCode(): string {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  let code = "";
  for (let i = 0; i < 6; i++) code += chars[Math.floor(Math.random() * chars.length)];
  return code;
}

const connBadgeClass: Record<ConnState, string> = {
  idle: "border-border bg-surface-raised text-fg-muted",
  connecting: "border-yellow-300 bg-yellow-50 text-yellow-700 dark:border-yellow-800 dark:bg-yellow-950/50 dark:text-yellow-300",
  connected: "border-green-300 bg-green-50 text-green-700 dark:border-green-800 dark:bg-green-950/50 dark:text-green-300",
  error: "border-red-300 bg-red-50 text-red-700 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300",
};

export function VideoCall() {
  const localVideoRef = useRef<HTMLVideoElement | null>(null);
  const remoteVideoRef = useRef<HTMLVideoElement | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const peerRef = useRef<Peer | null>(null);
  const peerDataConnRef = useRef<DataConnection | null>(null);
  const peerMediaConnRef = useRef<MediaConnection | null>(null);

  const [mode, setMode] = useState<"room" | "manual">("room");
  const [conn, setConn] = useState<{ state: ConnState; text: string }>({
    state: "idle",
    text: "Not connected",
  });

  // Media
  const [mediaActive, setMediaActive] = useState(false);
  const [camEnabled, setCamEnabled] = useState(true);
  const [micEnabled, setMicEnabled] = useState(true);
  const [hasVideoTrack, setHasVideoTrack] = useState(false);
  const [hasAudioTrack, setHasAudioTrack] = useState(false);
  const [mediaError, setMediaError] = useState<string | null>(null);

  // Manual (SDP copy-paste) mode
  const [offerSdp, setOfferSdp] = useState("");
  const [remoteOfferInput, setRemoteOfferInput] = useState("");
  const [answerSdp, setAnswerSdp] = useState("");
  const [remoteAnswerInput, setRemoteAnswerInput] = useState("");
  const [genOfferBusy, setGenOfferBusy] = useState(false);
  const [genAnswerBusy, setGenAnswerBusy] = useState(false);
  const [connectBusy, setConnectBusy] = useState(false);
  const [manualNotice, setManualNotice] = useState<string | null>(null);
  const [manualError, setManualError] = useState<string | null>(null);
  const step3Lock: StepLock = offerSdp ? "unlocked" : "locked";

  // Room mode
  const [roomPhase, setRoomPhase] = useState<"idle" | "creating" | "waiting" | "joining">("idle");
  const [roomCode, setRoomCode] = useState("");
  const [joinCodeInput, setJoinCodeInput] = useState("");
  const [roomStatusText, setRoomStatusText] = useState("");
  const [roomError, setRoomError] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      cleanupPeer();
      pcRef.current?.close();
      localStreamRef.current?.getTracks().forEach((t) => t.stop());
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function cleanupPeer() {
    peerMediaConnRef.current?.close();
    peerMediaConnRef.current = null;
    peerDataConnRef.current?.close();
    peerDataConnRef.current = null;
    peerRef.current?.destroy();
    peerRef.current = null;
  }

  function applyIceStateToUI(state: RTCIceConnectionState) {
    const map: Partial<Record<RTCIceConnectionState, [ConnState, string]>> = {
      checking: ["connecting", "Checking paths..."],
      connected: ["connecting", "Verifying..."],
      completed: ["connected", "Connected"],
      disconnected: ["connecting", "Reconnecting..."],
      failed: ["error", "Connection failed"],
      closed: ["idle", "Closed"],
    };
    const next = map[state];
    if (next) setConn({ state: next[0], text: next[1] });
  }

  function buildPeerConnection(): RTCPeerConnection {
    const pc = new RTCPeerConnection(ICE_CONFIG);

    pc.oniceconnectionstatechange = () => applyIceStateToUI(pc.iceConnectionState);

    pc.onconnectionstatechange = () => {
      if (pc.connectionState === "connected") {
        setConn({ state: "connected", text: "Connected" });
        setConnectBusy(false);
      }
      if (pc.connectionState === "failed") {
        setConn({ state: "error", text: "Connection failed" });
        setConnectBusy(false);
      }
      if (pc.connectionState === "disconnected") {
        setConn({ state: "connecting", text: "Reconnecting..." });
        setTimeout(() => {
          if (pcRef.current === pc && pc.connectionState === "disconnected") {
            pc.restartIce();
          }
        }, 3000);
      }
    };

    pc.ontrack = ({ streams }) => {
      if (remoteVideoRef.current && streams[0]) {
        remoteVideoRef.current.srcObject = streams[0];
      }
    };

    if (localStreamRef.current) {
      const stream = localStreamRef.current;
      stream.getTracks().forEach((t) => pc.addTrack(t, stream));
    }

    pcRef.current = pc;
    return pc;
  }

  // ── Media (camera / screen share) ──────────────────────────────────
  async function startMedia(type: "camera" | "screen") {
    stopMedia();
    setMediaError(null);
    try {
      let stream: MediaStream;
      if (type === "camera") {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } },
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
      } else {
        stream = await navigator.mediaDevices.getDisplayMedia({
          video: { displaySurface: "monitor", frameRate: { ideal: 30 }, width: { ideal: 1920 }, height: { ideal: 1080 } },
          audio: true,
        } as DisplayMediaStreamOptions);
        stream.getVideoTracks()[0]?.addEventListener("ended", () => stopMedia());
      }

      localStreamRef.current = stream;
      if (localVideoRef.current) localVideoRef.current.srcObject = stream;

      const pc = pcRef.current;
      if (pc) {
        const senders = pc.getSenders();
        stream.getTracks().forEach((track) => {
          const existing = senders.find((s) => s.track && s.track.kind === track.kind);
          if (existing) existing.replaceTrack(track);
          else pc.addTrack(track, stream);
        });
      }

      setMediaActive(true);
      setHasVideoTrack(stream.getTracks().some((t) => t.kind === "video"));
      setHasAudioTrack(stream.getTracks().some((t) => t.kind === "audio"));
      setCamEnabled(true);
      setMicEnabled(true);
    } catch (err) {
      const name = err instanceof DOMException ? err.name : "";
      const message =
        GETUSERMEDIA_ERROR_MESSAGES[name] ?? (err instanceof Error ? err.message : "Failed to start media.");
      setMediaError(message);
    }
  }

  function stopMedia() {
    const stream = localStreamRef.current;
    if (!stream) return;
    stream.getTracks().forEach((t) => t.stop());
    localStreamRef.current = null;
    if (localVideoRef.current) localVideoRef.current.srcObject = null;
    setMediaActive(false);
    setHasVideoTrack(false);
    setHasAudioTrack(false);
  }

  function toggleTrack(kind: "video" | "audio") {
    const stream = localStreamRef.current;
    if (!stream) return;
    const tracks = stream.getTracks().filter((t) => t.kind === kind);
    if (!tracks.length) return;
    const nowEnabled = !tracks[0].enabled;
    tracks.forEach((t) => {
      t.enabled = nowEnabled;
    });
    if (kind === "video") setCamEnabled(nowEnabled);
    else setMicEnabled(nowEnabled);
  }

  // ── Manual mode: 3-step SDP offer/answer exchange ──────────────────
  async function createOffer() {
    setManualError(null);
    setManualNotice(null);
    try {
      const pc = buildPeerConnection();
      setConn({ state: "connecting", text: "Gathering candidates..." });
      setGenOfferBusy(true);

      const offer = await pc.createOffer({ offerToReceiveAudio: true, offerToReceiveVideo: true });
      await pc.setLocalDescription(offer);

      await waitForIceGatheringComplete(pc);

      const blob = JSON.stringify(pc.localDescription);
      setOfferSdp(blob);
      setManualNotice("Offer generated. Copy it and send it to the other person.");
    } catch (err) {
      setManualError(`Failed to generate offer: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setGenOfferBusy(false);
    }
  }

  async function createAnswer() {
    setManualError(null);
    setManualNotice(null);
    const raw = remoteOfferInput.trim();
    if (!raw) {
      setManualError("Paste the offer SDP first.");
      return;
    }
    let parsed: RTCSessionDescriptionInit;
    try {
      parsed = JSON.parse(raw);
    } catch {
      setManualError("Invalid SDP — paste the full offer text.");
      return;
    }

    try {
      const pc = buildPeerConnection();
      setConn({ state: "connecting", text: "Creating answer..." });
      setGenAnswerBusy(true);

      await pc.setRemoteDescription(new RTCSessionDescription(parsed));
      const answer = await pc.createAnswer();
      await pc.setLocalDescription(answer);

      await waitForIceGatheringComplete(pc);

      const blob = JSON.stringify(pc.localDescription);
      setAnswerSdp(blob);
      setManualNotice("Answer generated. Copy it and send it back to the caller.");
    } catch (err) {
      setManualError(`Failed to generate answer: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setGenAnswerBusy(false);
    }
  }

  async function completeConnection() {
    setManualError(null);
    setManualNotice(null);
    const raw = remoteAnswerInput.trim();
    if (!raw) {
      setManualError("Paste the answer SDP first.");
      return;
    }
    let parsed: RTCSessionDescriptionInit;
    try {
      parsed = JSON.parse(raw);
    } catch {
      setManualError("Invalid SDP — paste the full answer text.");
      return;
    }
    const pc = pcRef.current;
    if (!pc) {
      setManualError("Generate an offer first.");
      return;
    }

    try {
      setConnectBusy(true);
      await pc.setRemoteDescription(new RTCSessionDescription(parsed));
      setManualNotice("Connecting... ICE checks in progress.");
    } catch (err) {
      setConnectBusy(false);
      setManualError(`Failed to connect: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  async function copyText(text: string, label: string) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setManualNotice(`${label} copied to clipboard.`);
    } catch {
      setManualError(`Could not copy ${label.toLowerCase()} automatically — copy it manually.`);
    }
  }

  // ── Room mode: PeerJS-based simplified pairing ─────────────────────
  function setupPeerMedia(call: MediaConnection) {
    call.on("stream", (remoteStream) => {
      if (remoteVideoRef.current) remoteVideoRef.current.srcObject = remoteStream;
      setConn({ state: "connected", text: "Connected" });
    });
    call.on("error", () => setRoomError("Media call error."));
  }

  function setupPeerData(conn: DataConnection) {
    conn.on("error", () => setRoomError("Data channel error."));
  }

  function createRoom() {
    setRoomError(null);
    cleanupPeer();
    setRoomPhase("creating");

    const code = generateRoomCode();
    let peer: Peer;
    try {
      peer = new Peer(code, { debug: 0 });
    } catch {
      setRoomError("PeerJS not available — use Manual mode.");
      setRoomPhase("idle");
      return;
    }
    peerRef.current = peer;

    peer.on("error", (err: PeerError<`${PeerErrorType}`>) => {
      if (err.type === "unavailable-id") {
        peer.destroy();
        createRoom();
        return;
      }
      setRoomError(`Room error: ${err.type} — try Manual mode.`);
      setRoomPhase("idle");
    });

    peer.on("open", (id) => {
      setRoomCode(id);
      setRoomPhase("waiting");
      setConn({ state: "connecting", text: "Waiting for peer..." });
    });

    peer.on("connection", (dataConn) => {
      peerDataConnRef.current = dataConn;
      setupPeerData(dataConn);
    });

    peer.on("call", (call) => {
      peerMediaConnRef.current = call;
      call.answer(localStreamRef.current ?? undefined);
      setupPeerMedia(call);
    });
  }

  function joinRoom() {
    setRoomError(null);
    const code = joinCodeInput.trim().toUpperCase();
    if (code.length < 4) {
      setRoomError("Enter the room code.");
      return;
    }

    cleanupPeer();
    setRoomPhase("joining");

    let peer: Peer;
    try {
      peer = new Peer({ debug: 0 });
    } catch {
      setRoomError("PeerJS not available — use Manual mode.");
      setRoomPhase("idle");
      return;
    }
    peerRef.current = peer;

    peer.on("error", (err: PeerError<`${PeerErrorType}`>) => {
      setRoomError(`Cannot join: ${err.type}`);
      setRoomPhase("idle");
    });

    peer.on("open", () => {
      const dataConn = peer.connect(code, { reliable: true });
      peerDataConnRef.current = dataConn;
      setupPeerData(dataConn);

      const streamToSend = localStreamRef.current ?? new MediaStream();
      const call = peer.call(code, streamToSend);
      peerMediaConnRef.current = call;
      setupPeerMedia(call);

      setRoomStatusText(`Connecting to ${code}...`);
      setConn({ state: "connecting", text: "Joining room..." });
    });
  }

  function resetRoom() {
    cleanupPeer();
    setRoomPhase("idle");
    setRoomCode("");
    setRoomStatusText("");
    setConn({ state: "idle", text: "Not connected" });
  }

  // ── Hang up / reset everything ─────────────────────────────────────
  function hangUp() {
    cleanupPeer();
    pcRef.current?.close();
    pcRef.current = null;
    stopMedia();

    setOfferSdp("");
    setAnswerSdp("");
    setRemoteOfferInput("");
    setRemoteAnswerInput("");
    setGenOfferBusy(false);
    setGenAnswerBusy(false);
    setConnectBusy(false);
    setManualError(null);
    setManualNotice(null);

    if (remoteVideoRef.current) remoteVideoRef.current.srcObject = null;

    setRoomPhase("idle");
    setRoomCode("");
    setJoinCodeInput("");
    setRoomStatusText("");
    setRoomError(null);

    setConn({ state: "idle", text: "Not connected" });
  }

  return (
    <Layout>
      <div className="mx-auto max-w-4xl p-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold text-fg">Video Call</h1>
            <p className="mt-1 text-sm text-fg-muted">Peer-to-peer WebRTC calling — no signaling server.</p>
          </div>
          <div
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${connBadgeClass[conn.state]}`}
            role="status"
          >
            <span className="h-2 w-2 rounded-full bg-current" aria-hidden="true" />
            {conn.text}
          </div>
        </div>

        {/* Video grid */}
        <div className="mt-6 grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div className="relative aspect-video overflow-hidden rounded-lg bg-slate-900">
            <video ref={localVideoRef} autoPlay muted playsInline className="h-full w-full object-cover" aria-label="Your local video" />
            <span className="absolute bottom-2 left-2 rounded bg-black/60 px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide text-white">
              You
            </span>
            {!mediaActive && (
              <div className="absolute inset-0 flex items-center justify-center text-xs text-fg-muted">
                Camera not started
              </div>
            )}
          </div>
          <div className="relative aspect-video overflow-hidden rounded-lg bg-slate-900">
            <video ref={remoteVideoRef} autoPlay playsInline className="h-full w-full object-cover" aria-label="Remote peer video" />
            <span className="absolute bottom-2 left-2 rounded bg-black/60 px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide text-white">
              Remote
            </span>
            {conn.state !== "connected" && (
              <div className="absolute inset-0 flex items-center justify-center text-xs text-fg-muted">
                Waiting for remote peer
              </div>
            )}
          </div>
        </div>

        {/* Media controls */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            onClick={() => toggleTrack("video")}
            disabled={!hasVideoTrack}
            aria-pressed={!camEnabled}
          >
            {camEnabled ? "Mute camera" : "Unmute camera"}
          </Button>
          <Button
            variant="secondary"
            onClick={() => toggleTrack("audio")}
            disabled={!hasAudioTrack}
            aria-pressed={!micEnabled}
          >
            {micEnabled ? "Mute mic" : "Unmute mic"}
          </Button>
          <div className="h-6 w-px bg-border" aria-hidden="true" />
          {!mediaActive ? (
            <>
              <Button variant="primary" onClick={() => startMedia("camera")}>
                Start Camera
              </Button>
              <Button variant="secondary" onClick={() => startMedia("screen")}>
                Share Screen
              </Button>
            </>
          ) : (
            <Button variant="secondary" onClick={stopMedia}>
              Stop Media
            </Button>
          )}
          <Button variant="danger" onClick={hangUp} className="ml-auto">
            End Call
          </Button>
        </div>
        {mediaError && <p className="mt-2 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{mediaError}</p>}

        {/* Signaling mode toggle */}
        <div className="mt-8 rounded-lg border border-border bg-surface">
          <div className="flex border-b border-border">
            <button
              type="button"
              onClick={() => setMode("room")}
              className={`flex-1 px-4 py-2 text-sm font-medium transition ${
                mode === "room" ? "border-b-2 border-accent text-fg" : "text-fg-muted hover:text-fg"
              }`}
            >
              Room mode
            </button>
            <button
              type="button"
              onClick={() => setMode("manual")}
              className={`flex-1 px-4 py-2 text-sm font-medium transition ${
                mode === "manual" ? "border-b-2 border-accent text-fg" : "text-fg-muted hover:text-fg"
              }`}
            >
              Manual mode
            </button>
          </div>

          {mode === "room" ? (
            <div className="space-y-4 p-6">
              {roomPhase !== "waiting" ? (
                <div className="space-y-3">
                  <div>
                    <p className="text-sm font-semibold text-fg">Create a room</p>
                    <p className="text-xs text-fg-muted">Share the code with the other person.</p>
                  </div>
                  <Button
                    variant="primary"
                    className="w-full"
                    onClick={createRoom}
                    disabled={roomPhase === "creating"}
                  >
                    {roomPhase === "creating" ? "Creating..." : "Create Room"}
                  </Button>

                  <div className="flex items-center gap-3 text-xs text-fg-muted">
                    <div className="h-px flex-1 bg-border" />
                    or join existing
                    <div className="h-px flex-1 bg-border" />
                  </div>

                  <div className="flex gap-2">
                    <input
                      value={joinCodeInput}
                      onChange={(e) => setJoinCodeInput(e.target.value.toUpperCase())}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") joinRoom();
                      }}
                      placeholder="XXXXXX"
                      maxLength={8}
                      autoCapitalize="characters"
                      spellCheck={false}
                      aria-label="Room code"
                      className="flex-1 rounded-md border border-border bg-surface px-3 py-2 font-mono text-sm uppercase tracking-widest text-fg focus:border-accent focus:outline-none"
                    />
                    <Button variant="secondary" onClick={joinRoom} disabled={roomPhase === "joining"}>
                      {roomPhase === "joining" ? "Joining..." : "Join"}
                    </Button>
                  </div>
                  {roomStatusText && <p className="text-xs text-fg-muted">{roomStatusText}</p>}
                </div>
              ) : (
                <div className="space-y-3 text-center">
                  <p className="text-sm font-semibold text-fg">Your room code</p>
                  <div className="rounded-lg border border-border bg-surface-raised py-4 font-mono text-3xl font-bold tracking-[0.2em] text-fg">
                    {roomCode}
                  </div>
                  <p className="text-xs text-fg-muted">Share this code. Waiting for peer to join...</p>
                  <Button variant="secondary" onClick={resetRoom}>
                    Cancel
                  </Button>
                </div>
              )}
              {roomError && <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{roomError}</p>}
            </div>
          ) : (
            <div className="space-y-4 p-6">
              {/* Step 1: Generate Offer */}
              <div className="rounded-lg border border-border">
                <div className="flex items-center gap-2 border-b border-border bg-surface-raised px-4 py-2">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full border border-border-strong text-[10px] font-bold text-fg-muted">
                    1
                  </span>
                  <div className="flex-1">
                    <p className="text-xs font-semibold text-fg">Generate Offer</p>
                    <p className="text-[11px] text-fg-muted">Caller creates the connection offer</p>
                  </div>
                  <span className="rounded bg-surface-raised px-2 py-0.5 text-[10px] font-semibold uppercase text-fg-muted">
                    Caller
                  </span>
                </div>
                <div className="space-y-2 p-4">
                  <Button variant="primary" className="w-full" onClick={createOffer} disabled={genOfferBusy}>
                    {genOfferBusy ? "Gathering..." : "Generate Offer"}
                  </Button>
                  <label className="sr-only" htmlFor="local-offer">
                    Your offer SDP
                  </label>
                  <textarea
                    id="local-offer"
                    readOnly
                    rows={3}
                    value={offerSdp}
                    placeholder="Your offer will appear here. Copy it and send it to the other person."
                    className="w-full rounded-md border border-border bg-surface-raised p-2 font-mono text-[11px] text-fg-muted"
                  />
                  <Button
                    variant="secondary"
                    size="sm"
                    className="w-full"
                    onClick={() => copyText(offerSdp, "Offer")}
                    disabled={!offerSdp}
                  >
                    Copy Offer
                  </Button>
                </div>
              </div>

              {/* Step 2: Paste Offer, Generate Answer */}
              <div className="rounded-lg border border-border">
                <div className="flex items-center gap-2 border-b border-border bg-surface-raised px-4 py-2">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full border border-border-strong text-[10px] font-bold text-fg-muted">
                    2
                  </span>
                  <div className="flex-1">
                    <p className="text-xs font-semibold text-fg">Paste Offer, Generate Answer</p>
                    <p className="text-[11px] text-fg-muted">Receiver pastes the offer and responds</p>
                  </div>
                  <span className="rounded bg-surface-raised px-2 py-0.5 text-[10px] font-semibold uppercase text-fg-muted">
                    Receiver
                  </span>
                </div>
                <div className="space-y-2 p-4">
                  <label className="sr-only" htmlFor="remote-offer">
                    Paste offer from caller
                  </label>
                  <textarea
                    id="remote-offer"
                    rows={3}
                    value={remoteOfferInput}
                    onChange={(e) => setRemoteOfferInput(e.target.value)}
                    placeholder="Paste the offer you received from the caller here..."
                    className="w-full rounded-md border border-border bg-surface p-2 font-mono text-[11px] text-fg focus:border-accent focus:outline-none"
                  />
                  <Button variant="primary" className="w-full" onClick={createAnswer} disabled={genAnswerBusy}>
                    {genAnswerBusy ? "Generating..." : "Generate Answer"}
                  </Button>
                  <label className="sr-only" htmlFor="local-answer">
                    Your answer SDP
                  </label>
                  <textarea
                    id="local-answer"
                    readOnly
                    rows={3}
                    value={answerSdp}
                    placeholder="Your answer will appear here after generating."
                    className="w-full rounded-md border border-border bg-surface-raised p-2 font-mono text-[11px] text-fg-muted"
                  />
                  <Button
                    variant="secondary"
                    size="sm"
                    className="w-full"
                    onClick={() => copyText(answerSdp, "Answer")}
                    disabled={!answerSdp}
                  >
                    Copy Answer
                  </Button>
                </div>
              </div>

              {/* Step 3: Paste Answer, Connect */}
              <div className={`rounded-lg border border-border ${step3Lock === "locked" ? "opacity-40" : ""}`}>
                <div className="flex items-center gap-2 border-b border-border bg-surface-raised px-4 py-2">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full border border-border-strong text-[10px] font-bold text-fg-muted">
                    3
                  </span>
                  <div className="flex-1">
                    <p className="text-xs font-semibold text-fg">Paste Answer, Connect</p>
                    <p className="text-[11px] text-fg-muted">Caller pastes the answer to connect</p>
                  </div>
                  <span className="rounded bg-surface-raised px-2 py-0.5 text-[10px] font-semibold uppercase text-fg-muted">
                    Caller
                  </span>
                </div>
                <div className="space-y-2 p-4">
                  <label className="sr-only" htmlFor="remote-answer">
                    Paste answer from receiver
                  </label>
                  <textarea
                    id="remote-answer"
                    rows={3}
                    value={remoteAnswerInput}
                    onChange={(e) => setRemoteAnswerInput(e.target.value)}
                    disabled={step3Lock === "locked"}
                    placeholder="Paste the answer you received back from the receiver here..."
                    className="w-full rounded-md border border-border bg-surface p-2 font-mono text-[11px] text-fg focus:border-accent focus:outline-none disabled:opacity-50"
                  />
                  <Button
                    variant="primary"
                    className="w-full"
                    onClick={completeConnection}
                    disabled={step3Lock === "locked" || connectBusy}
                  >
                    {connectBusy ? "Connecting..." : "Connect"}
                  </Button>
                </div>
              </div>

              {manualNotice && <p className="rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-700">{manualNotice}</p>}
              {manualError && <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">{manualError}</p>}
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}
