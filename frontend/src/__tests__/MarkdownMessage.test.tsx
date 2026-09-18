import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MarkdownMessage } from "../components/ui/MarkdownMessage";

describe("MarkdownMessage", () => {
  it("renders markdown as formatted HTML instead of raw syntax", () => {
    render(<MarkdownMessage content={"**bold** and a list:\n- one\n- two"} />);

    expect(screen.getByText("bold").tagName).toBe("STRONG");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("strips script tags", () => {
    const { container } = render(<MarkdownMessage content={'<script>window.__x = 1</script>hello'} />);
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("hello");
  });
});
