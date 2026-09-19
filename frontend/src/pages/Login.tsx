import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { LlmProviderPicker } from "../llm/LlmProviderPicker";
import { loginUser, registerUser } from "../lib/api";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Input } from "../components/ui/Input";
import { ThemeSwitch } from "../components/ui/ThemeSwitch";

export function Login() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { login } = useAuth();
  const navigate = useNavigate();

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "register") {
        await registerUser(email, password);
      }
      const res = await loginUser(email, password);
      login(res.data.access_token);
      navigate("/sources", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-bg">
      <div className="absolute right-4 top-4">
        <ThemeSwitch />
      </div>
      <Card className="w-full max-w-sm p-8 shadow-sm">
        <h1 className="text-2xl font-semibold text-fg">ShiruVox</h1>
        <p className="mt-1 text-sm text-fg-muted">
          {mode === "login" ? "Log in to your account." : "Create a new account."}
        </p>

        <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
          <div>
            <label className="block text-sm font-medium text-fg" htmlFor="email">
              Email
            </label>
            <Input
              id="email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-fg" htmlFor="password">
              Password
            </label>
            <Input
              id="password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full"
            />
          </div>

          <div>
            <p className="mb-1 block text-sm font-medium text-fg-muted">LLM provider (optional)</p>
            <LlmProviderPicker />
          </div>

          {error && <p className="text-sm text-danger-fg">{error}</p>}

          <Button type="submit" variant="primary" disabled={busy} className="w-full">
            {busy ? "Please wait..." : mode === "login" ? "Log in" : "Register"}
          </Button>
        </form>

        <button
          type="button"
          className="mt-4 w-full text-center text-sm text-fg-muted hover:text-fg"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError(null);
          }}
        >
          {mode === "login" ? "Need an account? Register" : "Already have an account? Log in"}
        </button>
      </Card>
    </div>
  );
}
