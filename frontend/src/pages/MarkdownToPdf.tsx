import { useEffect, useRef, useState, type ChangeEvent, type DragEvent, type KeyboardEvent as ReactKeyboardEvent, type MouseEvent as ReactMouseEvent } from "react";

import { Layout } from "../components/Layout";
import { renderMarkdownToSafeHtml } from "../lib/exportPdf";

/**
 * Standalone Markdown-to-PDF workspace, ported from
 * https://github.com/Pranav-Shivam/MD2PDF (single-page editor: toolbar,
 * write/upload tabs, paper-style live preview, doc themes, command palette,
 * settings sheet, status bar). Rendering reuses exportPdf.ts's
 * marked -> DOMPurify -> mermaid pipeline instead of re-implementing it.
 */

type UiTheme = "dark" | "light";
type DocThemeId = "classic" | "professional" | "editorial" | "nordic" | "mono" | "emerald";
type PreviewMode = "render" | "source";
type NotifType = "success" | "error" | "info" | "warn";

interface AdvStyles {
  fontSize: string;
  lineHeight: string;
  padding: string;
  color: string;
  bg: string;
  border: string;
}

interface HeaderFooter {
  enabled: boolean;
  hL: string;
  hC: string;
  hR: string;
  fL: string;
  fC: string;
  fR: string;
  title: string;
}

const DEFAULT_ADV: AdvStyles = {
  fontSize: "14.5px",
  lineHeight: "1.8",
  padding: "48px 56px",
  color: "#1a1a2e",
  bg: "#ffffff",
  border: "1px solid rgba(0,0,0,0.12)",
};

const DEFAULT_HF: HeaderFooter = { enabled: false, hL: "", hC: "", hR: "", fL: "", fC: "", fR: "", title: "" };

const DOC_THEMES: { id: DocThemeId; name: string; desc: string; swatches: string[] }[] = [
  { id: "classic", name: "Classic", desc: "Serif + Bricolage", swatches: ["#0e1a0f", "#16a34a", "#6b806c"] },
  { id: "professional", name: "Professional", desc: "Sans - business clean", swatches: ["#0b1324", "#172554", "#1d4ed8"] },
  { id: "editorial", name: "Editorial", desc: "Italic serif - warm", swatches: ["#1c0a00", "#9a3412", "#ea580c"] },
  { id: "nordic", name: "Nordic", desc: "Cool blues - crisp", swatches: ["#0f172a", "#0369a1", "#0ea5e9"] },
  { id: "mono", name: "Mono", desc: "Monospace - technical", swatches: ["#111827", "#374151", "#6b7280"] },
  { id: "emerald", name: "Emerald", desc: "Forest greens - fresh", swatches: ["#064e3b", "#065f46", "#10b981"] },
];

const THEME_PRINT_CSS: Record<DocThemeId, string> = {
  classic: `body{font-family:'Literata',Georgia,serif;}h1,h2,h3,h4,h5,h6{font-family:'Bricolage Grotesque',sans-serif;letter-spacing:-0.02em;}h2{border-bottom:1.5px solid #f0f0f4;padding-bottom:0.4em;}`,
  professional: `body{font-family:'Bricolage Grotesque',sans-serif;}h1{color:#0b1324;}h2{color:#172554;border-bottom:1.5px solid #dbeafe;padding-bottom:0.4em;}h3{color:#1d4ed8;}blockquote{border-left-color:#1d4ed8;background:linear-gradient(to right,#eff6ff,#f8faff);}`,
  editorial: `body{font-family:'Fraunces',Georgia,serif;font-size:15px;line-height:1.85;}h1,h2,h3{font-family:'Fraunces',serif;font-style:italic;}h1{color:#1c0a00;}h2{color:#7c2d12;border-bottom:1.5px solid #fed7aa;padding-bottom:0.4em;}h3{color:#9a3412;}blockquote{border-left-color:#ea580c;background:linear-gradient(to right,#fff7ed,#fffbf5);}`,
  nordic: `body{font-family:'Literata',Georgia,serif;}h1,h2,h3{font-family:'Bricolage Grotesque',sans-serif;}h2{color:#0369a1;border-bottom:1.5px solid #bae6fd;padding-bottom:0.4em;}h3{color:#0284c7;}blockquote{border-left-color:#0ea5e9;background:linear-gradient(to right,#f0f9ff,#f8fcff);}`,
  mono: `body{font-family:'JetBrains Mono',monospace;font-size:12.5px;line-height:1.7;}h1,h2,h3,h4,h5,h6{font-family:'JetBrains Mono',monospace;text-transform:uppercase;letter-spacing:0.05em;}h2{border-bottom:1.5px solid #e5e7eb;padding-bottom:0.4em;}`,
  emerald: `body{font-family:'Literata',Georgia,serif;}h1,h2,h3{font-family:'Bricolage Grotesque',sans-serif;}h1{color:#064e3b;}h2{color:#065f46;border-bottom:1.5px solid #a7f3d0;padding-bottom:0.4em;}h3{color:#047857;}blockquote{border-left-color:#10b981;background:linear-gradient(to right,#ecfdf5,#f0fdf8);}`,
};

const IMG_MAX_DIM = 1600;
const IMG_WARN_BYTES = 1.5 * 1024 * 1024;

const SAMPLE_MD = `# System Architecture Overview

## Executive Summary

This document describes the **distributed architecture** powering our platform.

---

## Core Architecture

### Technology Stack

| Layer | Technology | Version | Responsibility |
|-------|-----------|---------|----------------|
| Edge | Cloudflare Workers | — | CDN, DDoS, TLS termination |
| Gateway | Kong | 3.4 | Auth, rate-limiting, routing |
| Services | Go / Node.js | 1.21 / 20 | Business logic |
| Data | PostgreSQL + Redis | 15 / 7 | Persistence + caching |

---

## Request Flow

\`\`\`mermaid
flowchart TD
    Client([Web / Mobile Client]) --> CF[Cloudflare Edge]
    CF --> GW[API Gateway]
    GW --> Auth{Auth Check}
    Auth -->|Valid Token| Router[Service Router]
    Auth -->|Invalid| E401([401 Unauthorized])
    Router --> UserSvc[User Service]
    UserSvc --> Cache[(Redis Cache)]
\`\`\`

---

## Key Design Decisions

> **Stateless services** — All business logic services are fully stateless.

### Caching Strategy

1. **Edge cache** — Static assets (TTL: 5 min)
2. **Application cache** — Hot data in Redis
3. **Query cache** — Repeated DB queries

\`\`\`sql
CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT UNIQUE NOT NULL
);
\`\`\`

---

## Operational Characteristics

| Metric | Target | Current |
|--------|--------|---------|
| Availability | 99.95% | 99.97% |
| P99 latency | < 200ms | 142ms |

*Last updated: version 1.0*
`;

function formatBytes(b: number): string {
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(0)} KB`;
  return `${(b / 1024 / 1024).toFixed(1)} MB`;
}

function imageToDataUrl(file: File): Promise<{ dataUrl: string; scaled: boolean }> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("read failed"));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("decode failed"));
      img.onload = () => {
        let { width, height } = img;
        const longest = Math.max(width, height);
        if (file.type !== "image/svg+xml" && longest > IMG_MAX_DIM) {
          const scale = IMG_MAX_DIM / longest;
          width = Math.round(width * scale);
          height = Math.round(height * scale);
          const canvas = document.createElement("canvas");
          canvas.width = width;
          canvas.height = height;
          const ctx = canvas.getContext("2d");
          if (!ctx) {
            resolve({ dataUrl: reader.result as string, scaled: false });
            return;
          }
          ctx.imageSmoothingQuality = "high";
          ctx.drawImage(img, 0, 0, width, height);
          const out = file.type === "image/png" ? canvas.toDataURL("image/png") : canvas.toDataURL("image/jpeg", 0.85);
          resolve({ dataUrl: out, scaled: true });
        } else {
          resolve({ dataUrl: reader.result as string, scaled: false });
        }
      };
      img.src = reader.result as string;
    };
    reader.readAsDataURL(file);
  });
}

function hfContentCSS(template: string, dateStr: string, titleStr: string): string {
  if (!template) return "none";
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

function escapeHtml(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

export function MarkdownToPdf() {
  const [uiTheme, setUiTheme] = useState<UiTheme>("dark");
  const [docTheme, setDocTheme] = useState<DocThemeId>("classic");
  const [previewMode, setPreviewMode] = useState<PreviewMode>("render");
  const [zoom, setZoom] = useState(100);
  const [tab, setTab] = useState<"paste" | "upload">("paste");
  const [dragOver, setDragOver] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [previewHtml, setPreviewHtml] = useState<string | null>(null);
  const [sourceText, setSourceText] = useState("");
  const [previewLive, setPreviewLive] = useState(false);
  const [stats, setStats] = useState({ words: 0, readTime: 0, diagrams: 0, chars: 0 });
  const [pdfLoading, setPdfLoading] = useState(false);
  const [leftWidthPct, setLeftWidthPct] = useState(50);
  const [floatTb, setFloatTb] = useState<{ x: number; y: number; visible: boolean }>({ x: 0, y: 0, visible: false });
  const [advStyles, setAdvStylesState] = useState<AdvStyles | null>(null);
  const [advForm, setAdvForm] = useState<AdvStyles>(DEFAULT_ADV);
  const [headerFooter, setHeaderFooter] = useState<HeaderFooter>(DEFAULT_HF);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [paletteFocus, setPaletteFocus] = useState(-1);
  const [notif, setNotif] = useState<{ msg: string; type: NotifType } | null>(null);

  const taRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const paletteInputRef = useRef<HTMLInputElement>(null);
  const renderTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const notifTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const draggingResizerRef = useRef(false);

  function notify(msg: string, type: NotifType = "info") {
    setNotif({ msg, type });
    if (notifTimerRef.current) clearTimeout(notifTimerRef.current);
    notifTimerRef.current = setTimeout(() => setNotif(null), 2800);
  }

  function syncStats(value: string) {
    const wordMatch = value.replace(/```[\s\S]*?```/g, "").match(/\S+/g);
    const words = wordMatch ? wordMatch.length : 0;
    const readTime = Math.max(1, Math.ceil(words / 200));
    const diagrams = (value.match(/```mermaid/gi) || []).length;
    setStats({ words, readTime, diagrams, chars: value.length });
  }

  async function renderPreview() {
    const raw = (taRef.current?.value ?? "").trim();
    if (previewMode === "source") {
      setSourceText(raw);
      return;
    }
    if (!raw) {
      setPreviewHtml(null);
      setPreviewLive(false);
      return;
    }
    const html = await renderMarkdownToSafeHtml(raw);
    setPreviewHtml(html);
    setPreviewLive(true);
  }

  function scheduleRender() {
    if (renderTimerRef.current) clearTimeout(renderTimerRef.current);
    renderTimerRef.current = setTimeout(() => {
      void renderPreview();
    }, 400);
  }

  function handleTextareaInput() {
    syncStats(taRef.current?.value ?? "");
    scheduleRender();
  }

  useEffect(() => {
    void renderPreview();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previewMode]);

  function ins(before: string, after: string) {
    const ta = taRef.current;
    if (!ta) return;
    const start = ta.selectionStart;
    const end = ta.selectionEnd;
    const sel = ta.value.slice(start, end);
    ta.setRangeText(before + sel + after, start, end, "end");
    if (!sel) {
      ta.selectionStart = ta.selectionEnd = start + before.length;
    }
    ta.focus();
    handleTextareaInput();
  }

  function insLine(prefix: string) {
    const ta = taRef.current;
    if (!ta) return;
    const start = ta.selectionStart;
    const lineStart = ta.value.lastIndexOf("\n", start - 1) + 1;
    const lineEnd = ta.value.indexOf("\n", start);
    const end = lineEnd === -1 ? ta.value.length : lineEnd;
    const line = ta.value.slice(lineStart, end);
    ta.setRangeText("\n" + prefix + line.replace(/^#+\s?|^-\s?|^\d+\.\s?|^>\s?/, ""), lineStart, end, "end");
    ta.focus();
    handleTextareaInput();
  }

  function insertTable() {
    ins("\n| Column 1 | Column 2 | Column 3 |\n|----------|----------|----------|\n| Cell A   | Cell B   | Cell C   |\n| Cell D   | Cell E   | Cell F   |\n", "");
  }

  function insertMermaid() {
    ins("\n```mermaid\nflowchart TD\n    A[Start] --> B{Decision}\n    B -->|Yes| C[Continue]\n    B -->|No| D[Stop]\n    C --> E[End]\n```\n", "");
  }

  function insLink() {
    const ta = taRef.current;
    const sel = ta ? ta.value.slice(ta.selectionStart, ta.selectionEnd) : "";
    ins(`[${sel || "link text"}](`, "https://example.com)");
  }

  function insImageUrl() {
    const ta = taRef.current;
    const sel = ta ? ta.value.slice(ta.selectionStart, ta.selectionEnd) : "";
    ins(`![${sel || "alt text"}](`, "https://example.com/image.png)");
  }

  async function embedImageFile(file: File, altHint?: string) {
    if (!file || !file.type.startsWith("image/")) {
      notify("That file is not an image", "warn");
      return;
    }
    notify("Processing image...", "info");
    try {
      const { dataUrl, scaled } = await imageToDataUrl(file);
      const bytes = Math.ceil((dataUrl.length - (dataUrl.indexOf(",") + 1)) * 0.75);
      const alt = (altHint || file.name.replace(/\.[^.]+$/, "") || "image").replace(/[[\]]/g, "");
      ins(`\n![${alt}](${dataUrl})\n`, "");
      if (bytes > IMG_WARN_BYTES) {
        notify(`Image embedded (${formatBytes(bytes)}) — large images can slow export`, "warn");
      } else {
        notify(scaled ? `Image embedded & resized (${formatBytes(bytes)})` : `Image embedded (${formatBytes(bytes)})`, "success");
      }
    } catch {
      notify("Could not process that image", "error");
    }
  }

  function readMarkdownFile(file: File) {
    const reader = new FileReader();
    reader.onload = (ev) => {
      const ta = taRef.current;
      if (ta) ta.value = (ev.target?.result as string) ?? "";
      setTab("paste");
      handleTextareaInput();
      notify(`Loaded: ${file.name}`, "success");
    };
    reader.readAsText(file);
  }

  function handleFileInputChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) readMarkdownFile(file);
    e.target.value = "";
  }

  async function handleImageInputChange(e: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    for (const f of files) await embedImageFile(f);
    e.target.value = "";
  }

  function handleUploadDragOver(e: DragEvent) {
    e.preventDefault();
    setDragOver(true);
  }
  function handleUploadDragLeave() {
    setDragOver(false);
  }
  function handleUploadDrop(e: DragEvent) {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) readMarkdownFile(file);
  }

  function handleTextareaPaste(e: React.ClipboardEvent<HTMLTextAreaElement>) {
    const items = Array.from(e.clipboardData?.items ?? []);
    const imgItem = items.find((i) => i.type.startsWith("image/"));
    if (imgItem) {
      e.preventDefault();
      const file = imgItem.getAsFile();
      if (file) void embedImageFile(file, "pasted-image");
    }
  }

  function handleTextareaDrop(e: DragEvent<HTMLTextAreaElement>) {
    const files = Array.from(e.dataTransfer?.files ?? []).filter((f) => f.type.startsWith("image/"));
    if (files.length) {
      e.preventDefault();
      void (async () => {
        for (const f of files) await embedImageFile(f);
      })();
    }
  }

  function clearEditor() {
    const ta = taRef.current;
    if (!ta) return;
    if (ta.value && !window.confirm("Clear the editor? This cannot be undone.")) return;
    ta.value = "";
    handleTextareaInput();
    notify("Editor cleared", "info");
  }

  function loadSample() {
    const ta = taRef.current;
    if (!ta) return;
    ta.value = SAMPLE_MD;
    handleTextareaInput();
    notify("Sample document loaded", "success");
  }

  function positionFloatToolbar(clientX: number, clientY: number) {
    const ta = taRef.current;
    if (!ta) return;
    const sel = ta.value.slice(ta.selectionStart, ta.selectionEnd).trim();
    if (!sel) {
      setFloatTb((prev) => ({ ...prev, visible: false }));
      return;
    }
    setFloatTb({ x: Math.min(clientX - 80, window.innerWidth - 260), y: clientY - 50, visible: true });
  }

  function floatAction(type: "bold" | "italic" | "code" | "link" | "h2" | "quote") {
    if (type === "bold") ins("**", "**");
    else if (type === "italic") ins("*", "*");
    else if (type === "code") ins("`", "`");
    else if (type === "link") insLink();
    else if (type === "h2") insLine("## ");
    else if (type === "quote") insLine("> ");
    setFloatTb((prev) => ({ ...prev, visible: false }));
  }

  function copyHtml() {
    if (!previewHtml) {
      notify("Nothing to copy — preview is empty", "warn");
      return;
    }
    navigator.clipboard
      .writeText(`<div class="md-render">${previewHtml}</div>`)
      .then(() => notify("HTML copied to clipboard", "success"))
      .catch(() => notify("Copy failed", "error"));
  }

  function buildPrintHtml(bodyHtml: string): string {
    const dateStr = new Date().toLocaleDateString();
    const titleStr = headerFooter.title || "Document";
    const s = advStyles;
    const advCss = s
      ? `body{font-size:${s.fontSize};line-height:${s.lineHeight};color:${s.color};}.paper{padding:${s.padding};border:${s.border};background:${s.bg};}`
      : "";
    const pageRuleCss = headerFooter.enabled
      ? `@page{size:A4;margin:28mm 14mm 22mm 14mm;
      @top-left{content:${hfContentCSS(headerFooter.hL, dateStr, titleStr)};font-family:'Bricolage Grotesque',sans-serif;font-size:9px;color:#666;}
      @top-center{content:${hfContentCSS(headerFooter.hC, dateStr, titleStr)};font-family:'Bricolage Grotesque',sans-serif;font-size:9px;color:#666;}
      @top-right{content:${hfContentCSS(headerFooter.hR, dateStr, titleStr)};font-family:'Bricolage Grotesque',sans-serif;font-size:9px;color:#666;}
      @bottom-left{content:${hfContentCSS(headerFooter.fL, dateStr, titleStr)};font-family:'Bricolage Grotesque',sans-serif;font-size:9px;color:#666;}
      @bottom-center{content:${hfContentCSS(headerFooter.fC, dateStr, titleStr)};font-family:'Bricolage Grotesque',sans-serif;font-size:9px;color:#666;}
      @bottom-right{content:${hfContentCSS(headerFooter.fR, dateStr, titleStr)};font-family:'Bricolage Grotesque',sans-serif;font-size:9px;color:#666;}}`
      : `@page{size:A4;margin:16mm 14mm;}`;

    return `<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><title>${escapeHtml(titleStr)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,700;12..96,800&family=Literata:ital,opsz,wght@0,7..72,400;1,7..72,400&family=JetBrains+Mono:wght@400;500&family=Fraunces:ital,opsz,wght@0,9..144,400;1,9..144,400&display=swap" rel="stylesheet">
<style>
${pageRuleCss}
*{box-sizing:border-box;margin:0;padding:0;}
body{font-family:'Literata',Georgia,serif;font-size:14.5px;line-height:1.8;color:#1a1a2e;background:#fff;-webkit-print-color-adjust:exact;print-color-adjust:exact;}
.paper{padding:48px 56px;border:1px solid rgba(0,0,0,0.12);min-height:calc(297mm - 32mm);overflow-x:hidden;}
h1,h2,h3,h4,h5,h6{font-family:'Bricolage Grotesque',sans-serif;font-weight:700;line-height:1.2;letter-spacing:-0.02em;margin:1.4em 0 0.5em;page-break-after:avoid;}
h1{font-size:2em;font-weight:800;letter-spacing:-0.03em;color:#0a0a1a;margin-top:0;}
h2{font-size:1.5em;color:#0d1128;padding-bottom:0.4em;border-bottom:1.5px solid #f0f0f4;}
h3{font-size:1.2em;color:#1a1a2e;}
h4{font-size:1.05em;color:#2a2a3e;}
h5{font-size:0.95em;color:#3a3a50;text-transform:uppercase;letter-spacing:0.04em;}
h6{font-size:0.85em;color:#666;font-weight:600;}
p{margin:0.75em 0;}
strong{font-weight:700;color:#0d1128;}
em{font-style:italic;}
del{text-decoration:line-through;color:#888;}
a{color:#0c831f;}
ul,ol{margin:0.75em 0;padding-left:1.75em;}
li{margin:0.35em 0;}
code{font-family:'JetBrains Mono',monospace;font-size:0.85em;background:#f0f1f5;color:#c0253a;padding:0.12em 0.38em;border-radius:4px;border:1px solid #e4e5ec;}
pre{background:#1e2030;border:1px solid #2d3050;border-radius:10px;padding:16px 20px;margin:1.2em 0;overflow-x:auto;white-space:pre-wrap;word-break:break-word;page-break-inside:avoid;}
pre code{background:none;border:none;padding:0;color:#c9d1d9;font-size:12.5px;}
blockquote{margin:1.2em 0;padding:14px 20px;border-left:3px solid #16a34a;background:linear-gradient(to right,#ecfdf3,#f5fef8);border-radius:0 8px 8px 0;color:#374151;font-style:italic;}
blockquote p{margin:0.3em 0;}
table{width:100%;max-width:100%;table-layout:fixed;border-collapse:collapse;margin:1.2em 0;font-size:0.9em;}
th,td{word-break:break-word;overflow-wrap:break-word;}
thead{background:#f3f4f8;}
th{padding:10px 14px;text-align:left;font-family:'Bricolage Grotesque',sans-serif;font-weight:700;font-size:0.82em;text-transform:uppercase;letter-spacing:0.05em;color:#374151;border-bottom:2px solid #e5e7eb;}
td{padding:9px 14px;border-bottom:1px solid #f0f0f5;vertical-align:top;color:#374151;}
tr:last-child td{border-bottom:none;}
hr{border:none;border-top:1.5px solid #e8e9f0;margin:2em 0;}
img{max-width:100%;height:auto;border-radius:8px;margin:1em 0;}
.mermaid-wrap,.mermaid-wrap>svg{max-width:100%;height:auto !important;}
.mermaid-wrap{display:flex;justify-content:center;margin:1.5em 0;page-break-inside:avoid;}
${THEME_PRINT_CSS[docTheme]}
${advCss}
</style></head><body><div class="paper">${bodyHtml}</div></body></html>`;
  }

  async function downloadPdf() {
    const raw = (taRef.current?.value ?? "").trim();
    if (!raw) {
      notify("Nothing to export — editor is empty", "warn");
      return;
    }
    setPdfLoading(true);
    const html = await renderMarkdownToSafeHtml(raw);
    setPreviewHtml(html);
    await new Promise((r) => setTimeout(r, 200));

    const printHtml = buildPrintHtml(html);
    const win = window.open("", "_blank", "width=900,height=750");
    if (!win) {
      setPdfLoading(false);
      notify("Allow pop-ups to export PDF", "warn");
      return;
    }
    win.document.write(printHtml);
    win.document.close();
    setTimeout(() => {
      win.focus();
      win.print();
      setPdfLoading(false);
      notify(
        headerFooter.enabled
          ? 'Print dialog opened — in "More settings" turn OFF "Headers and footers" to use your custom ones'
          : 'Print dialog opened — choose "Save as PDF"',
        "success"
      );
    }, 700);
  }

  function applyAdvanced() {
    setAdvStylesState(advForm);
    notify("Styles applied", "success");
  }
  function resetAdvanced() {
    setAdvForm(DEFAULT_ADV);
    setAdvStylesState(null);
    notify("Reset to defaults", "info");
  }
  function applyHeaderFooter() {
    notify("Header/footer settings saved", "success");
  }
  function resetHeaderFooter() {
    setHeaderFooter(DEFAULT_HF);
    notify("Header/footer reset", "info");
  }

  const commands = [
    { group: "Actions", icon: "\u{1F4C4}", label: "Load sample document", desc: "Fill editor with example Markdown + diagrams", action: loadSample },
    { group: "Actions", icon: "⬇", label: "Export to PDF", desc: "Opens print dialog — save as PDF", kbd: "⌘P", action: () => void downloadPdf() },
    { group: "Actions", icon: "⧉", label: "Copy HTML", desc: "Copies rendered HTML to clipboard", action: copyHtml },
    { group: "Actions", icon: "\u{1F5D1}", label: "Clear editor", desc: "Remove all Markdown content", action: clearEditor },
    { group: "View", icon: "☀", label: "Switch to light mode", action: () => setUiTheme("light") },
    { group: "View", icon: "\u{1F319}", label: "Switch to dark mode", action: () => setUiTheme("dark") },
    { group: "View", icon: "\u{1F441}", label: "Show rendered preview", action: () => setPreviewMode("render") },
    { group: "View", icon: "{ }", label: "Show source view", action: () => setPreviewMode("source") },
    { group: "View", icon: "⚙", label: "Toggle style settings", action: () => setSettingsOpen((v) => !v) },
    { group: "Insert", icon: "B", label: "Insert bold", action: () => ins("**", "**") },
    { group: "Insert", icon: "H1", label: "Insert heading 1", action: () => insLine("# ") },
    { group: "Insert", icon: "H2", label: "Insert heading 2", action: () => insLine("## ") },
    { group: "Insert", icon: "⊞", label: "Insert table", action: insertTable },
    { group: "Insert", icon: "⬡", label: "Insert Mermaid diagram", action: insertMermaid },
    { group: "Insert", icon: "\u{1F517}", label: "Insert link", action: insLink },
    { group: "Insert", icon: "\u{1F5BC}", label: "Insert image from file", desc: "Pick an image — embedded into the document", action: () => imageInputRef.current?.click() },
    { group: "Insert", icon: "\u{1F310}", label: "Embed image from URL", action: insImageUrl },
    ...DOC_THEMES.map((t) => ({ group: "Theme", icon: "\u{1F3A8}", label: `${t.name} theme`, action: () => setDocTheme(t.id) })),
  ];

  const filteredCommands = commands.filter((c) => {
    const q = paletteQuery.toLowerCase();
    return !q || c.label.toLowerCase().includes(q) || (c.desc ?? "").toLowerCase().includes(q) || c.group.toLowerCase().includes(q);
  });
  const groupedCommands = filteredCommands.reduce<Record<string, typeof filteredCommands>>((acc, c) => {
    (acc[c.group] ??= []).push(c);
    return acc;
  }, {});

  function openPalette() {
    setPaletteOpen(true);
    setPaletteQuery("");
    setPaletteFocus(-1);
    setTimeout(() => paletteInputRef.current?.focus(), 50);
  }
  function closePalette() {
    setPaletteOpen(false);
    setPaletteFocus(-1);
  }
  function executeCommand(cmd: (typeof commands)[number]) {
    cmd.action();
    closePalette();
  }
  function handlePaletteKeyDown(e: ReactKeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setPaletteFocus((i) => Math.min(i + 1, filteredCommands.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setPaletteFocus((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter" && paletteFocus >= 0 && filteredCommands[paletteFocus]) {
      executeCommand(filteredCommands[paletteFocus]);
    } else if (e.key === "Escape") {
      closePalette();
    }
  }

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key === "k") {
        e.preventDefault();
        openPalette();
      } else if (mod && e.key === "b") {
        e.preventDefault();
        ins("**", "**");
      } else if (mod && e.key === "i") {
        e.preventDefault();
        ins("*", "*");
      } else if (mod && e.key === "p") {
        e.preventDefault();
        void downloadPdf();
      } else if (e.key === "Escape") {
        closePalette();
        setFloatTb((prev) => ({ ...prev, visible: false }));
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [advStyles, headerFooter, docTheme]);

  useEffect(() => {
    function onMouseMove(e: globalThis.MouseEvent) {
      if (!draggingResizerRef.current) return;
      const pct = (e.clientX / window.innerWidth) * 100;
      setLeftWidthPct(Math.max(20, Math.min(80, pct)));
    }
    function onMouseUp() {
      draggingResizerRef.current = false;
    }
    document.addEventListener("mousemove", onMouseMove);
    document.addEventListener("mouseup", onMouseUp);
    return () => {
      document.removeEventListener("mousemove", onMouseMove);
      document.removeEventListener("mouseup", onMouseUp);
    };
  }, []);

  function handleFloatMouseUp(e: ReactMouseEvent<HTMLTextAreaElement>) {
    positionFloatToolbar(e.clientX, e.clientY);
  }

  return (
    <Layout>
    <div className={`m2p-shell${uiTheme === "light" ? " m2p-light" : ""}`}>
      <style>{CSS}</style>

      <header className="m2p-titlebar">
        <div className="m2p-titlebar-brand">
          <div className="m2p-brand-mark">
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
              <path d="M2 3.5h10M2 7h6.5M2 10.5h4.5" stroke="white" strokeWidth="1.6" strokeLinecap="round" />
              <circle cx="11.5" cy="10.5" r="1.8" fill="white" opacity="0.85" />
            </svg>
          </div>
          <span className="m2p-brand-name">MD to PDF</span>
        </div>

        <nav className="m2p-titlebar-nav">
          <button className="m2p-nav-item" onClick={loadSample}>
            Sample Doc
          </button>
          <button className="m2p-nav-item" onClick={openPalette}>
            Commands <kbd>&#8984;K</kbd>
          </button>
          <button className="m2p-nav-item" onClick={() => setSettingsOpen((v) => !v)}>
            Style
          </button>
        </nav>

        <div className="m2p-titlebar-right">
          <div className="m2p-theme-pill">
            <button className={`m2p-theme-pill-btn${uiTheme === "dark" ? " on" : ""}`} onClick={() => setUiTheme("dark")} title="Dark">
              &#9789;
            </button>
            <button className={`m2p-theme-pill-btn${uiTheme === "light" ? " on" : ""}`} onClick={() => setUiTheme("light")} title="Light">
              &#9728;
            </button>
          </div>
          <div className="m2p-divider-v" />
          <button className="m2p-btn-ghost" onClick={copyHtml}>
            Copy HTML
          </button>
          <button className={`m2p-btn-cta${pdfLoading ? " loading" : ""}`} onClick={() => void downloadPdf()}>
            <div className="m2p-spinner" />
            <span>Export PDF</span>
          </button>
        </div>
      </header>

      <div className="m2p-workspace" style={{ gridTemplateColumns: `${leftWidthPct}% 4px ${100 - leftWidthPct}%` }}>
        <div className="m2p-pane">
          <div className="m2p-pane-header">
            <span className="m2p-pane-label">Editor</span>
            <div className="m2p-pane-actions">
              <div className="m2p-seg-control">
                <button className={`m2p-seg-btn${tab === "paste" ? " active" : ""}`} onClick={() => setTab("paste")}>
                  Write
                </button>
                <button className={`m2p-seg-btn${tab === "upload" ? " active" : ""}`} onClick={() => setTab("upload")}>
                  Upload
                </button>
              </div>
              <button className="m2p-pane-btn" onClick={clearEditor} title="Clear editor">
                Clear
              </button>
            </div>
          </div>

          {tab === "paste" && (
            <div className="m2p-editor-toolbar">
              <button className="m2p-tb-btn" onClick={() => ins("**", "**")} title="Bold (Ctrl+B)">
                <b>B</b>
              </button>
              <button className="m2p-tb-btn" onClick={() => ins("*", "*")} title="Italic (Ctrl+I)">
                <i>I</i>
              </button>
              <button className="m2p-tb-btn" onClick={() => ins("~~", "~~")} title="Strikethrough">
                <s>S</s>
              </button>
              <button className="m2p-tb-btn" onClick={() => ins("`", "`")} title="Inline code">
                `c`
              </button>
              <div className="m2p-tb-sep" />
              <button className="m2p-tb-btn" onClick={() => insLine("# ")} title="Heading 1">
                H1
              </button>
              <button className="m2p-tb-btn" onClick={() => insLine("## ")} title="Heading 2">
                H2
              </button>
              <button className="m2p-tb-btn" onClick={() => insLine("### ")} title="Heading 3">
                H3
              </button>
              <div className="m2p-tb-sep" />
              <button className="m2p-tb-btn" onClick={() => insLine("- ")} title="Bullet list">
                UL
              </button>
              <button className="m2p-tb-btn" onClick={() => insLine("1. ")} title="Numbered list">
                OL
              </button>
              <button className="m2p-tb-btn" onClick={() => insLine("> ")} title="Blockquote">
                &#10077;
              </button>
              <div className="m2p-tb-sep" />
              <button className="m2p-tb-btn" onClick={insertTable} title="Insert table">
                Table
              </button>
              <button className="m2p-tb-btn" onClick={insertMermaid} title="Insert Mermaid diagram">
                Diagram
              </button>
              <button className="m2p-tb-btn" onClick={() => ins("\n```\n", "\n```")} title="Code block">
                {"{ }"}
              </button>
              <button className="m2p-tb-btn" onClick={() => insLine("---")} title="Horizontal rule">
                &mdash; HR
              </button>
              <div className="m2p-tb-sep" />
              <button className="m2p-tb-btn" onClick={insLink} title="Link">
                Link
              </button>
              <button className="m2p-tb-btn" onClick={() => imageInputRef.current?.click()} title="Insert image (or drag / paste into the editor)">
                Image
              </button>
              <button className="m2p-tb-btn" onClick={insImageUrl} title="Embed image from URL">
                URL
              </button>
              <input ref={imageInputRef} type="file" accept="image/*" hidden multiple onChange={(e) => void handleImageInputChange(e)} />
            </div>
          )}

          {tab === "paste" ? (
            <div className="m2p-editor-wrap">
              <textarea
                ref={taRef}
                className="m2p-md-input"
                placeholder={"Start writing Markdown here...\n\nDrag or paste an image straight into the editor to embed it.\n\nSupports Mermaid diagrams:\n\n```mermaid\nflowchart LR\n  A[Start] --> B[End]\n```"}
                spellCheck={false}
                autoComplete="off"
                autoCorrect="off"
                onInput={handleTextareaInput}
                onMouseUp={handleFloatMouseUp}
                onPaste={handleTextareaPaste}
                onDrop={handleTextareaDrop}
              />
            </div>
          ) : (
            <div
              className={`m2p-upload-dropzone${dragOver ? " drag-over" : ""}`}
              onDragOver={handleUploadDragOver}
              onDragLeave={handleUploadDragLeave}
              onDrop={handleUploadDrop}
              onClick={() => fileInputRef.current?.click()}
            >
              <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                <polyline points="17 8 12 3 7 8" />
                <line x1="12" y1="3" x2="12" y2="15" />
              </svg>
              <h3>Drop your Markdown file here</h3>
              <p>or click to browse - .md - .txt - .markdown</p>
              <input ref={fileInputRef} type="file" accept=".md,.txt,.markdown" hidden onChange={handleFileInputChange} />
            </div>
          )}

          <div className={`m2p-settings-sheet${settingsOpen ? " open" : ""}`}>
            <div className="m2p-settings-sheet-inner">
              <div className="m2p-ss-title">
                Document Theme
                <button className="m2p-pane-btn" onClick={() => setSettingsOpen(false)}>
                  &#10005;
                </button>
              </div>
              <div className="m2p-theme-picker">
                {DOC_THEMES.map((t) => (
                  <div key={t.id} className={`m2p-theme-card${docTheme === t.id ? " selected" : ""}`} onClick={() => setDocTheme(t.id)}>
                    <span className="m2p-tc-name">{t.name}</span>
                    <span className="m2p-tc-font">{t.desc}</span>
                    <div className="m2p-tc-swatch">
                      {t.swatches.map((c) => (
                        <div key={c} className="m2p-tc-dot" style={{ background: c }} />
                      ))}
                    </div>
                  </div>
                ))}
              </div>

              <div className="m2p-ss-title" style={{ marginTop: 4 }}>
                Typography &amp; Layout
              </div>
              <div className="m2p-ss-grid">
                <div className="m2p-ss-field">
                  <label>Body font size</label>
                  <select value={advForm.fontSize} onChange={(e) => setAdvForm((f) => ({ ...f, fontSize: e.target.value }))}>
                    <option value="13px">Compact - 13px</option>
                    <option value="14.5px">Default - 14.5px</option>
                    <option value="16px">Readable - 16px</option>
                    <option value="18px">Large - 18px</option>
                  </select>
                </div>
                <div className="m2p-ss-field">
                  <label>Line height</label>
                  <select value={advForm.lineHeight} onChange={(e) => setAdvForm((f) => ({ ...f, lineHeight: e.target.value }))}>
                    <option value="1.55">Tight - 1.55</option>
                    <option value="1.7">Normal - 1.70</option>
                    <option value="1.8">Relaxed - 1.80</option>
                    <option value="2.0">Airy - 2.00</option>
                  </select>
                </div>
                <div className="m2p-ss-field">
                  <label>Page padding</label>
                  <select value={advForm.padding} onChange={(e) => setAdvForm((f) => ({ ...f, padding: e.target.value }))}>
                    <option value="24px 28px">Narrow</option>
                    <option value="48px 56px">Normal</option>
                    <option value="56px 72px">Wide</option>
                    <option value="64px 96px">Magazine</option>
                  </select>
                </div>
                <div className="m2p-ss-field">
                  <label>Text color</label>
                  <input type="text" value={advForm.color} onChange={(e) => setAdvForm((f) => ({ ...f, color: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Background</label>
                  <input type="text" value={advForm.bg} onChange={(e) => setAdvForm((f) => ({ ...f, bg: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Page border</label>
                  <select value={advForm.border} onChange={(e) => setAdvForm((f) => ({ ...f, border: e.target.value }))}>
                    <option value="1px solid rgba(0,0,0,0.12)">Subtle</option>
                    <option value="2px solid #0f172a">Strong</option>
                    <option value="2px dashed #94a3b8">Dashed</option>
                    <option value="none">None</option>
                  </select>
                </div>
              </div>
              <div className="m2p-ss-actions">
                <button className="m2p-btn-ghost" onClick={applyAdvanced}>
                  Apply
                </button>
                <button className="m2p-btn-ghost" onClick={resetAdvanced}>
                  Reset defaults
                </button>
              </div>

              <div className="m2p-ss-title" style={{ marginTop: 14 }}>
                PDF Header &amp; Footer
                <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11, fontWeight: 500, textTransform: "none", letterSpacing: "normal", cursor: "pointer" }}>
                  <input type="checkbox" checked={headerFooter.enabled} onChange={(e) => setHeaderFooter((h) => ({ ...h, enabled: e.target.checked }))} /> Enable
                </label>
              </div>
              <div className="m2p-ss-grid">
                <div className="m2p-ss-field">
                  <label>Header left</label>
                  <input type="text" placeholder="e.g. {title}" value={headerFooter.hL} onChange={(e) => setHeaderFooter((h) => ({ ...h, hL: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Header center</label>
                  <input type="text" value={headerFooter.hC} onChange={(e) => setHeaderFooter((h) => ({ ...h, hC: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Header right</label>
                  <input type="text" placeholder="{date}" value={headerFooter.hR} onChange={(e) => setHeaderFooter((h) => ({ ...h, hR: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Footer left</label>
                  <input type="text" value={headerFooter.fL} onChange={(e) => setHeaderFooter((h) => ({ ...h, fL: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Footer center</label>
                  <input type="text" placeholder="Page {page} of {total}" value={headerFooter.fC} onChange={(e) => setHeaderFooter((h) => ({ ...h, fC: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Footer right</label>
                  <input type="text" value={headerFooter.fR} onChange={(e) => setHeaderFooter((h) => ({ ...h, fR: e.target.value }))} />
                </div>
                <div className="m2p-ss-field">
                  <label>Document title</label>
                  <input type="text" placeholder="My Document" value={headerFooter.title} onChange={(e) => setHeaderFooter((h) => ({ ...h, title: e.target.value }))} />
                </div>
              </div>
              <p style={{ fontSize: 11, margin: "-6px 0 12px", lineHeight: 1.6 }}>
                Placeholders: <code>{"{page}"}</code> <code>{"{total}"}</code> <code>{"{date}"}</code> <code>{"{title}"}</code>. When enabled, also uncheck
                "Headers and footers" under the print dialog's "More settings".
              </p>
              <div className="m2p-ss-actions">
                <button className="m2p-btn-ghost" onClick={applyHeaderFooter}>
                  Apply
                </button>
                <button className="m2p-btn-ghost" onClick={resetHeaderFooter}>
                  Reset
                </button>
              </div>
            </div>
          </div>
        </div>

        <div
          className="m2p-resizer"
          onMouseDown={() => {
            draggingResizerRef.current = true;
          }}
        />

        <div className="m2p-pane">
          <div className="m2p-pane-header">
            <span className="m2p-pane-label">Preview</span>
            <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
              <div className={`m2p-sb-dot${previewLive ? " live" : ""}`} title="Live preview active" />
              <span style={{ fontSize: 11 }}>{previewLive ? "Live" : "Empty"}</span>
            </div>
            <div className="m2p-pane-actions">
              <div className="m2p-seg-control">
                <button className={`m2p-seg-btn${previewMode === "render" ? " active" : ""}`} onClick={() => setPreviewMode("render")}>
                  Rendered
                </button>
                <button className={`m2p-seg-btn${previewMode === "source" ? " active" : ""}`} onClick={() => setPreviewMode("source")}>
                  Source
                </button>
              </div>
              <div className="m2p-zoom-indicator">
                <button className="m2p-zoom-btn" onClick={() => setZoom((z) => Math.max(50, z - 10))}>
                  &minus;
                </button>
                <span style={{ minWidth: 32, textAlign: "center" }}>{zoom}%</span>
                <button className="m2p-zoom-btn" onClick={() => setZoom((z) => Math.min(200, z + 10))}>
                  +
                </button>
              </div>
            </div>
          </div>

          <div className="m2p-preview-surface">
            <div className="m2p-preview-page" style={{ zoom: `${zoom}%` }}>
              {previewMode === "source" ? (
                <div className="m2p-source-view">{sourceText}</div>
              ) : previewHtml ? (
                <div className={`m2p-paper theme-${docTheme}`} style={advStyles ? { padding: advStyles.padding, border: advStyles.border, background: advStyles.bg } : undefined}>
                  <div className="m2p-md-render" style={advStyles ? { fontSize: advStyles.fontSize, lineHeight: advStyles.lineHeight, color: advStyles.color } : undefined} dangerouslySetInnerHTML={{ __html: previewHtml }} />
                </div>
              ) : (
                <div className="m2p-empty-state">
                  <h3>Nothing to preview</h3>
                  <p>Start typing Markdown in the editor, or load the sample document to see it come alive here.</p>
                  <div className="m2p-empty-actions">
                    <button className="m2p-btn-ghost" onClick={loadSample}>
                      Load sample
                    </button>
                    <button className="m2p-btn-ghost" onClick={openPalette}>
                      Browse commands &#8984;K
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="m2p-statusbar">
        <div className="m2p-sb-item">
          <div className={`m2p-sb-dot${previewLive ? " live" : ""}`} />
          <span>{previewLive ? "Ready" : "Empty"}</span>
        </div>
        <div className="m2p-sb-item">{stats.words.toLocaleString()} words</div>
        <div className="m2p-sb-item">{stats.readTime} min read</div>
        <div className="m2p-sb-item">
          {stats.diagrams} diagram{stats.diagrams !== 1 ? "s" : ""}
        </div>
        <div className="m2p-sb-item">{stats.chars.toLocaleString()} chars</div>
        <div className="m2p-sb-right">
          <div className="m2p-sb-item" style={{ borderRight: "none" }}>
            {DOC_THEMES.find((t) => t.id === docTheme)?.name}
          </div>
          <span className="m2p-sb-lang">Markdown</span>
        </div>
      </div>

      <div className={`m2p-float-toolbar${floatTb.visible ? " visible" : ""}`} style={{ left: floatTb.x, top: floatTb.y }}>
        <button className="m2p-tb-btn" onClick={() => floatAction("bold")} title="Bold">
          B
        </button>
        <button className="m2p-tb-btn" onClick={() => floatAction("italic")} title="Italic">
          I
        </button>
        <button className="m2p-tb-btn" onClick={() => floatAction("code")} title="Code">
          {"</>"}
        </button>
        <div className="m2p-float-sep" />
        <button className="m2p-tb-btn" onClick={() => floatAction("link")} title="Add link">
          &#128279;
        </button>
        <button className="m2p-tb-btn" onClick={() => floatAction("h2")} title="Heading 2">
          H2
        </button>
        <button className="m2p-tb-btn" onClick={() => floatAction("quote")} title="Blockquote">
          &#10077;
        </button>
      </div>

      {paletteOpen && (
        <>
          <div className="m2p-palette-backdrop open" onClick={closePalette} />
          <div className="m2p-palette open" role="dialog" aria-label="Command palette">
            <div className="m2p-palette-input-wrap">
              <input
                ref={paletteInputRef}
                placeholder="Search commands..."
                autoComplete="off"
                spellCheck={false}
                value={paletteQuery}
                onChange={(e) => {
                  setPaletteQuery(e.target.value);
                  setPaletteFocus(-1);
                }}
                onKeyDown={handlePaletteKeyDown}
              />
              <span className="m2p-palette-kbd">ESC</span>
            </div>
            <div className="m2p-palette-list">
              {filteredCommands.length === 0 && <div style={{ padding: 20, textAlign: "center", fontSize: 13 }}>No commands found</div>}
              {Object.entries(groupedCommands).map(([group, cmds]) => (
                <div key={group}>
                  <div className="m2p-palette-group-label">{group}</div>
                  {cmds.map((c) => {
                    const idx = filteredCommands.indexOf(c);
                    return (
                      <div key={`${c.group}-${c.label}`} className={`m2p-palette-item${paletteFocus === idx ? " focused" : ""}`} onClick={() => executeCommand(c)}>
                        <div className="m2p-palette-item-icon">{c.icon}</div>
                        <div className="m2p-palette-item-text">
                          <div className="m2p-palette-item-label">{c.label}</div>
                          {c.desc && <div className="m2p-palette-item-desc">{c.desc}</div>}
                        </div>
                        {"kbd" in c && c.kbd && <span className="m2p-palette-item-kbd">{c.kbd}</span>}
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      {notif && (
        <div className={`m2p-notif-ribbon show ${notif.type}`}>
          <div className="m2p-notif-icon" />
          <span>{notif.msg}</span>
        </div>
      )}
    </div>
    </Layout>
  );
}

const CSS = `
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,300;12..96,400;12..96,500;12..96,600;12..96,700;12..96,800&family=Literata:ital,opsz,wght@0,7..72,300;0,7..72,400;0,7..72,500;0,7..72,600;1,7..72,300;1,7..72,400&family=JetBrains+Mono:ital,wght@0,300;0,400;0,500;1,400&family=Fraunces:ital,opsz,wght@0,9..144,300;0,9..144,400;0,9..144,600;1,9..144,400&display=swap');

.m2p-shell {
  --s0:#0a0d0a; --s1:#11150f; --s2:#161b13; --s3:#1c2218; --s4:#232a1e;
  --b1:rgba(255,255,255,0.04); --b2:rgba(255,255,255,0.07); --b3:rgba(255,255,255,0.11); --b4:rgba(255,255,255,0.18);
  --t1:#eef5ee; --t2:#9bb59c; --t3:#5f7a60; --t4:#3e553f;
  --a1:#21c25b; --a2:#16a34a; --a-glow:rgba(33,194,91,0.16); --a-glow2:rgba(33,194,91,0.28);
  --green:#34d39a; --red:#f87171; --amber:#fbbf24;
  --ff-display:'Bricolage Grotesque',system-ui,sans-serif; --ff-body:'Literata',Georgia,serif; --ff-ui:'Bricolage Grotesque',system-ui,sans-serif; --ff-mono:'JetBrains Mono',ui-monospace,monospace;
  --r-sm:6px; --r:10px; --r-lg:14px; --r-xl:20px;
  font-size:14px; height:100vh; display:grid; grid-template-rows:48px 1fr 28px; overflow:hidden; position:relative;
  font-family:var(--ff-ui); background:var(--s0); color:var(--t1);
}
.m2p-shell.m2p-light {
  --s0:#eef2ec; --s1:#ffffff; --s2:#f6f9f4; --s3:#eef2ec; --s4:#e4ebe1;
  --b1:rgba(0,0,0,0.03); --b2:rgba(0,0,0,0.06); --b3:rgba(0,0,0,0.10); --b4:rgba(0,0,0,0.18);
  --t1:#0e1a0f; --t2:#3a4d3b; --t3:#6b806c; --t4:#9bae9c;
  --a1:#16a34a; --a2:#0c831f; --a-glow:rgba(22,163,74,0.10); --a-glow2:rgba(22,163,74,0.18);
  --green:#0c831f;
}
.m2p-shell *, .m2p-shell *::before, .m2p-shell *::after { box-sizing:border-box; }

.m2p-titlebar { background:var(--s1); border-bottom:1px solid var(--b2); display:flex; align-items:center; padding:0 16px; position:relative; z-index:50; }
.m2p-titlebar-brand { display:flex; align-items:center; gap:9px; margin-right:20px; flex-shrink:0; }
.m2p-brand-mark { width:26px; height:26px; background:var(--a1); border-radius:7px; display:flex; align-items:center; justify-content:center; }
.m2p-brand-name { font-family:var(--ff-display); font-size:13px; font-weight:700; letter-spacing:-0.02em; color:var(--t1); }
.m2p-titlebar-nav { display:flex; align-items:center; gap:2px; flex:1; }
.m2p-nav-item { background:none; border:none; cursor:pointer; font-family:var(--ff-ui); font-size:12.5px; color:var(--t3); padding:6px 10px; border-radius:var(--r-sm); display:flex; align-items:center; gap:6px; white-space:nowrap; }
.m2p-nav-item:hover { color:var(--t1); background:var(--b2); }
.m2p-nav-item kbd { font-family:var(--ff-mono); font-size:9.5px; color:var(--t4); background:var(--b2); border:1px solid var(--b3); border-radius:3px; padding:1px 4px; }
.m2p-titlebar-right { display:flex; align-items:center; gap:6px; margin-left:auto; flex-shrink:0; }
.m2p-theme-pill { display:flex; background:var(--s3); border:1px solid var(--b3); border-radius:20px; padding:2px; gap:1px; }
.m2p-theme-pill-btn { background:none; border:none; cursor:pointer; width:26px; height:22px; border-radius:16px; display:flex; align-items:center; justify-content:center; color:var(--t3); }
.m2p-theme-pill-btn.on { background:var(--s1); color:var(--a1); box-shadow:0 1px 4px rgba(0,0,0,0.25); }
.m2p-divider-v { width:1px; height:18px; background:var(--b3); flex-shrink:0; margin:0 4px; }
.m2p-btn-cta { display:flex; align-items:center; gap:7px; background:var(--a1); border:none; border-radius:var(--r); padding:7px 14px; font-family:var(--ff-ui); font-size:12.5px; font-weight:600; color:#fff; cursor:pointer; white-space:nowrap; }
.m2p-btn-cta:hover { background:var(--a2); }
.m2p-btn-cta.loading { opacity:0.7; pointer-events:none; }
.m2p-spinner { width:12px; height:12px; border:1.5px solid rgba(255,255,255,0.3); border-top-color:#fff; border-radius:50%; display:none; animation:m2p-spin 0.7s linear infinite; }
.m2p-btn-cta.loading .m2p-spinner { display:block; }
@keyframes m2p-spin { to { transform:rotate(360deg); } }
.m2p-btn-ghost { display:inline-flex; align-items:center; gap:6px; background:transparent; border:1px solid var(--b3); border-radius:var(--r); padding:6px 12px; font-family:var(--ff-ui); font-size:12.5px; font-weight:500; color:var(--t2); cursor:pointer; white-space:nowrap; text-decoration:none; }
.m2p-btn-ghost:hover { color:var(--t1); border-color:var(--b4); background:var(--b1); }

.m2p-workspace { display:grid; overflow:hidden; position:relative; }
.m2p-pane { display:flex; flex-direction:column; overflow:hidden; background:var(--s1); position:relative; }
.m2p-resizer { background:var(--b2); cursor:col-resize; position:relative; z-index:10; }
.m2p-resizer:hover { background:var(--a1); }
.m2p-pane-header { display:flex; align-items:center; gap:8px; padding:0 14px; height:40px; border-bottom:1px solid var(--b2); background:var(--s1); flex-shrink:0; }
.m2p-pane-label { font-size:11px; font-weight:600; letter-spacing:0.07em; text-transform:uppercase; color:var(--t3); }
.m2p-pane-actions { display:flex; align-items:center; gap:3px; margin-left:auto; }
.m2p-pane-btn { background:none; border:none; cursor:pointer; font-family:var(--ff-ui); font-size:11.5px; color:var(--t3); padding:4px 8px; border-radius:var(--r-sm); display:flex; align-items:center; gap:4px; white-space:nowrap; }
.m2p-pane-btn:hover { color:var(--t1); background:var(--b2); }
.m2p-seg-control { display:flex; background:var(--s3); border:1px solid var(--b2); border-radius:7px; padding:2px; gap:1px; }
.m2p-seg-btn { background:none; border:none; cursor:pointer; font-family:var(--ff-ui); font-size:11px; font-weight:500; color:var(--t3); padding:3px 9px; border-radius:5px; }
.m2p-seg-btn.active { background:var(--s1); color:var(--t1); box-shadow:0 1px 3px rgba(0,0,0,0.2); }

.m2p-editor-toolbar { display:flex; align-items:center; gap:1px; padding:5px 10px; border-bottom:1px solid var(--b1); background:var(--s2); flex-shrink:0; flex-wrap:wrap; }
.m2p-tb-sep { width:1px; height:16px; background:var(--b3); margin:0 4px; flex-shrink:0; }
.m2p-tb-btn { background:none; border:none; cursor:pointer; font-family:var(--ff-mono); font-size:11px; font-weight:500; color:var(--t3); padding:4px 6px; border-radius:5px; display:flex; align-items:center; gap:3px; line-height:1; }
.m2p-tb-btn:hover { color:var(--t1); background:var(--b2); }

.m2p-upload-dropzone { flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px; margin:16px; border:1.5px dashed var(--b4); border-radius:var(--r-lg); cursor:pointer; color:var(--t3); padding:40px; text-align:center; }
.m2p-upload-dropzone:hover, .m2p-upload-dropzone.drag-over { border-color:var(--a1); color:var(--a1); background:var(--a-glow); }
.m2p-upload-dropzone h3 { font-size:14px; font-weight:600; color:var(--t2); margin:0; }
.m2p-upload-dropzone p { font-size:12px; margin:0; }

.m2p-editor-wrap { flex:1; position:relative; overflow:hidden; }
.m2p-md-input { width:100%; height:100%; background:transparent; border:none; outline:none; resize:none; font-family:var(--ff-mono); font-size:12.5px; line-height:1.75; color:var(--t1); padding:18px 20px; caret-color:var(--a1); }
.m2p-md-input::placeholder { color:var(--t4); }

.m2p-float-toolbar { position:fixed; background:var(--s2); border:1px solid var(--b4); border-radius:var(--r); padding:5px 6px; display:flex; align-items:center; gap:2px; z-index:200; box-shadow:0 8px 32px rgba(0,0,0,0.5); opacity:0; pointer-events:none; transition:opacity 120ms; }
.m2p-float-toolbar.visible { opacity:1; pointer-events:all; }
.m2p-float-sep { width:1px; height:14px; background:var(--b3); margin:0 2px; }

.m2p-settings-sheet { position:absolute; bottom:0; left:0; right:0; background:var(--s2); border-top:1px solid var(--b3); z-index:20; transform:translateY(100%); transition:transform 350ms; max-height:340px; overflow-y:auto; }
.m2p-settings-sheet.open { transform:translateY(0); }
.m2p-settings-sheet-inner { padding:16px 18px 20px; }
.m2p-ss-title { font-size:11px; font-weight:700; letter-spacing:0.08em; text-transform:uppercase; color:var(--t3); margin-bottom:12px; display:flex; align-items:center; justify-content:space-between; }
.m2p-ss-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(140px, 1fr)); gap:8px; margin-bottom:14px; }
.m2p-ss-field { display:flex; flex-direction:column; gap:4px; }
.m2p-ss-field label { font-size:11px; color:var(--t3); }
.m2p-ss-field select, .m2p-ss-field input[type="text"] { background:var(--s3); border:1px solid var(--b3); border-radius:var(--r-sm); color:var(--t1); font-family:var(--ff-ui); font-size:12px; padding:5px 8px; outline:none; }
.m2p-ss-actions { display:flex; gap:6px; }
.m2p-theme-picker { display:grid; grid-template-columns:repeat(auto-fill, minmax(90px, 1fr)); gap:6px; margin-bottom:14px; }
.m2p-theme-card { background:var(--s3); border:1.5px solid var(--b2); border-radius:var(--r); padding:8px 10px; cursor:pointer; position:relative; }
.m2p-theme-card.selected { border-color:var(--a1); background:var(--a-glow); }
.m2p-tc-name { font-size:11px; font-weight:600; color:var(--t2); display:block; }
.m2p-tc-font { font-size:10px; color:var(--t3); display:block; margin-top:1px; }
.m2p-tc-swatch { display:flex; gap:2px; margin-top:5px; }
.m2p-tc-dot { width:8px; height:8px; border-radius:50%; }

.m2p-preview-surface { flex:1; overflow-y:auto; background:var(--s0); position:relative; }
.m2p-preview-page { min-height:100%; padding:32px 36px; }
.m2p-paper { background:#fff; border:1px solid rgba(0,0,0,0.12); border-radius:3px; box-shadow:0 1px 3px rgba(0,0,0,0.2), 0 4px 16px rgba(0,0,0,0.15); padding:48px 56px; min-height:500px; position:relative; }
.m2p-shell.m2p-light .m2p-preview-surface { background:#e8ecf4; }

.m2p-empty-state { display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:60vh; gap:14px; color:var(--t3); text-align:center; }
.m2p-empty-state h3 { font-size:15px; font-weight:600; color:var(--t2); }
.m2p-empty-state p { font-size:12.5px; max-width:240px; line-height:1.6; }
.m2p-empty-actions { display:flex; gap:8px; margin-top:4px; justify-content:center; }
.m2p-source-view { padding:20px; font-family:var(--ff-mono); font-size:12px; line-height:1.7; color:var(--t2); white-space:pre-wrap; word-break:break-word; }

.m2p-md-render { font-family:var(--ff-body); font-size:14.5px; line-height:1.8; color:#1a1a2e; }
.m2p-md-render h1,.m2p-md-render h2,.m2p-md-render h3,.m2p-md-render h4,.m2p-md-render h5,.m2p-md-render h6 { font-family:'Bricolage Grotesque',sans-serif; font-weight:700; line-height:1.2; letter-spacing:-0.02em; margin:1.5em 0 0.55em; }
.m2p-md-render h1 { font-size:2em; font-weight:800; letter-spacing:-0.03em; color:#0a0a1a; margin-top:0; }
.m2p-md-render h2 { font-size:1.5em; color:#0d1128; padding-bottom:0.4em; border-bottom:1.5px solid #f0f0f4; }
.m2p-md-render h3 { font-size:1.2em; color:#1a1a2e; }
.m2p-md-render p { margin:0.75em 0; }
.m2p-md-render strong { font-weight:700; color:#0d1128; }
.m2p-md-render a { color:#0c831f; }
.m2p-md-render ul,.m2p-md-render ol { margin:0.75em 0; padding-left:1.75em; }
.m2p-md-render li { margin:0.35em 0; }
.m2p-md-render code { font-family:var(--ff-mono); font-size:0.85em; background:#f0f1f5; color:#c0253a; padding:0.12em 0.38em; border-radius:4px; border:1px solid #e4e5ec; }
.m2p-md-render pre { background:#1e2030; border:1px solid #2d3050; border-radius:10px; padding:16px 20px; margin:1.2em 0; overflow-x:auto; }
.m2p-md-render pre code { background:none; border:none; padding:0; color:#c9d1d9; font-size:12.5px; }
.m2p-md-render blockquote { margin:1.2em 0; padding:14px 20px; border-left:3px solid #16a34a; background:linear-gradient(to right,#ecfdf3,#f5fef8); border-radius:0 8px 8px 0; color:#374151; font-style:italic; }
.m2p-md-render table { width:100%; border-collapse:collapse; margin:1.2em 0; font-size:0.9em; }
.m2p-md-render th { padding:10px 14px; text-align:left; font-family:'Bricolage Grotesque',sans-serif; font-weight:700; font-size:0.82em; text-transform:uppercase; letter-spacing:0.05em; color:#374151; border-bottom:2px solid #e5e7eb; }
.m2p-md-render td { padding:9px 14px; border-bottom:1px solid #f0f0f5; vertical-align:top; color:#374151; }
.m2p-md-render hr { border:none; border-top:1.5px solid #e8e9f0; margin:2em 0; }
.m2p-md-render img { max-width:100%; height:auto; border-radius:8px; margin:1em 0; }
.m2p-md-render .mermaid-wrap { display:flex; justify-content:center; margin:1.5em 0; }
.m2p-paper.theme-professional .m2p-md-render { font-family:'Bricolage Grotesque',sans-serif; }
.m2p-paper.theme-professional .m2p-md-render h1 { color:#0b1324; }
.m2p-paper.theme-professional .m2p-md-render h2 { color:#172554; border-color:#dbeafe; }
.m2p-paper.theme-editorial .m2p-md-render { font-family:'Fraunces',Georgia,serif; }
.m2p-paper.theme-editorial .m2p-md-render h1,.m2p-paper.theme-editorial .m2p-md-render h2 { font-family:'Fraunces',serif; font-style:italic; color:#1c0a00; }
.m2p-paper.theme-nordic .m2p-md-render h2 { color:#0369a1; border-color:#bae6fd; }
.m2p-paper.theme-mono .m2p-md-render { font-family:'JetBrains Mono',monospace; font-size:12.5px; }
.m2p-paper.theme-emerald .m2p-md-render h1 { color:#064e3b; }
.m2p-paper.theme-emerald .m2p-md-render h2 { color:#065f46; border-color:#a7f3d0; }

.m2p-statusbar { background:var(--s2); border-top:1px solid var(--b2); display:flex; align-items:center; padding:0 14px; font-size:11px; font-family:var(--ff-ui); color:var(--t3); overflow:hidden; }
.m2p-sb-item { display:flex; align-items:center; gap:4px; padding:0 10px; height:100%; border-right:1px solid var(--b2); flex-shrink:0; }
.m2p-sb-dot { width:5px; height:5px; border-radius:50%; background:var(--t4); }
.m2p-sb-dot.live { background:var(--green); }
.m2p-sb-right { margin-left:auto; display:flex; align-items:center; }
.m2p-sb-lang { background:var(--b2); border-radius:3px; padding:1px 5px; font-size:10px; color:var(--t3); margin-left:8px; }
.m2p-zoom-indicator { font-size:11px; color:var(--t3); display:flex; align-items:center; gap:3px; padding:0 8px; border-left:1px solid var(--b2); }
.m2p-zoom-btn { background:none; border:none; cursor:pointer; color:var(--t3); font-size:13px; width:18px; height:18px; display:flex; align-items:center; justify-content:center; border-radius:3px; }
.m2p-zoom-btn:hover { color:var(--t1); background:var(--b2); }

.m2p-palette-backdrop { position:fixed; inset:0; background:rgba(0,0,0,0.6); z-index:500; }
.m2p-palette { position:fixed; top:15%; left:50%; transform:translateX(-50%); width:min(560px, 92vw); background:var(--s2); border:1px solid var(--b4); border-radius:var(--r-xl); box-shadow:0 24px 80px rgba(0,0,0,0.7); z-index:501; overflow:hidden; }
.m2p-palette-input-wrap { display:flex; align-items:center; padding:0 16px; border-bottom:1px solid var(--b3); gap:10px; }
.m2p-palette-input-wrap input { flex:1; background:none; border:none; outline:none; font-family:var(--ff-ui); font-size:15px; color:var(--t1); padding:16px 0; }
.m2p-palette-kbd { font-family:var(--ff-mono); font-size:10px; background:var(--b2); border:1px solid var(--b3); border-radius:4px; padding:2px 5px; color:var(--t3); }
.m2p-palette-list { max-height:340px; overflow-y:auto; padding:6px; }
.m2p-palette-group-label { font-size:10px; font-weight:700; text-transform:uppercase; letter-spacing:0.08em; color:var(--t4); padding:8px 10px 4px; }
.m2p-palette-item { display:flex; align-items:center; gap:10px; padding:9px 10px; border-radius:var(--r-sm); cursor:pointer; border:1px solid transparent; }
.m2p-palette-item:hover, .m2p-palette-item.focused { background:var(--b2); border-color:var(--b3); }
.m2p-palette-item-icon { width:28px; height:28px; background:var(--b2); border-radius:var(--r-sm); display:flex; align-items:center; justify-content:center; color:var(--t2); flex-shrink:0; }
.m2p-palette-item-text { flex:1; min-width:0; }
.m2p-palette-item-label { font-size:13px; color:var(--t1); }
.m2p-palette-item-desc { font-size:11px; color:var(--t3); margin-top:1px; }
.m2p-palette-item-kbd { font-family:var(--ff-mono); font-size:10px; color:var(--t4); background:var(--b2); border:1px solid var(--b3); border-radius:3px; padding:1px 4px; flex-shrink:0; }

.m2p-notif-ribbon { position:fixed; bottom:40px; left:50%; transform:translateX(-50%); background:var(--s3); border:1px solid var(--b4); border-radius:20px; padding:8px 16px 8px 10px; display:flex; align-items:center; gap:8px; font-size:12.5px; box-shadow:0 8px 32px rgba(0,0,0,0.5); z-index:300; color:var(--t1); }
.m2p-notif-ribbon.success { color:var(--green); }
.m2p-notif-ribbon.error { color:var(--red); }
.m2p-notif-ribbon.warn { color:var(--amber); }
.m2p-notif-icon { width:8px; height:8px; border-radius:50%; background:currentColor; flex-shrink:0; }

@media (max-width: 800px) {
  .m2p-workspace { grid-template-columns:1fr !important; grid-template-rows:1fr 4px 1fr; }
  .m2p-resizer { height:4px; width:100%; cursor:row-resize; }
}
`;
