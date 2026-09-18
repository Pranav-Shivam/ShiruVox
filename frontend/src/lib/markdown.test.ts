import { describe, expect, it } from "vitest";

import { parseAndSanitizeMarkdown } from "./markdown";

describe("parseAndSanitizeMarkdown", () => {
  it("parses markdown and strips script tags and inline event handlers", () => {
    const html = parseAndSanitizeMarkdown(
      "# Title\n\n<script>window.__pwned = true;</script>\n\n<img src=\"x\" onerror=\"window.__pwned = true\">\n\nSome **bold** text."
    );

    expect(html.toLowerCase()).not.toContain("<script");
    expect(html.toLowerCase()).not.toContain("onerror");
    expect(html).toContain("<h1");
    expect(html).toContain("<strong>bold</strong>");
  });

  it("converts single newlines to line breaks (gfm breaks mode)", () => {
    const html = parseAndSanitizeMarkdown("line one\nline two");
    expect(html).toContain("<br");
  });

  it("leaves fenced mermaid blocks as plain code, unrendered", () => {
    const html = parseAndSanitizeMarkdown("```mermaid\ngraph TD;\nA-->B;\n```");
    expect(html).toContain("<code");
    expect(html).not.toContain("<svg");
  });
});
