import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

export const LLM_PROVIDER_KEY = "shiruvox_llm_provider";
export const LLM_API_KEY_KEY = "shiruvox_llm_key";

type LlmSessionValue = {
  provider: string | null;
  apiKey: string | null;
  setSession: (provider: string | null, apiKey: string | null) => void;
  clearSession: () => void;
};

const LlmSessionContext = createContext<LlmSessionValue | undefined>(undefined);

export function LlmSessionProvider({ children }: { children: ReactNode }) {
  const [provider, setProvider] = useState<string | null>(() => sessionStorage.getItem(LLM_PROVIDER_KEY));
  const [apiKey, setApiKey] = useState<string | null>(() => sessionStorage.getItem(LLM_API_KEY_KEY));

  const setSession = useCallback((newProvider: string | null, newApiKey: string | null) => {
    if (newProvider) sessionStorage.setItem(LLM_PROVIDER_KEY, newProvider);
    else sessionStorage.removeItem(LLM_PROVIDER_KEY);

    if (newApiKey) sessionStorage.setItem(LLM_API_KEY_KEY, newApiKey);
    else sessionStorage.removeItem(LLM_API_KEY_KEY);

    setProvider(newProvider);
    setApiKey(newApiKey);
  }, []);

  const clearSession = useCallback(() => {
    sessionStorage.removeItem(LLM_PROVIDER_KEY);
    sessionStorage.removeItem(LLM_API_KEY_KEY);
    setProvider(null);
    setApiKey(null);
  }, []);

  return (
    <LlmSessionContext.Provider value={{ provider, apiKey, setSession, clearSession }}>
      {children}
    </LlmSessionContext.Provider>
  );
}

export function useLlmSession(): LlmSessionValue {
  const ctx = useContext(LlmSessionContext);
  if (!ctx) {
    throw new Error("useLlmSession must be used within an LlmSessionProvider");
  }
  return ctx;
}
