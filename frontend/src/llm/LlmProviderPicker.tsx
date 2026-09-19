import { useLlmSession } from "./LlmSessionContext";

export function LlmProviderPicker() {
  const { provider, apiKey, setSession } = useLlmSession();

  return (
    <div className="flex flex-col gap-2">
      <select
        value={provider ?? ""}
        onChange={(e) => setSession(e.target.value || null, null)}
        className="rounded-md border border-border bg-surface px-2 py-1 text-sm text-fg focus:border-accent focus:outline-none"
      >
        <option className="bg-surface text-fg" value="">
          Use server default
        </option>
        <option className="bg-surface text-fg" value="openai">
          OpenAI
        </option>
      </select>
      {provider === "openai" && (
        <input
          type="password"
          placeholder="API key (optional)"
          value={apiKey ?? ""}
          onChange={(e) => setSession(provider, e.target.value || null)}
          className="rounded-md border border-border bg-surface px-2 py-1 text-sm text-fg placeholder:text-fg-muted focus:border-accent focus:outline-none"
        />
      )}
    </div>
  );
}
