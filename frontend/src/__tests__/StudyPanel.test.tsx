import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { StudyPanel } from "../components/StudyPanel";
import * as api from "../lib/api";

afterEach(() => {
  vi.restoreAllMocks();
  cleanup();
});

describe("StudyPanel", () => {
  it("renders explained-simple, extracted-info and page image side by side", async () => {
    vi.spyOn(api, "getPageSummary").mockResolvedValue({
      success: true,
      message: "ok",
      data: {
        document_id: "doc1", page_number: 1,
        extracted_info: "Raw page text.", explained_simple: "Some explanation.", key_terms: "a, b",
      },
    });
    vi.spyOn(api, "getPageImageUrl").mockResolvedValue("blob:mock-page-1");

    render(<StudyPanel documentId="doc1" pageCount={5} />);

    expect(await screen.findByText("Some explanation.")).toBeInTheDocument();
    expect(await screen.findByText("Raw page text.")).toBeInTheDocument();
    const img = (await screen.findByAltText("Page 1")) as HTMLImageElement;
    expect(img.src).toBe("blob:mock-page-1");
  });

  it("shows a fallback message when the page image fails to load", async () => {
    vi.spyOn(api, "getPageSummary").mockResolvedValue({
      success: true,
      message: "ok",
      data: { document_id: "doc1", page_number: 1, extracted_info: "", explained_simple: "Some explanation.", key_terms: "" },
    });
    vi.spyOn(api, "getPageImageUrl").mockRejectedValue(new Error("Page image not available."));

    render(<StudyPanel documentId="doc1" pageCount={5} />);

    await waitFor(() => expect(screen.getByText("Page image unavailable.")).toBeInTheDocument());
  });

  it("shows a fallback message when a page has no study notes at all", async () => {
    vi.spyOn(api, "getPageSummary").mockResolvedValue({
      success: true,
      message: "ok",
      data: { document_id: "doc1", page_number: 1, extracted_info: "", explained_simple: "", key_terms: "" },
    });
    vi.spyOn(api, "getPageImageUrl").mockResolvedValue("blob:mock-page-1");

    render(<StudyPanel documentId="doc1" pageCount={5} />);

    expect(await screen.findByText("No study notes available for this page yet.")).toBeInTheDocument();
  });
});
