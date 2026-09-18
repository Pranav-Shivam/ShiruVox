import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY, LlmSessionProvider, useLlmSession } from "../llm/LlmSessionContext";

afterEach(() => {
  sessionStorage.clear();
});

describe("useLlmSession", () => {
  it("starts empty when sessionStorage has nothing set", () => {
    const { result } = renderHook(() => useLlmSession(), { wrapper: LlmSessionProvider });
    expect(result.current.provider).toBeNull();
    expect(result.current.apiKey).toBeNull();
  });

  it("setSession writes to sessionStorage and updates state", () => {
    const { result } = renderHook(() => useLlmSession(), { wrapper: LlmSessionProvider });

    act(() => {
      result.current.setSession("anthropic", "sk-ant-test");
    });

    expect(result.current.provider).toBe("anthropic");
    expect(result.current.apiKey).toBe("sk-ant-test");
    expect(sessionStorage.getItem(LLM_PROVIDER_KEY)).toBe("anthropic");
    expect(sessionStorage.getItem(LLM_API_KEY_KEY)).toBe("sk-ant-test");
  });

  it("clearSession removes both sessionStorage keys", () => {
    const { result } = renderHook(() => useLlmSession(), { wrapper: LlmSessionProvider });
    act(() => {
      result.current.setSession("openai", "sk-test");
    });

    act(() => {
      result.current.clearSession();
    });

    expect(result.current.provider).toBeNull();
    expect(sessionStorage.getItem(LLM_PROVIDER_KEY)).toBeNull();
    expect(sessionStorage.getItem(LLM_API_KEY_KEY)).toBeNull();
  });
});

import { renderHook as renderAuthHook, act as authAct } from "@testing-library/react";
import { AuthProvider, useAuth } from "../auth/AuthContext";
import { LLM_PROVIDER_KEY as _LLM_PROVIDER_KEY } from "../llm/LlmSessionContext";

describe("AuthContext logout", () => {
  it("clears session LLM keys on logout", () => {
    sessionStorage.setItem(_LLM_PROVIDER_KEY, "openai");
    const { result } = renderAuthHook(() => useAuth(), { wrapper: AuthProvider });

    authAct(() => {
      result.current.logout();
    });

    expect(sessionStorage.getItem(_LLM_PROVIDER_KEY)).toBeNull();
  });
});
