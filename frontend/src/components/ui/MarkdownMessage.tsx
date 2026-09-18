import { useMemo } from "react";

import { parseAndSanitizeMarkdown } from "../../lib/markdown";

export function MarkdownMessage({ content, className = "" }: { content: string; className?: string }) {
  const html = useMemo(() => parseAndSanitizeMarkdown(content), [content]);
  return (
    <div
      className={`prose prose-sm max-w-none prose-neutral dark:prose-invert prose-p:my-1 prose-pre:bg-surface-raised prose-code:text-fg ${className}`}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
