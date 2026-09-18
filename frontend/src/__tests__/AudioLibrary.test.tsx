import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/ToastContext";
import { LlmSessionProvider } from "../llm/LlmSessionContext";
import { AudioLibrary } from "../pages/AudioLibrary";
import { ThemeProvider } from "../theme/ThemeContext";

function renderWithProviders(ui: React.ReactElement) {
  return render(
    <MemoryRouter>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <LlmSessionProvider>{ui}</LlmSessionProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

function jsonResponse(data: unknown) {
  return Promise.resolve({
    ok: true,
    json: async () => ({ success: true, message: "OK", data }),
  } as Response);
}

describe("AudioLibrary", () => {
  beforeEach(() => {
    // jsdom does not implement the Blob URL APIs the audio stream fetch uses.
    URL.createObjectURL = vi.fn(() => "blob:mock-url");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("shows an empty state when there are no tracks", async () => {
    vi.stubGlobal("fetch", vi.fn(() => jsonResponse([])));

    renderWithProviders(<AudioLibrary />);

    await waitFor(() => expect(screen.getByText(/no tracks yet/i)).toBeInTheDocument());
    expect(screen.getByText(/drop your audio files here/i)).toBeInTheDocument();
  });

  it("lists uploaded tracks and loads a stream when one is selected", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/stream")) {
          return Promise.resolve({
            ok: true,
            blob: async () => new Blob(["fake-audio-bytes"], { type: "audio/mpeg" }),
          } as unknown as Response);
        }
        return jsonResponse([{ id: "abc123", filename: "song.mp3", duration_seconds: null, status: "ready" }]);
      })
    );

    renderWithProviders(<AudioLibrary />);

    const trackButton = await screen.findByText("song.mp3");
    fireEvent.click(trackButton);

    await waitFor(() => expect(screen.getByRole("region", { name: /audio player/i })).toBeInTheDocument());
    expect(URL.createObjectURL).toHaveBeenCalled();
  });
});
