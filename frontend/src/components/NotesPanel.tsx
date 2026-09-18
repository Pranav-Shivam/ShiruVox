import { useEffect, useRef, useState } from "react";

import { DictationButton } from "./DictationButton";
import { getNote, updateNote } from "../lib/api";
import { exportMarkdownAsPdf } from "../lib/exportPdf";

type SaveState = "idle" | "saving" | "saved" | "error";

export function NotesPanel({ sourceType, sourceId }: { sourceType: string; sourceId: string }) {
  const [content, setContent] = useState("");
  const [loading, setLoading] = useState(true);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [pdfError, setPdfError] = useState<string | null>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    getNote(sourceType, sourceId)
      .then((res) => {
        if (!cancelled) setContent(res.data.content);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [sourceType, sourceId]);

  function scheduleSave(nextContent: string) {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      setSaveState("saving");
      try {
        await updateNote(sourceType, sourceId, nextContent);
        setSaveState("saved");
      } catch {
        setSaveState("error");
      }
    }, 800);
  }

  function handleChange(value: string) {
    setContent(value);
    scheduleSave(value);
  }

  function handleInsertDictatedText(cleanedText: string) {
    const next = content.trim().length > 0 ? `${content}\n${cleanedText}` : cleanedText;
    setContent(next);
    scheduleSave(next);
  }

  async function handleSaveNow() {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    setSaveState("saving");
    try {
      await updateNote(sourceType, sourceId, content);
      setSaveState("saved");
    } catch {
      setSaveState("error");
    }
  }

  async function handleExportPdf() {
    setPdfError(null);
    try {
      await exportMarkdownAsPdf(content, `Note - ${sourceType} ${sourceId}`);
    } catch (err) {
      setPdfError(err instanceof Error ? err.message : "PDF export failed.");
    }
  }

  if (loading) {
    return <p className="p-4 text-sm text-gray-500">Loading notes...</p>;
  }

  return (
    <div className="flex h-full flex-col p-4">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-800">Notes</h3>
        <div className="flex items-center gap-2">
          <span className="text-xs text-gray-400">
            {saveState === "saving" && "Saving..."}
            {saveState === "saved" && "Saved"}
            {saveState === "error" && "Failed to save"}
          </span>
          <button
            type="button"
            onClick={handleSaveNow}
            className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100"
          >
            Save now
          </button>
          <button
            type="button"
            onClick={handleExportPdf}
            disabled={!content.trim()}
            className="rounded-md border border-gray-300 px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100 disabled:opacity-40"
          >
            Export as PDF
          </button>
          <DictationButton onInsertText={handleInsertDictatedText} />
        </div>
      </div>
      {pdfError && <p className="mb-2 text-xs text-red-600">{pdfError}</p>}
      <textarea
        value={content}
        onChange={(e) => handleChange(e.target.value)}
        placeholder="Jot down notes about this source..."
        className="min-h-[200px] flex-1 resize-none rounded-md border border-gray-300 p-3 text-sm focus:border-gray-500 focus:outline-none"
      />
    </div>
  );
}
