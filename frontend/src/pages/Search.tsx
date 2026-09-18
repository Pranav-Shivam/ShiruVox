import { useState, type FormEvent } from "react";

import { Layout } from "../components/Layout";
import { globalSearch, type SearchHit } from "../lib/api";

export function Search() {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const res = await globalSearch(query.trim());
      setHits(res.data.hits);
      setSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  }

  return (
    <Layout>
      <div className="mx-auto max-w-3xl p-8">
        <h1 className="text-2xl font-semibold text-ink">Search</h1>
        <p className="mt-1 text-sm text-ink-faint">Search across all of your documents and videos.</p>

        <form onSubmit={handleSearch} className="mt-4 flex gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What are you looking for?"
            className="flex-1 rounded-md border border-line px-3 py-2 text-sm focus:border-accent focus:outline-none"
          />
          <button
            type="submit"
            disabled={searching || !query.trim()}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-dim disabled:opacity-50"
          >
            {searching ? "Searching..." : "Search"}
          </button>
        </form>

        {error && <p className="mt-4 rounded-md bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p>}

        <div className="mt-6 space-y-3">
          {searched && hits.length === 0 && !error && (
            <p className="text-sm text-ink-faint">No results found.</p>
          )}
          {hits.map((hit) => (
            <div key={hit.chunk_id} className="rounded-lg border border-line bg-surface p-4">
              <p className="text-sm text-ink-dim">{hit.text}</p>
              <p className="mt-2 text-xs text-ink-faint">
                {hit.page_number != null && `Page ${hit.page_number}`}
                {hit.timestamp_seconds != null &&
                  `${Math.floor(hit.timestamp_seconds / 60)}:${String(Math.floor(hit.timestamp_seconds % 60)).padStart(2, "0")}`}
              </p>
            </div>
          ))}
        </div>
      </div>
    </Layout>
  );
}
