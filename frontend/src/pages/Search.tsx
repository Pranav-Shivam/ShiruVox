import { useState, type FormEvent } from "react";

import { Layout } from "../components/Layout";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Input } from "../components/ui/Input";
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
        <h1 className="text-2xl font-semibold text-fg">Search</h1>
        <p className="mt-1 text-sm text-fg-muted">Search across all of your documents and videos.</p>

        <form onSubmit={handleSearch} className="mt-4 flex gap-2">
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What are you looking for?"
            className="flex-1"
          />
          <Button type="submit" variant="primary" disabled={searching || !query.trim()}>
            {searching ? "Searching..." : "Search"}
          </Button>
        </form>

        {error && <p className="mt-4 rounded-md bg-danger-bg px-3 py-2 text-sm text-danger-fg">{error}</p>}

        <div className="mt-6 space-y-3">
          {searched && hits.length === 0 && !error && <p className="text-sm text-fg-muted">No results found.</p>}
          {hits.map((hit) => (
            <Card key={hit.chunk_id} className="p-4">
              <p className="text-sm text-fg">{hit.text}</p>
              <p className="mt-2 text-xs text-fg-muted">
                {hit.page_number != null && `Page ${hit.page_number}`}
                {hit.timestamp_seconds != null &&
                  `${Math.floor(hit.timestamp_seconds / 60)}:${String(Math.floor(hit.timestamp_seconds % 60)).padStart(2, "0")}`}
              </p>
            </Card>
          ))}
        </div>
      </div>
    </Layout>
  );
}
