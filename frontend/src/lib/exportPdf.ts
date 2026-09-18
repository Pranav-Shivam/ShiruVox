import DOMPurify from "dompurify";
import { marked } from "marked";
import mermaid from "mermaid";

/**
 * Markdown -> PDF export, ported from https://github.com/Pranav-Shivam/MD2PDF
 *
 * Pipeline: marked (parse) -> DOMPurify (sanitize) -> mermaid (render fenced
 * ```mermaid blocks to inline SVG, itself re-sanitized) -> a print document
 * styled with CSS Paged Media (`@page`) rules -> window.print() (browser's
 * native "Save as PDF"). No server round-trip.
 */

marked.setOptions({ breaks: true, gfm: true });

const MERMAID_BLOCK_RE = /```mermaid([\s\S]*?)```/g;

const HTML_SANITIZE_CONFIG = {
  ADD_TAGS: ["div", "span"],
  ADD_ATTR: ["id", "class", "style", "data-*"],
  FORCE_BODY: false,
};

const SVG_SANITIZE_CONFIG = {
  ADD_TAGS: [
    "svg",
    "defs",
    "style",
    "g",
    "path",
    "marker",
    "polygon",
    "polyline",
    "text",
    "tspan",
    "line",
    "circle",
    "rect",
    "ellipse",
    "foreignObject",
    "a",
    "label",
  ],
  ADD_ATTR: [
    "xmlns",
    "xmlns:xlink",
    "viewBox",
    "style",
    "class",
    "id",
    "d",
    "transform",
    "points",
    "x",
    "y",
    "x1",
    "y1",
    "x2",
    "y2",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "width",
    "height",
    "fill",
    "stroke",
    "stroke-width",
    "font-family",
    "font-size",
    "marker-end",
    "marker-start",
  ],
  FORCE_BODY: false,
};

let mermaidInitialized = false;
let mermaidRenderCounter = 0;

function ensureMermaidInitialized() {
  if (mermaidInitialized) return;
  mermaid.initialize({ startOnLoad: false, securityLevel: "strict" });
  mermaidInitialized = true;
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Parses the given Markdown, sanitizes the resulting HTML, and renders any
 * fenced ```mermaid blocks as sanitized inline SVG diagrams. Exported
 * separately from `exportMarkdownAsPdf` so the parse/sanitize/render
 * pipeline can be tested without touching `window.open`/`window.print`.
 */
export async function renderMarkdownToSafeHtml(markdown: string): Promise<string> {
  const mermaidBlocks: { id: string; code: string }[] = [];

  const withPlaceholders = markdown.replace(MERMAID_BLOCK_RE, (_match, code: string) => {
    const id = `mermaid-block-${mermaidRenderCounter++}`;
    mermaidBlocks.push({ id, code: code.trim() });
    return `<div class="mermaid-wrap" id="${id}"></div>`;
  });

  const rawHtml = await marked.parse(withPlaceholders);
  let safeHtml = DOMPurify.sanitize(rawHtml, HTML_SANITIZE_CONFIG);

  if (mermaidBlocks.length > 0) {
    ensureMermaidInitialized();
    for (const block of mermaidBlocks) {
      const placeholder = `<div class="mermaid-wrap" id="${block.id}"></div>`;
      try {
        const { svg } = await mermaid.render(`${block.id}-svg`, block.code);
        const safeSvg = DOMPurify.sanitize(svg, SVG_SANITIZE_CONFIG);
        safeHtml = safeHtml.replace(placeholder, `<div class="mermaid-wrap" id="${block.id}">${safeSvg}</div>`);
      } catch (err) {
        const message = escapeHtml(err instanceof Error ? err.message : String(err));
        safeHtml = safeHtml.replace(
          placeholder,
          `<div class="mermaid-wrap mermaid-error" id="${block.id}">Diagram failed to render: ${message}</div>`
        );
      }
    }
  }

  return safeHtml;
}

function hfContentCSS(template: string, dateStr: string, titleStr: string): string {
  const parts = template.split(/(\{page\}|\{total\}|\{date\}|\{title\})/g).filter((p) => p !== "");
  return parts
    .map((part) => {
      if (part === "{page}") return "counter(page)";
      if (part === "{total}") return "counter(pages)";
      if (part === "{date}") return JSON.stringify(dateStr);
      if (part === "{title}") return JSON.stringify(titleStr);
      return JSON.stringify(part);
    })
    .join(" ");
}

function buildPrintDocument(bodyHtml: string, title: string): string {
  const dateStr = new Date().toLocaleDateString();
  const safeTitle = escapeHtml(title);

  return `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<title>${safeTitle}</title>
<style>
  @page {
    size: A4;
    margin: 28mm 14mm 22mm 14mm;
    @top-left { content: ${hfContentCSS("{title}", dateStr, title)}; font-size: 9pt; color: #666; }
    @top-right { content: ${hfContentCSS("{date}", dateStr, title)}; font-size: 9pt; color: #666; }
    @bottom-center { content: ${hfContentCSS("Page {page} of {total}", dateStr, title)}; font-size: 9pt; color: #666; }
  }
  * { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
    color: #1a1a1a;
    line-height: 1.6;
    margin: 0;
  }
  .paper { padding: 0; }
  h1, h2, h3, h4, h5, h6 { page-break-after: avoid; break-after: avoid; }
  pre, table, .mermaid-wrap { page-break-inside: avoid; break-inside: avoid; }
  table { border-collapse: collapse; width: 100%; }
  th, td { border: 1px solid #ccc; padding: 6px 8px; }
  pre { background: #f5f5f5; padding: 12px; overflow-x: auto; white-space: pre-wrap; word-wrap: break-word; }
  code { font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace; }
  blockquote { border-left: 3px solid #ccc; margin: 0; padding-left: 12px; color: #555; }
  img { max-width: 100%; }
  .mermaid-wrap { text-align: center; margin: 16px 0; }
  .mermaid-wrap.mermaid-error { color: #b91c1c; font-style: italic; text-align: left; }
</style>
</head>
<body>
  <div class="paper">${bodyHtml}</div>
</body>
</html>`;
}

export interface ExportPdfOptions {
  /** Delay (ms) before invoking print, to let the popup finish laying out. */
  printDelayMs?: number;
}

/**
 * Renders the given Markdown to a sanitized, print-styled document in a new
 * browser window/tab and triggers the browser's native print dialog
 * (typically used to "Save as PDF"). Entirely client-side, no backend call.
 */
export async function exportMarkdownAsPdf(
  markdown: string,
  title = "Document",
  options: ExportPdfOptions = {}
): Promise<void> {
  const bodyHtml = await renderMarkdownToSafeHtml(markdown);
  const printHtml = buildPrintDocument(bodyHtml, title);

  const printWindow = window.open("", "_blank", "width=900,height=1150");
  if (!printWindow) {
    throw new Error("Unable to open print window. Please allow pop-ups for this site and try again.");
  }

  printWindow.document.write(printHtml);
  printWindow.document.close();

  const delay = options.printDelayMs ?? 400;
  setTimeout(() => {
    printWindow.focus();
    printWindow.print();
  }, delay);
}
