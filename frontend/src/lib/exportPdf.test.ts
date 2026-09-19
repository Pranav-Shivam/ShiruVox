import { afterEach, describe, expect, it, vi } from "vitest";

import { exportMarkdownAsPdf, renderMarkdownToSafeHtml } from "./exportPdf";

const MALICIOUS_MARKDOWN = `# Report Title

<script>window.__pwned = true;</script>

<img src="x" onerror="window.__pwned = true">

<a href="javascript:alert('xss')">click me</a>

\`\`\`mermaid
graph TD;
  A-->B;
  B-->C;
\`\`\`

Some **bold** text and a [safe link](https://example.com).
`;

describe("renderMarkdownToSafeHtml", () => {
  it(
    "parses markdown and strips script tags and inline event handlers",
    async () => {
      const html = await renderMarkdownToSafeHtml(MALICIOUS_MARKDOWN);

      expect(html.toLowerCase()).not.toContain("<script");
      expect(html.toLowerCase()).not.toContain("onerror");
      expect(html.toLowerCase()).not.toContain("javascript:");
      expect((window as unknown as { __pwned?: boolean }).__pwned).toBeUndefined();

      // Legitimate content survives sanitization.
      expect(html).toContain("<h1");
      expect(html).toContain("<strong>bold</strong>");
      expect(html).toContain('href="https://example.com"');
    },
    20000 // MALICIOUS_MARKDOWN includes a mermaid block -- mermaid.render does real layout work in jsdom, ~17s observed
  );

  it(
    "renders a fenced mermaid block into a wrap div without throwing, or falls back gracefully",
    async () => {
      const html = await renderMarkdownToSafeHtml(MALICIOUS_MARKDOWN);

      // Either mermaid produced an inline SVG, or rendering failed and the
      // sanitized error fallback is present -- either way, the raw ```mermaid
      // fence must be gone and no exception should have propagated.
      expect(html).not.toContain("```mermaid");
      expect(html).toMatch(/mermaid-wrap/);
      expect(html.includes("<svg") || html.includes("mermaid-error")).toBe(true);
    },
    20000 // mermaid.render does real layout work in jsdom -- ~17s observed, well past the 5s default
  );

  it("handles plain markdown with no HTML or mermaid content", async () => {
    const html = await renderMarkdownToSafeHtml("# Hello\n\nJust *plain* text.");
    expect(html).toContain("<h1");
    expect(html).toContain("<em>plain</em>");
  });
});

describe("exportMarkdownAsPdf", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("opens a print window with sanitized content and calls window.print", async () => {
    const printSpy = vi.fn();
    const focusSpy = vi.fn();
    const writeSpy = vi.fn();
    const closeSpy = vi.fn();

    const fakeWindow = {
      document: { write: writeSpy, close: closeSpy },
      focus: focusSpy,
      print: printSpy,
    };

    vi.spyOn(window, "open").mockReturnValue(fakeWindow as unknown as Window);

    await exportMarkdownAsPdf(MALICIOUS_MARKDOWN, "My Export", { printDelayMs: 0 });

    // let the scheduled print() macrotask fire
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(writeSpy).toHaveBeenCalledTimes(1);
    expect(closeSpy).toHaveBeenCalledTimes(1);
    expect(focusSpy).toHaveBeenCalledTimes(1);
    expect(printSpy).toHaveBeenCalledTimes(1);

    const writtenHtml = writeSpy.mock.calls[0][0] as string;
    expect(writtenHtml.toLowerCase()).not.toContain("<script");
    expect(writtenHtml.toLowerCase()).not.toContain("onerror");
    expect(writtenHtml).toContain("My Export");
    expect(writtenHtml).toContain("@page");
  });

  it("throws a helpful error when the popup is blocked", async () => {
    vi.spyOn(window, "open").mockReturnValue(null);

    await expect(exportMarkdownAsPdf("# Hi", "Blocked")).rejects.toThrow(/pop-up/i);
  });
});
