import { useEffect, useState } from "react";

import { getOllamaRecommendation } from "../lib/api";
import { useLlmSession } from "./LlmSessionContext";

export function LlmProviderPicker() {
  const { provider, apiKey, setSession } = useLlmSession();
  const [recommendation, setRecommendation] = useState<string | null>(null);

  useEffect(() => {
    if (provider !== "ollama") {
      setRecommendation(null);
      return;
    }
    let cancelled = false;
    getOllamaRecommendation()
      .then((res) => {
        if (!cancelled) setRecommendation(res.data.model);
      })
      .catch(() => {
        if (!cancelled) setRecommendation(null);
      });
    return () => {
      cancelled = true;
    };
  }, [provider]);

  return (
    <div className="flex flex-col gap-2">
      <select
        value={provider ?? ""}
        onChange={(e) => setSession(e.target.value || null, apiKey)}
        className="rounded-md border border-line px-2 py-1 text-sm"
      >
        <option value="">Use server default</option>
        <option value="openai">OpenAI</option>
        <option value="anthropic">Anthropic</option>
        <option value="gemini">Gemini</option>
        <option value="ollama">Ollama</option>
      </select>
      {provider && provider !== "ollama" && (
        <input
          type="password"
          placeholder="API key (optional)"
          value={apiKey ?? ""}
          onChange={(e) => setSession(provider, e.target.value || null)}
          className="rounded-md border border-line px-2 py-1 text-sm"
        />
      )}
      {provider === "ollama" && recommendation && (
        <p className="text-xs text-ink-faint">Suggested for your machine: {recommendation}</p>
      )}
    </div>
  );
}
