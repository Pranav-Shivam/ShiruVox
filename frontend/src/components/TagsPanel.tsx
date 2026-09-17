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
    return <p className="p-4 text-sm text-gray-500">Loading tags...</p>;
  }

  return (
    <div className="flex h-full flex-col p-4">
      <h3 className="mb-2 text-sm font-semibold text-gray-800">Tags</h3>

      <div className="mb-4 flex flex-wrap gap-2">
        {tags.length === 0 ? (
          <span className="text-xs text-gray-400">No tags yet.</span>
        ) : (
          tags.map((tag) => (
            <span
              key={tag}
              className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500"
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
          className="flex-1 rounded-md border border-gray-300 px-3 py-1.5 text-sm focus:border-gray-500 focus:outline-none"
        />
        <button
          type="button"
          onClick={handleAdd}
          disabled={adding || !newTag.trim()}
          className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-50"
        >
          Add
        </button>
      </div>
    </div>
  );
}
