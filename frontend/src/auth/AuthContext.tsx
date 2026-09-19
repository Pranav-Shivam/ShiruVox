import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { TOKEN_KEY, UNAUTHORIZED_EVENT } from "../lib/api";
import { useToast } from "../components/ToastContext";
import { LLM_API_KEY_KEY, LLM_PROVIDER_KEY } from "../llm/LlmSessionContext";

type AuthContextValue = {
  token: string | null;
  login: (token: string) => void;
  logout: () => void;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const { showToast } = useToast();

  function login(newToken: string) {
    localStorage.setItem(TOKEN_KEY, newToken);
    setToken(newToken);
  }

  function logout() {
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(LLM_PROVIDER_KEY);
    sessionStorage.removeItem(LLM_API_KEY_KEY);
    setToken(null);
  }

  useEffect(() => {
    function handleUnauthorized() {
      if (!localStorage.getItem(TOKEN_KEY)) return;
      logout();
      showToast("Session expired. Please log in again.", "warn");
    }
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return <AuthContext.Provider value={{ token, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
