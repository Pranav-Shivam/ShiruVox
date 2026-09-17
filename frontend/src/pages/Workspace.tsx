import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ChatPanel } from "../components/ChatPanel";
import { ExplanationPanel } from "../components/ExplanationPanel";
import { Layout } from "../components/Layout";
import { NotesPanel } from "../components/NotesPanel";
import { StudyPanel } from "../components/StudyPanel";
import { TagsPanel } from "../components/TagsPanel";
import { TranscriptPanel } from "../components/TranscriptPanel";
import { getDocument, getVideo, type DocumentItem, type VideoItem } from "../lib/api";

type Tab = "chat" | "notes" | "tags" | "study" | "transcript" | "explanation";

export function Workspace() {
  const { type, id } = useParams<{ type: string; id: string }>();
  const [tab, setTab] = useState<Tab>("chat");
  const [title, setTitle] = useState<string>("");
  const [status, setStatus] = useState<string>("");
  const [pageCount, setPageCount] = useState<number | null>(null);

  useEffect(() => {
    if (!type || !id) return;
    setTitle("");
    setStatus("");
    setPageCount(null);
    if (type === "document") {
      getDocument(id).then((res: { data: DocumentItem }) => {
        setTitle(res.data.title);
        setStatus(res.data.status);
        setPageCount(res.data.page_count);
      });
    } else if (type === "video") {
      getVideo(id).then((res: { data: VideoItem }) => {
        setTitle(res.data.title ?? res.data.url);
        setStatus(res.data.status);
      });
    }
  }, [type, id]);

  if (!type || !id || (type !== "document" && type !== "video")) {
    return (
      <Layout>
        <div className="p-8 text-sm text-red-600">Invalid source.</div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="flex h-screen flex-col">
        <div className="border-b border-gray-200 bg-white px-6 py-3">
          <Link to="/sources" className="text-xs text-gray-400 hover:text-gray-700">
            &larr; Back to sources
          </Link>
          <div className="mt-1 flex items-center gap-2">
            <h1 className="truncate text-lg font-semibold text-gray-900">{title || "Loading..."}</h1>
            {status && (
              <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-500">{status}</span>
            )}
          </div>
        </div>

        <div className="flex border-b border-gray-200 bg-white px-6">
          {(type === "document"
            ? (["chat", "notes", "tags", "study"] as Tab[])
            : (["chat", "notes", "transcript", "explanation"] as Tab[])
          ).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`px-4 py-2 text-sm font-medium capitalize ${
                tab === t ? "border-b-2 border-gray-900 text-gray-900" : "text-gray-500 hover:text-gray-800"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        <div className="min-h-0 flex-1">
          {tab === "chat" && <ChatPanel sourceType={type} sourceId={id} />}
          {tab === "notes" && <NotesPanel sourceType={type} sourceId={id} />}
          {tab === "tags" && type === "document" && <TagsPanel documentId={id} />}
          {tab === "study" && type === "document" && <StudyPanel documentId={id} pageCount={pageCount} />}
          {tab === "transcript" && type === "video" && <TranscriptPanel videoId={id} />}
          {tab === "explanation" && type === "video" && <ExplanationPanel videoId={id} />}
        </div>
      </div>
    </Layout>
  );
}
