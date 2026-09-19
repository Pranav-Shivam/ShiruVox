import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LlmProviderPicker } from "../llm/LlmProviderPicker";
import { LlmSessionProvider } from "../llm/LlmSessionContext";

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

  it("selecting OpenAI and typing a key updates the session", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "openai" } });
    fireEvent.change(screen.getByPlaceholderText(/api key/i), { target: { value: "sk-test" } });

    expect(sessionStorage.getItem("shiruvox_llm_provider")).toBe("openai");
    expect(sessionStorage.getItem("shiruvox_llm_key")).toBe("sk-test");
  });

  it("switching back to server default clears the API key", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "openai" } });
    fireEvent.change(screen.getByPlaceholderText(/api key/i), { target: { value: "sk-test" } });
    expect(sessionStorage.getItem("shiruvox_llm_key")).toBe("sk-test");

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "" } });

    expect(sessionStorage.getItem("shiruvox_llm_provider")).toBeNull();
    expect(sessionStorage.getItem("shiruvox_llm_key")).toBeNull();
    expect(screen.queryByPlaceholderText(/api key/i)).not.toBeInTheDocument();
  });

  it("only offers server default and OpenAI as provider choices", () => {
    render(<LlmProviderPicker />, { wrapper: LlmSessionProvider });

    const options = screen.getAllByRole("option").map((o) => (o as HTMLOptionElement).value);
    expect(options).toEqual(["", "openai"]);
  });
});
