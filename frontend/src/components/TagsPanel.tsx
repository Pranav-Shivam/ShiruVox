import { useEffect, useState } from "react";

import { assignDocumentTag, listDocumentTags } from "../lib/api";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";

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
    return <p className="p-4 text-sm text-fg-muted">Loading tags...</p>;
  }

  return (
    <div className="flex h-full flex-col p-4">
      <h3 className="mb-2 text-sm font-semibold text-fg">Tags</h3>

      <div className="mb-4 flex flex-wrap gap-2">
        {tags.length === 0 ? (
          <span className="text-xs text-fg-muted">No tags yet.</span>
        ) : (
          tags.map((tag) => <Badge key={tag}>{tag}</Badge>)
        )}
      </div>

      <div className="flex items-center gap-2">
        <Input
          type="text"
          value={newTag}
          onChange={(e) => setNewTag(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleAdd();
          }}
          placeholder="New tag..."
          className="flex-1 px-3 py-1.5"
        />
        <Button size="sm" onClick={handleAdd} disabled={adding || !newTag.trim()}>
          Add
        </Button>
      </div>
    </div>
  );
}
