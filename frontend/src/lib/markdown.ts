import DOMPurify from "dompurify";
import { marked } from "marked";

marked.setOptions({ breaks: true, gfm: true });

export const MARKDOWN_SANITIZE_CONFIG = {
  ADD_TAGS: ["div", "span"],
  ADD_ATTR: ["id", "class", "style", "data-*"],
  FORCE_BODY: false,
};

/**
 * Parses Markdown to sanitized HTML. Fenced ```mermaid blocks are left as
 * plain code -- callers that need rendered diagrams (PDF export) layer
 * that on top via `renderMarkdownToSafeHtml` in exportPdf.ts.
 */
export function parseAndSanitizeMarkdown(markdown: string): string {
  const rawHtml = marked.parse(markdown) as string;
  return DOMPurify.sanitize(rawHtml, MARKDOWN_SANITIZE_CONFIG);
}
