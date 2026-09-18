import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/ToastContext";
import { LlmSessionProvider } from "../llm/LlmSessionContext";
import { VideoCall } from "../pages/VideoCall";
import { ThemeProvider } from "../theme/ThemeContext";

class FakeRTCPeerConnection {
  iceGatheringState: RTCIceGatheringState = "complete";
  iceConnectionState: RTCIceConnectionState = "new";
  connectionState: RTCPeerConnectionState = "new";
  localDescription: RTCSessionDescriptionInit | null = null;
  onicecandidate: unknown = null;
  onicegatheringstatechange: unknown = null;
  oniceconnectionstatechange: unknown = null;
  onconnectionstatechange: unknown = null;
  ontrack: unknown = null;
  ondatachannel: unknown = null;

  addTrack = vi.fn();
  getSenders = vi.fn(() => []);
  addEventListener = vi.fn();
  removeEventListener = vi.fn();
  restartIce = vi.fn();
  close = vi.fn();

  async createOffer() {
    return { type: "offer", sdp: "fake-offer-sdp" } as RTCSessionDescriptionInit;
  }

  async setLocalDescription(desc: RTCSessionDescriptionInit) {
    this.localDescription = desc;
  }

  async setRemoteDescription() {
    return undefined;
  }

  async createAnswer() {
    return { type: "answer", sdp: "fake-answer-sdp" } as RTCSessionDescriptionInit;
  }
}

function renderVideoCall() {
  return render(
    <MemoryRouter>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <LlmSessionProvider>
              <VideoCall />
            </LlmSessionProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

describe("VideoCall", () => {
  beforeEach(() => {
    vi.stubGlobal("RTCPeerConnection", FakeRTCPeerConnection);

    const fakeTrack = { kind: "video", enabled: true, stop: vi.fn(), addEventListener: vi.fn() };
    const fakeStream = {
      getTracks: () => [fakeTrack],
      getVideoTracks: () => [fakeTrack],
      getAudioTracks: () => [],
    } as unknown as MediaStream;

    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: {
        getUserMedia: vi.fn().mockResolvedValue(fakeStream),
        getDisplayMedia: vi.fn().mockResolvedValue(fakeStream),
      },
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    });
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("renders the call setup with room mode controls by default", () => {
    renderVideoCall();

    expect(screen.getByRole("heading", { name: "Video Call" })).toBeInTheDocument();
    expect(screen.getByLabelText("Your local video")).toBeInTheDocument();
    expect(screen.getByLabelText("Remote peer video")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create Room" })).toBeInTheDocument();
    expect(screen.getByPlaceholderText("XXXXXX")).toBeInTheDocument();
  });

  it("starts the camera via getUserMedia and shows the stop control", async () => {
    renderVideoCall();

    fireEvent.click(screen.getByRole("button", { name: "Start Camera" }));

    await waitFor(() => expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getByRole("button", { name: "Stop Media" })).toBeInTheDocument());
  });

  it("generates a manual-mode offer only after ICE gathering completes", async () => {
    renderVideoCall();

    fireEvent.click(screen.getByRole("button", { name: "Manual mode" }));
    fireEvent.click(screen.getByRole("button", { name: "Generate Offer" }));

    await waitFor(() => {
      const offerField = screen.getByLabelText("Your offer SDP") as HTMLTextAreaElement;
      expect(offerField.value).toContain("fake-offer-sdp");
    });
  });
});
