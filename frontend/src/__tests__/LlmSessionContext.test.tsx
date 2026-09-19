import { act, cleanup, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import { Layout } from "../components/Layout";
import { ToastProvider } from "../components/ToastContext";
import { ThemeProvider } from "../theme/ThemeContext";
import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY, LlmSessionProvider, useLlmSession } from "../llm/LlmSessionContext";

afterEach(() => {
  sessionStorage.clear();
  cleanup();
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
import { useAuth } from "../auth/AuthContext";
import { LLM_PROVIDER_KEY as _LLM_PROVIDER_KEY } from "../llm/LlmSessionContext";

describe("AuthContext logout", () => {
  it("clears session LLM keys on logout", () => {
    sessionStorage.setItem(_LLM_PROVIDER_KEY, "openai");
    const { result } = renderAuthHook(() => useAuth(), {
      wrapper: ({ children }) => (
        <ToastProvider>
          <AuthProvider>{children}</AuthProvider>
        </ToastProvider>
      ),
    });

    authAct(() => {
      result.current.logout();
    });

    expect(sessionStorage.getItem(_LLM_PROVIDER_KEY)).toBeNull();
  });
});

// I4 (final whole-branch review): logging out must clear LlmSessionProvider's
// in-memory React state, not just sessionStorage -- because LlmProviderPicker
// is also rendered on the pre-auth Login page, stale in-memory state could get
// written back into sessionStorage on the next interaction with the picker,
// defeating "expires on logout." Asserting on sessionStorage alone (as the
// "AuthContext logout" test above does) is exactly the gap that let this bug
// survive two prior task reviews -- this test asserts on useLlmSession()'s
// live state instead.
function LlmSessionProbe({ onSession }: { onSession: (session: ReturnType<typeof useLlmSession>) => void }) {
  const session = useLlmSession();
  onSession(session);
  return (
    <Layout>
      <div>content</div>
    </Layout>
  );
}

describe("Layout logout", () => {
  it("clears LlmSessionProvider's in-memory provider/apiKey, not just sessionStorage", () => {
    let latestSession: ReturnType<typeof useLlmSession> | undefined;

    render(
      <MemoryRouter>
        <ThemeProvider>
          <ToastProvider>
            <AuthProvider>
              <LlmSessionProvider>
                <LlmSessionProbe onSession={(session) => { latestSession = session; }} />
              </LlmSessionProvider>
            </AuthProvider>
          </ToastProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    act(() => {
      latestSession!.setSession("anthropic", "sk-ant-test");
    });
    expect(latestSession!.provider).toBe("anthropic");
    expect(latestSession!.apiKey).toBe("sk-ant-test");

    fireEvent.click(screen.getByRole("button", { name: /log out/i }));

    expect(latestSession!.provider).toBeNull();
    expect(latestSession!.apiKey).toBeNull();
    expect(sessionStorage.getItem(LLM_PROVIDER_KEY)).toBeNull();
    expect(sessionStorage.getItem(LLM_API_KEY_KEY)).toBeNull();
  });
});
