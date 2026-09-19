import { useEffect, useState } from "react";

import { renderMarkdownToSafeHtml } from "../../lib/exportPdf";

/**
 * Like MarkdownMessage, but also renders fenced ```mermaid blocks as inline
 * SVG diagrams (via the same pipeline exportPdf.ts uses for PDF export).
 * Async, since mermaid rendering is async -- shows the raw markdown until
 * the rendered HTML is ready, rather than nothing.
 */
export function MarkdownWithDiagrams({ content, className = "" }: { content: string; className?: string }) {
  const [html, setHtml] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setHtml(null);
    renderMarkdownToSafeHtml(content).then((rendered) => {
      if (!cancelled) setHtml(rendered);
    });
    return () => {
      cancelled = true;
    };
  }, [content]);

  const proseClass = `prose prose-sm max-w-none prose-neutral dark:prose-invert prose-p:my-1 prose-pre:bg-surface-raised prose-code:text-fg ${className}`;

  if (html === null) {
    return <div className={`${proseClass} whitespace-pre-wrap`}>{content}</div>;
  }
  return <div className={proseClass} dangerouslySetInnerHTML={{ __html: html }} />;
}
