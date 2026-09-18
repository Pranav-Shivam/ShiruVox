import { useEffect, useState } from "react";

import { assignDocumentTag, listDocumentTags } from "../lib/api";

export function TagsPanel({ documentId }: { documentId: string }) {
  const [tags, setTags] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [newTag, setNewTag] = useState("");
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    listDocumentTags(documentId)
      .then((res) => {
        if (!cancelled) setTags(res.data.tags);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  async function handleAdd() {
    const name = newTag.trim();
    if (!name) return;
    setAdding(true);
    try {
      const res = await assignDocumentTag(documentId, name);
      setTags(res.data.tags);
      setNewTag("");
    } finally {
      setAdding(false);
    }
  }

  if (loading) {
    return <p className="p-4 text-sm text-ink-faint">Loading tags...</p>;
  }

  return (
    <div className="flex h-full flex-col p-4">
      <h3 className="mb-2 text-sm font-semibold text-ink">Tags</h3>

      <div className="mb-4 flex flex-wrap gap-2">
        {tags.length === 0 ? (
          <span className="text-xs text-ink-faint">No tags yet.</span>
        ) : (
          tags.map((tag) => (
            <span
              key={tag}
              className="rounded-full bg-surface-2 px-2 py-0.5 text-xs font-medium text-ink-dim"
            >
              {tag}
            </span>
          ))
        )}
      </div>

      <div className="flex items-center gap-2">
        <input
          type="text"
          value={newTag}
          onChange={(e) => setNewTag(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleAdd();
          }}
          placeholder="New tag..."
          className="flex-1 rounded-md border border-line px-3 py-1.5 text-sm focus:border-accent focus:outline-none"
        />
        <button
          type="button"
          onClick={handleAdd}
          disabled={adding || !newTag.trim()}
          className="rounded-md border border-line px-2 py-1 text-xs font-medium text-ink-dim hover:bg-surface-2 disabled:opacity-50"
        >
          Add
        </button>
      </div>
    </div>
  );
}
