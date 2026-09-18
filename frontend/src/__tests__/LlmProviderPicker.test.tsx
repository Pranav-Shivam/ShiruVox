import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LlmProviderPicker } from "../llm/LlmProviderPicker";
import { LlmSessionProvider } from "../llm/LlmSessionContext";
import * as api from "../lib/api";

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
  // vitest doesn't run in RTL's "globals" mode, so @testing-library/react's
  // auto-cleanup-after-each never registers - without this, this file's
  // later tests would see earlier tests' rendered DOM at once.
  cleanup();
});

describe("LlmProviderPicker", () => {
  it("is skippable -- renders with no provider selected by default", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });
    expect(screen.getByRole("combobox")).toHaveValue("");
  });

  it("selecting a provider and typing a key updates the session", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "anthropic" } });
    fireEvent.change(screen.getByPlaceholderText(/api key/i), { target: { value: "sk-ant-test" } });

    expect(sessionStorage.getItem("shiruvox_llm_provider")).toBe("anthropic");
    expect(sessionStorage.getItem("shiruvox_llm_key")).toBe("sk-ant-test");
  });

  it("switching provider clears the previous provider's API key", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "anthropic" } });
    fireEvent.change(screen.getByPlaceholderText(/api key/i), { target: { value: "sk-ant-test" } });
    expect(sessionStorage.getItem("shiruvox_llm_key")).toBe("sk-ant-test");

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "gemini" } });

    expect(sessionStorage.getItem("shiruvox_llm_provider")).toBe("gemini");
    expect(sessionStorage.getItem("shiruvox_llm_key")).toBeNull();
    expect(screen.getByPlaceholderText(/api key/i)).toHaveValue("");
  });

  it("shows the Ollama recommendation chip when Ollama is selected", async () => {
    vi.spyOn(api, "getOllamaRecommendation").mockResolvedValue({
      success: true, message: "ok", data: { model: "phi4-mini:3.8b", vram_mb: 8192 },
    });

    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "ollama" } });

    await waitFor(() => expect(screen.getByText(/phi4-mini:3.8b/)).toBeInTheDocument());
  });

  it("degrades gracefully when the recommendation fetch fails", async () => {
    vi.spyOn(api, "getOllamaRecommendation").mockRejectedValue(new Error("network error"));

    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "ollama" } });

    await waitFor(() => expect(api.getOllamaRecommendation).toHaveBeenCalled());
    expect(screen.queryByText(/phi4-mini/)).not.toBeInTheDocument();
  });
});
